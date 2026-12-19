"""把局面和选择状态排成按钮矩阵（纯数据，不发消息）。

颜色规则：蓝框（1）= 现在点它有用；蓝底（4）= 已选中；黑框（0）= 其他。
棋盘键盘一格一个按钮，每条消息放得下半个棋盘；翻页、求和、认输用消息里的蓝字指令，不占按钮。
"""

from __future__ import annotations

from dataclasses import dataclass

from .games import Move, Rules
from .protocol import encode

STYLE_PLAIN, STYLE_ACTIVE, STYLE_SELECTED = 0, 1, 4

# 按钮权限：mover 当前行动方、opponent 请求的对方、creator 发起人、all 所有人
PERM_MOVER, PERM_OPPONENT, PERM_CREATOR, PERM_ALL = "mover", "opponent", "creator", "all"


@dataclass(frozen=True)
class Button:
    label: str
    data: str
    style: int = STYLE_PLAIN
    perm: str = PERM_MOVER


Keyboard = list[list[Button]]


def board_keyboard(
    rules: Rules,
    pos,
    legal: list[Move],
    room: str,
    ver: int,
    rows: tuple[int, ...],
    selected: str = "",
) -> Keyboard:
    """指定几行棋盘的按钮，一格一个；按钮只带坐标，含义由房间状态决定。"""
    movable = {m.frm for m in legal}
    chosen = rules.parse_square(selected) if selected else -1
    targets = {m.to for m in legal if m.frm == chosen}
    keyboard: Keyboard = []
    for row in rows:
        line: list[Button] = []
        for col in range(rules.width):
            sq = rules.square(col, row)
            piece = pos.board[sq]
            label = rules.label(piece) if piece != "." else "·"
            style = STYLE_PLAIN
            if sq == chosen:
                style = STYLE_SELECTED
            elif sq in targets:
                label, style = ("◎" if piece == "." else label), STYLE_ACTIVE
            elif not selected and sq in movable:
                style = STYLE_ACTIVE
            line.append(Button(label, encode(room, ver, "p", rules.square_name(sq)), style))
        keyboard.append(line)
    return keyboard


def promotion_keyboard(room: str, ver: int, move: str) -> Keyboard:
    """兵走到底线后的升变选择，一行按钮少，可以写全称。"""
    choices = [("皇后", "q"), ("车", "r"), ("象", "b"), ("马", "n")]
    line = [
        Button(text, encode(room, ver, "m", move + code), STYLE_ACTIVE)
        for text, code in choices
    ]
    line.append(Button("取消", encode(room, ver, "x")))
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
