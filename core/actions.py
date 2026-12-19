"""对局流程：每个动作只改房间状态，并返回"要发什么、要撤回什么"的计划。

这里不做任何网络操作，方便用假时钟单测；真正的发送由 manager 执行。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from . import texts
from .games import PASS, Move, Outcome, other
from .games.base import side_of
from .protocol import Click
from .room import PLAYING, TRANSIENT, WAITING, Room
from .views import (
    Keyboard,
    board_keyboard,
    promotion_keyboard,
    request_keyboard,
    waiting_keyboard,
)

# 回执码：0 成功，4 无权限
ACK_OK, ACK_DENIED = 0, 4


@dataclass
class Settings:
    move_timeout: int = 90
    join_timeout: int = 110
    self_play: bool = False


@dataclass
class Out:
    slot: str  # 房间的消息槽位，或 result / text
    text: str
    keyboard: Keyboard | None = None
    image: bool = False


@dataclass
class Plan:
    ack: int = ACK_OK
    sends: list[Out] = field(default_factory=list)
    recall: list[str] = field(default_factory=list)
    outcome: Outcome | None = None  # 对局结束时的结果
    record: bool = True  # 是否计入战绩
    remove: bool = False  # 房间结束，移出内存
    fallback: str = ""  # 撤回失败时补发的文字
    changed: bool = True  # 需要持久化、重排定时器


IDLE = Plan(changed=False)
DENIED = Plan(ack=ACK_DENIED, changed=False)


# ---------- 等待阶段 ----------
def create(room: Room, now: float, s: Settings) -> Plan:
    room.deadline = now + s.join_timeout
    return Plan(sends=[Out("waiting", texts.waiting(room), waiting_keyboard(room.id))])


def join(room: Room, user: str, now: float, s: Settings, rng: random.Random | None = None) -> Plan:
    if room.state != WAITING:
        return IDLE
    if user == room.creator and not s.self_play:
        return IDLE
    pair = [room.creator, user]
    (rng or random).shuffle(pair)
    room.start({"w": pair[0], "b": pair[1]})
    room.deadline = now + s.move_timeout
    return Plan(sends=[_board(room, start=True)], recall=room.take("waiting"))


def cancel(room: Room, user: str) -> Plan:
    if room.state != WAITING or user != room.creator:
        return DENIED
    return Plan(
        recall=room.take("waiting"),
        remove=True,
        record=False,
        fallback=f"房间 {room.id} 已取消",
    )


# ---------- 对局中的点击 ----------
def click(room: Room, user: str, c: Click, now: float, s: Settings) -> Plan:
    if room.state == WAITING:
        if c.op == "j":
            return join(room, user, now, s)
        if c.op == "c":
            return cancel(room, user)
        return IDLE
    side = room.side_of(user)
    if side is None:
        return DENIED
    if c.ver != room.ver:
        # 旧消息上的按钮；停表时说明新棋盘没发出来，重发一张
        return resend(room, now, s) if room.paused else IDLE
    resumed = resume(room, now, s)
    plan = _play(room, side, c, now, s)
    return replace(plan, changed=True) if resumed else plan


def resume(room: Room, now: float, s: Settings) -> bool:
    """离线暂停的对局有人回来了：当前行动方重新计时。"""
    if not room.paused:
        return False
    room.paused = False
    room.deadline = now + s.move_timeout
    return True


def _play(room: Room, side: str, c: Click, now: float, s: Settings) -> Plan:
    if c.op in ("p", "m", "x") and side != room.position.side:
        return DENIED
    try:
        if c.op == "p":
            return _tap(room, room.rules.parse_square(c.args[0]), now, s)
        if c.op == "m":
            move = room.rules.parse_move(c.args[0])
            return _land(room, move.frm, move.to, move.promo, now, s)
    except (IndexError, ValueError):
        return IDLE
    if c.op == "x":
        return Plan(recall=room.take("op"))
    if c.op == "q" and len(c.args) == 2:
        return respond(room, side, c.args[0], c.args[1] == "y")
    return IDLE


def _tap(room: Room, sq: int, now: float, s: Settings) -> Plan:
    """点了棋盘上的一格：自己的棋子是选子，其他格子是落子。"""
    piece = room.position.board[sq]
    if piece != "." and side_of(piece) == room.position.side:
        return _pick(room, sq)
    if not room.selected:
        return IDLE
    return _land(room, room.rules.parse_square(room.selected), sq, "", now, s)


def _pick(room: Room, sq: int) -> Plan:
    rules = room.rules
    legal = rules.legal_moves(room.position)
    moves = [m for m in legal if m.frm == sq]
    if not moves:
        # 清掉之前的选择，免得下一下点到落点时走了别的棋子
        room.selected = ""
        return _hint(room, texts.stuck(room, sq), "halves", "op")
    name, crosses = rules.square_name(sq), _crosses(room, moves)
    if name == room.selected and (room.msgs["halves"] or not crosses):
        return IDLE  # 手抖重复点同一个棋子
    room.selected = name
    recall = room.take("halves", "hint", "op")
    return Plan(sends=_halves(room, legal) if crosses else [], recall=recall)


def _crosses(room: Room, moves: list[Move]) -> bool:
    """起点或落点在另半边，需要另半边的按钮。"""
    rules = room.rules
    own = rules.own_rows[room.position.side]
    return any(rules.row(sq) not in own for m in moves for sq in (m.frm, m.to))


def _halves(room: Room, legal: list[Move]) -> list[Out]:
    """另半边的按钮，与自己半边上下拼成正向的整盘。

    新消息只能排在下面：上方的棋盘消息若是上半边（后手方），接着发下半边即可；
    若是下半边（先手方），要先发上半边，再补发一次自己的下半边。
    """
    rules, pos = room.rules, room.position
    own = rules.own_rows[pos.side]
    rest = tuple(r for r in range(rules.height) if r not in own)
    text = texts.selected(room, legal) if room.selected else rules.rows_name(rest)
    blocks = [(rest, text)]
    if pos.side == "w":
        blocks.append((own, rules.divider))
    return [
        Out("halves", t, board_keyboard(rules, pos, legal, room.id, room.ver, rows, room.selected))
        for rows, t in blocks
    ]


def flip(room: Room, user: str, now: float, s: Settings) -> Plan:
    """/翻页：发出另半边的按钮，用来选已经过河的棋子。"""
    side = room.side_of(user) if room.state == PLAYING else None
    if side is None:
        return DENIED
    if room.paused:
        return resend(room, now, s)  # 停表时棋盘可能没发出来，先重发
    if side != room.position.side:
        return _note(room, "还没轮到你走，不用翻页")
    legal = room.rules.legal_moves(room.position)
    return Plan(sends=_halves(room, legal), recall=room.take("halves"))


def _land(room: Room, frm: int, to: int, promo: str, now: float, s: Settings) -> Plan:
    rules = room.rules
    moves = [m for m in rules.legal_moves(room.position) if m.frm == frm]
    matches = [m for m in moves if m.to == to and (not promo or m.promo == promo)]
    if not matches:
        return _hint(room, texts.targets(room, frm, moves)) if moves else IDLE
    if len(matches) > 1:
        # 兵到底线：先让玩家选升变
        keyboard = promotion_keyboard(room.id, room.ver, rules.move_str(Move(frm, to)))
        return Plan(sends=[Out("op", texts.promotion(), keyboard)], recall=room.take("op"))
    return make_move(room, matches[0], now, s)


def _hint(room: Room, text: str, *drop: str) -> Plan:
    """提示只保留最新一条，内容相同就不重复发；drop 是要一起撤回的槽位。"""
    recall = room.take(*drop)
    if room.hint == text and room.msgs["hint"]:
        return Plan(recall=recall)
    room.hint = text
    return Plan(sends=[Out("hint", text)], recall=room.take("hint") + recall)


def make_move(room: Room, move: Move, now: float, s: Settings) -> Plan:
    rules, pos = room.rules, room.position
    room.push(rules.apply(pos, move), move, rules.notation(pos, move))
    room.timeouts[pos.side] = 0
    return _next_turn(room, now, s)


def _next_turn(room: Room, now: float, s: Settings, note: str = "") -> Plan:
    """局面变化后：判断终局，否则发下一回合的棋盘。"""
    room.ver += 1
    room.pending = None
    room.selected = ""
    recall = room.take(*TRANSIENT)
    outcome = room.rules.outcome(room.positions, room.move_objs)
    if outcome:
        return finish(room, outcome, recall)
    room.deadline = now + s.move_timeout
    return Plan(sends=[_board(room, note=note)], recall=recall)


def _board(room: Room, start: bool = False, note: str = "") -> Out:
    rules, pos = room.rules, room.position
    keyboard = board_keyboard(
        rules, pos, rules.legal_moves(pos), room.id, room.ver, rules.own_rows[pos.side], room.selected
    )
    return Out("board", texts.board(room, start, note), keyboard, image=True)


def finish(room: Room, outcome: Outcome, recall: list[str] | None = None, record: bool = True) -> Plan:
    room.ver += 1
    room.pending = None
    recall = (recall or []) + room.take(*TRANSIENT)
    return Plan(
        sends=[Out("result", texts.result(room, outcome), image=True)],
        recall=recall,
        outcome=outcome,
        record=record,
        remove=True,
    )


# ---------- 超时 ----------
def timeout(room: Room, now: float, s: Settings) -> Plan:
    if room.state == WAITING:
        return Plan(recall=room.take("waiting"), remove=True, record=False)
    rules, pos = room.rules, room.position
    side = pos.side
    if rules.in_check(pos) or room.timeouts[side] >= 1:
        return finish(room, Outcome(other(side), "超时"))
    room.push(rules.pass_turn(pos), PASS, "超时跳过")
    room.timeouts[side] += 1
    return _next_turn(room, now, s, note=texts.timeout_note(room, side))


# ---------- 认输、求和 ----------
def resign(room: Room, user: str) -> Plan:
    if room.state == WAITING:
        return cancel(room, user)
    side = room.side_of(user)
    if side is None:
        return DENIED
    return finish(room, Outcome(other(side), "认输"))


def offer_draw(room: Room, user: str, now: float, s: Settings) -> Plan:
    """/求和：每人每个完整回合（双方各走一步）只能提一次，避免反复 @ 对手刷屏。"""
    side = room.side_of(user) if room.state == PLAYING else None
    if side is None:
        return DENIED
    if room.paused:
        return resend(room, now, s)
    ply = len(room.moves)
    if room.pending and room.pending["by"] != side:
        return finish(room, Outcome(None, "双方同意"))  # 对方已求和，自己也求和即同意
    if room.pending or ply - room.draw_ply.get(side, -2) < 2:
        return _note(room, "这回合已经求过和了，双方各走一步后可以再提")
    room.draw_ply[side] = ply
    room.req_seq += 1
    room.pending = {"id": room.req_seq, "kind": "draw", "by": side}
    keyboard = request_keyboard(room.id, room.ver, room.req_seq)
    return Plan(sends=[Out("req", texts.request(room, side), keyboard)])


def respond(room: Room, side: str, req_id: str, yes: bool) -> Plan:
    pending = room.pending
    if not pending or str(pending["id"]) != req_id:
        return IDLE
    # 自己和自己下时双方是同一人，允许自己回应
    self_play = room.players["w"] == room.players["b"]
    if side == pending["by"] and not self_play:
        return DENIED
    room.pending = None
    if yes:
        return finish(room, Outcome(None, "双方同意"))
    plan = _note(room, texts.rejected())
    plan.recall = room.take("req")
    return plan


def _note(room: Room, text: str) -> Plan:
    return Plan(sends=[Out("notes", text)])


# ---------- 其他 ----------
def resend(room: Room, now: float, s: Settings) -> Plan:
    if room.state != PLAYING:
        return IDLE
    resume(room, now, s)
    # 选中的棋子记在房间里，观众发 /棋局 也不会打断行动方
    sends = [_board(room)]
    if room.msgs["halves"]:
        sends += _halves(room, room.rules.legal_moves(room.position))
    return Plan(sends=sends, recall=room.take("board", "halves", "hint", "notes"))


def admin_end(room: Room) -> Plan:
    recall = room.take("waiting", *TRANSIENT)
    return Plan(
        sends=[Out("text", f"房间 {room.id} 已被管理员结束")],
        recall=recall,
        record=False,
        remove=True,
    )
