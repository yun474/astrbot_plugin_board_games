"""国际象棋棋盘绘制：白方在下，坐标 a–h / 1–8。"""

from __future__ import annotations

from PIL import Image, ImageDraw

from ..games import Move
from ..games.chess import RULES, ChessPosition
from .common import CHESS_FONT, font, to_png

SQ = 64
MARGIN = 28
SIZE = 8 * SQ + 2 * MARGIN

FRAME = (70, 52, 40)
LIGHT = (240, 217, 181)
DARK = (181, 136, 99)
LAST_LIGHT = (226, 214, 120)
LAST_DARK = (190, 172, 80)
CHECK = (224, 88, 76)
COORD = (235, 220, 200)
# 双方都用实心棋形，靠填充色区分黑白
GLYPHS = {"k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}


def render(pos: ChessPosition, last: Move | None) -> bytes:
    image = Image.new("RGB", (SIZE, SIZE), FRAME)
    draw = ImageDraw.Draw(image)
    marked = {last.frm, last.to} if last and not last.is_pass else set()
    check = RULES.king_square(pos, pos.side) if RULES.in_check(pos) else -1
    piece_font = font(CHESS_FONT, 54)
    small = font(CHESS_FONT, 16)
    for sq, piece in enumerate(pos.board):
        col, row = sq % 8, sq // 8
        x, y = MARGIN + col * SQ, MARGIN + row * SQ
        light = (col + row) % 2 == 0
        color = LIGHT if light else DARK
        if sq in marked:
            color = LAST_LIGHT if light else LAST_DARK
        if sq == check:
            color = CHECK
        draw.rectangle([x, y, x + SQ - 1, y + SQ - 1], fill=color)
        if piece != ".":
            white = piece.isupper()
            draw.text(
                (x + SQ // 2, y + SQ // 2 + 2),
                GLYPHS[piece.lower()],
                font=piece_font,
                anchor="mm",
                fill=(255, 255, 255) if white else (28, 28, 28),
                stroke_width=2 if white else 1,
                stroke_fill=(30, 30, 30) if white else (235, 235, 235),
            )
    for i in range(8):
        cx = MARGIN + i * SQ + SQ // 2
        draw.text((cx, SIZE - MARGIN // 2), "abcdefgh"[i], font=small, fill=COORD, anchor="mm")
        draw.text((MARGIN // 2, cx), str(8 - i), font=small, fill=COORD, anchor="mm")
    return to_png(image)
