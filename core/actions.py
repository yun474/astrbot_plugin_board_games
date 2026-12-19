"""对局流程：每个动作只改房间状态，并返回"要发什么、要撤回什么"的计划。

这里不做任何网络操作，方便用假时钟单测；真正的发送由 manager 执行。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from . import texts
from .games import PASS, Move, Outcome, other
from .protocol import Click
from .room import PLAYING, TRANSIENT, WAITING, Room
from .views import (
    Keyboard,
    board_view,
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
    slot: str  # waiting / board / op / req / notes / result / text
    text: str
    keyboard: Keyboard | None = None
    image: bool = False
    kb: int = 0  # 键盘编号，发送成功后启用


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
    return Plan(sends=[_new_board(room, start=True)], recall=room.take("waiting"))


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
    used = c.op in ("s", "m", "f", "x") and c.kb not in room.live
    if c.ver != room.ver or used:
        # 旧消息上的按钮，或这组已经点过（手抖连点）；停表时说明棋盘没发出来，重发一张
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
    pos = room.position
    if c.op in ("s", "m", "f", "x") and side != pos.side:
        return DENIED
    rules = room.rules
    try:
        if c.op == "s":
            return _select(room, rules.parse_square(c.args[0]), int(c.args[1]))
        if c.op == "f":
            sel = rules.parse_square(c.args[1]) if len(c.args) > 1 and c.args[1] else None
            return _select(room, sel, int(c.args[0]), flip=True)
        if c.op == "m":
            return _move_click(room, c.args[0], now, s)
    except (IndexError, ValueError):
        return IDLE
    if c.op == "x":
        room.live = [room.board_kb]  # 回到棋盘消息重新选子
        return Plan(recall=room.take("op"), changed=True)
    if c.op == "d":
        return offer_draw(room, side)
    if c.op == "q" and len(c.args) == 2:
        return respond(room, side, c.args[0], c.args[1] == "y")
    return IDLE


def _select(room: Room, sq: int | None, page: int, flip: bool = False) -> Plan:
    rules, pos = room.rules, room.position
    if not 0 <= page < len(rules.pages):
        return IDLE
    legal = rules.legal_moves(pos)
    if sq is not None and not any(m.frm == sq for m in legal):
        if not flip:
            return IDLE
        sq = None
    # 玩家主动翻页时尊重他要看的页，不再自动跳回
    kb = room.new_kb()
    view = board_view(rules, pos, legal, room.id, room.ver, kb, page, sq, auto_flip=not flip)
    if sq is None:
        text = texts.page(room, view.page)
    else:
        text = texts.selected(room, sq, view.targets_here, view.targets_other)
    return Plan(sends=[Out("op", text, view.keyboard, kb=kb)], recall=room.take("op"))


def _move_click(room: Room, text: str, now: float, s: Settings) -> Plan:
    rules, pos = room.rules, room.position
    wanted = rules.parse_move(text)
    matches = [m for m in rules.legal_moves(pos) if m.frm == wanted.frm and m.to == wanted.to]
    if not matches:
        return IDLE
    if wanted.promo:
        matches = [m for m in matches if m.promo == wanted.promo]
        if not matches:
            return IDLE
    elif len(matches) > 1:
        # 兵到底线：先让玩家选升变
        kb = room.new_kb()
        keyboard = promotion_keyboard(room.id, room.ver, kb, text)
        return Plan(sends=[Out("op", texts.promotion(), keyboard, kb=kb)], recall=room.take("op"))
    return make_move(room, matches[0], now, s)


def make_move(room: Room, move: Move, now: float, s: Settings) -> Plan:
    rules, pos = room.rules, room.position
    room.push(rules.apply(pos, move), move, rules.notation(pos, move))
    room.timeouts[pos.side] = 0
    return _next_turn(room, now, s)


def _next_turn(room: Room, now: float, s: Settings, note: str = "") -> Plan:
    """局面变化后：判断终局，否则发下一回合的棋盘。"""
    room.ver += 1
    room.pending = None
    room.live = []
    recall = room.take(*TRANSIENT)
    outcome = room.rules.outcome(room.positions, room.move_objs)
    if outcome:
        return finish(room, outcome, recall)
    room.deadline = now + s.move_timeout
    return Plan(sends=[_new_board(room, note=note)], recall=recall)


def _new_board(room: Room, start: bool = False, note: str = "") -> Out:
    """新局面的棋盘。旧键盘已随 ver 作废，新键盘直接启用：
    消息已送达但没收到回包时，按钮也能用。"""
    out = _board(room, start, note)
    room.activate("board", out.kb)
    return out


def _board(room: Room, start: bool = False, note: str = "") -> Out:
    rules, pos = room.rules, room.position
    kb = room.new_kb()
    view = board_view(
        rules, pos, rules.legal_moves(pos), room.id, room.ver, kb, rules.default_page[pos.side]
    )
    return Out("board", texts.board(room, start, note), view.keyboard, image=True, kb=kb)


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


def offer_draw(room: Room, side: str) -> Plan:
    """求和：每人每个完整回合（双方各走一步）只能提一次，避免反复 @ 对手刷屏。"""
    ply = len(room.moves)
    if room.pending and room.pending["by"] != side:
        return finish(room, Outcome(None, "双方同意"))  # 对方已求和，自己也点「和」即同意
    if room.pending or ply - room.draw_ply.get(side, -2) < 2:
        return IDLE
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
    # 不撤回操作消息：观众发 /棋局 时不打断行动方正在进行的选子
    return Plan(sends=[_board(room)], recall=room.take("board", "notes"))


def admin_end(room: Room) -> Plan:
    recall = room.take("waiting", *TRANSIENT)
    return Plan(
        sends=[Out("text", f"房间 {room.id} 已被管理员结束")],
        recall=recall,
        record=False,
        remove=True,
    )
