"""把局面和选择状态排成按钮矩阵（纯数据，不发消息）。

颜色规则：蓝框（1）= 现在点它有用；蓝底（4）= 已选中；黑框（0）= 其他。
棋盘键盘：前若干列是半个棋盘，最后一列是功能键「取 和 · · ⇅」。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial

from .games import Move, Rules
from .games.base import side_of
from .protocol import encode

STYLE_PLAIN, STYLE_ACTIVE, STYLE_SELECTED = 0, 1, 4
FLIP_LABEL = "⇅"  # 翻到另半盘

# 按钮权限：mover 当前行动方、players 双方、opponent 请求的对方、creator 发起人、all 所有人
PERM_MOVER, PERM_PLAYERS, PERM_OPPONENT, PERM_CREATOR, PERM_ALL = (
    "mover", "players", "opponent", "creator", "all",
)


@dataclass(frozen=True)
class Button:
    label: str
    data: str
    style: int = STYLE_PLAIN
    perm: str = PERM_MOVER


Keyboard = list[list[Button]]


@dataclass(frozen=True)
class BoardView:
    keyboard: Keyboard
    page: int
    selected: int | None
    targets_here: int  # 当前页内的目标数
    targets_other: int  # 另一页的目标数


def page_of(rules: Rules, sq: int, prefer: int) -> int:
    """格子所在的页；两页都有（国际象棋重叠行）时用 prefer。"""
    row = rules.row(sq)
    if row in rules.pages[prefer]:
        return prefer
    return next(i for i, rows in enumerate(rules.pages) if row in rows)


def board_view(
    rules: Rules,
    pos,
    legal: list[Move],
    room: str,
    ver: int,
    kb: int,
    page: int,
    selected: int | None = None,
    auto_flip: bool = True,
) -> BoardView:
    enc = partial(encode, room, ver, kb=kb)
    side = pos.side
    movable = {m.frm for m in legal}
    targets = {m.to for m in legal if m.frm == selected} if selected is not None else set()
    if auto_flip and selected is not None and targets:
        # 自动翻页（仅选子时）：当前页没有目标、另一页有，就直接切过去
        here = [t for t in targets if rules.row(t) in rules.pages[page]]
        if not here:
            page = page_of(rules, next(iter(targets)), page)
    rows = rules.pages[page]
    here = sum(1 for t in targets if rules.row(t) in rows)
    other_page = (page + 1) % len(rules.pages)

    keyboard: Keyboard = []
    for row in rows:
        line: list[Button] = []
        for col in range(rules.width):
            sq = rules.square(col, row)
            piece = pos.board[sq]
            name = rules.square_name(sq)
            label = rules.label(piece) if piece != "." else "·"
            own = piece != "." and side_of(piece) == side
            if selected is None:
                if own and sq in movable:
                    line.append(Button(label, enc("s", name, page), STYLE_ACTIVE))
                else:
                    line.append(Button(label, enc("n")))
            elif sq == selected:
                line.append(Button(label, enc("x"), STYLE_SELECTED))
            elif sq in targets:
                move = rules.square_name(selected) + "-" + name
                text = "◎" if piece == "." else label
                line.append(Button(text, enc("m", move), STYLE_ACTIVE))
            elif own and sq in movable:
                # 点另一枚己方棋子直接换选
                line.append(Button(label, enc("s", name, page)))
            else:
                line.append(Button(label, enc("n")))
        keyboard.append(line)

    sel = rules.square_name(selected) if selected is not None else ""
    flip_args = (other_page, sel) if sel else (other_page,)
    controls = [
        Button("取", enc("x")) if sel else Button("·", enc("n")),
        Button("和", enc("d"), perm=PERM_PLAYERS),
        Button("·", enc("n")),
        Button("·", enc("n")),
        Button(FLIP_LABEL, enc("f", *flip_args), STYLE_ACTIVE),
    ]
    for line, control in zip(keyboard, controls, strict=True):
        line.append(control)
    return BoardView(keyboard, page, selected, here, len(targets) - here)


def promotion_keyboard(room: str, ver: int, kb: int, move: str) -> Keyboard:
    """兵走到底线后的升变选择，一行按钮少，可以写全称。"""
    enc = partial(encode, room, ver, kb=kb)
    choices = [("皇后", "q"), ("车", "r"), ("象", "b"), ("马", "n")]
    line = [
        Button(text, enc("m", move + code), STYLE_ACTIVE)
        for text, code in choices
    ]
    line.append(Button("取消", enc("x")))
    return [line]


def waiting_keyboard(room: str) -> Keyboard:
    return [[
        Button("加入对局", encode(room, 0, "j"), STYLE_ACTIVE, PERM_ALL),
        Button("取消", encode(room, 0, "c"), STYLE_PLAIN, PERM_CREATOR),
    ]]


def request_keyboard(room: str, ver: int, req_id: int) -> Keyboard:
    return [[
        Button("同意", encode(room, ver, "q", req_id, "y"), STYLE_ACTIVE, PERM_OPPONENT),
        Button("拒绝", encode(room, ver, "q", req_id, "n"), STYLE_PLAIN, PERM_OPPONENT),
    ]]
