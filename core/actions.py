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

# 回执码：0 成功，1 操作失败，3 重复操作，4 无权限；点击的反馈只靠回执，不发文字
ACK_OK, ACK_FAILED, ACK_REPEATED, ACK_DENIED = 0, 1, 3, 4


@dataclass
class Settings:
    move_timeout: int = 90
    join_timeout: int = 110
    self_play: bool = False


@dataclass
class Out:
    slot: str  # 房间的消息槽位，或 checkmate / result / text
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
FAILED = Plan(ack=ACK_FAILED, changed=False)
REPEATED = Plan(ack=ACK_REPEATED, changed=False)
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
    return Plan(sends=_boards(room, start=True), recall=room.take("waiting"))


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
    tapped = c.op == "p" and plan.ack != ACK_DENIED and room.ver == c.ver
    if tapped and not plan.sends and _incomplete(room):
        # 超时换手只发了一条，或第二条没发出来：人回来点了棋盘，这时补齐
        return resend(room, now, s)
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
        return FAILED
    return _land(room, room.rules.parse_square(room.selected), sq, "", now, s)


def _pick(room: Room, sq: int) -> Plan:
    name = room.rules.square_name(sq)
    if all(m.frm != sq for m in room.rules.legal_moves(room.position)):
        # 走不了的棋子：清掉之前的选择，免得下一下点到落点时走了别的棋子
        room.selected = ""
        return Plan(ack=ACK_FAILED, recall=room.take("op"))
    if name == room.selected:
        return REPEATED  # 已经选着它，保持选中
    room.selected = name
    return Plan(recall=room.take("op"))


def _land(room: Room, frm: int, to: int, promo: str, now: float, s: Settings) -> Plan:
    rules = room.rules
    matches = [
        m for m in rules.legal_moves(room.position)
        if m.frm == frm and m.to == to and (not promo or m.promo == promo)
    ]
    if not matches:
        return FAILED  # 走不到，选中的棋子不变
    if len(matches) > 1:
        # 兵到底线：先让玩家选升变
        keyboard = promotion_keyboard(room.id, room.ver, rules.move_str(Move(frm, to)))
        return Plan(sends=[Out("op", texts.promotion(), keyboard)], recall=room.take("op"))
    return make_move(room, matches[0], now, s)


def make_move(room: Room, move: Move, now: float, s: Settings) -> Plan:
    rules, pos = room.rules, room.position
    room.push(rules.apply(pos, move), move, rules.notation(pos, move))
    room.timeouts[pos.side] = 0
    return _next_turn(room, now, s)


def _next_turn(room: Room, now: float, s: Settings, note: str = "", brief: bool = False) -> Plan:
    """局面变化后：判断终局，否则发下一回合的棋盘。"""
    room.ver += 1
    room.pending = None
    room.selected = ""
    recall = room.take(*TRANSIENT)
    outcome = room.rules.outcome(room.positions, room.move_objs)
    if outcome:
        return finish(room, outcome, recall)
    room.deadline = now + s.move_timeout
    return Plan(sends=_boards(room, note=note, brief=brief), recall=recall)


def _needs_full(room: Room, legal: list[Move]) -> bool:
    """有棋子能走到另半边，或已经在另半边且能走。"""
    rules = room.rules
    own = rules.own_rows[room.position.side]
    return any(rules.row(sq) not in own for m in legal for sq in (m.frm, m.to))


def _incomplete(room: Room) -> bool:
    """需要整盘按钮，但群里只有其中一条。"""
    return not room.msgs["halves"] and _needs_full(room, room.rules.legal_moves(room.position))


def _boards(room: Room, start: bool = False, note: str = "", brief: bool = False) -> list[Out]:
    """本回合的棋盘：用不到另半边时发一条；否则发两条，上半盘带图、下半盘接在后面。

    按钮一次发齐，选子和落子都不再补发。brief 为真时只发自己半边，用于超时换手。
    """
    rules, pos = room.rules, room.position
    legal = rules.legal_moves(pos)
    text = texts.board(room, start, note)

    def keyboard(rows) -> Keyboard:
        return board_keyboard(rules, pos, legal, room.id, room.ver, rows)

    if brief or not _needs_full(room, legal):
        return [Out("board", text, keyboard(rules.own_rows[pos.side]), image=True)]
    middle = rules.height // 2
    return [
        Out("board", text, keyboard(range(middle)), image=True),
        Out("halves", rules.divider, keyboard(range(middle, rules.height))),
    ]


def finish(room: Room, outcome: Outcome, recall: list[str] | None = None, record: bool = True) -> Plan:
    room.ver += 1
    room.pending = None
    recall = (recall or []) + room.take(*TRANSIENT)
    # 将死先单独亮相，再宣布胜负；认输、超时、困毙等不触发
    mate = [Out("checkmate", texts.CHECKMATE)] if outcome.reason == "将死" else []
    return Plan(
        sends=[*mate, Out("result", texts.result(room, outcome), image=True)],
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
    # QQ 同一条消息最多回复 5 次：走子 2 条 + 双方各超时一次 + 结算，超时只能各发 1 条
    return _next_turn(room, now, s, note=texts.timeout_note(room, side), brief=True)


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
    return Plan(sends=_boards(room), recall=room.take("board", "halves", "notes"))


def admin_end(room: Room) -> Plan:
    recall = room.take("waiting", *TRANSIENT)
    return Plan(
        sends=[Out("text", f"房间 {room.id} 已被管理员结束")],
        recall=recall,
        record=False,
        remove=True,
    )
