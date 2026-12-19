"""中国象棋棋盘绘制：坐标 A–I（左→右）、1–10（上→下），与按钮一致。"""

from __future__ import annotations

from PIL import Image, ImageDraw

from ..games import Move
from ..games.xiangqi import RULES, XiangqiPosition
from .common import CJK_FONT, font, to_png

CELL = 56
MARGIN = 62
WIDTH = 8 * CELL + 2 * MARGIN
HEIGHT = 9 * CELL + 2 * MARGIN

BG = (238, 210, 156)
LINE = (96, 62, 30)
RED = (186, 28, 28)
BLACK = (30, 30, 30)
FACE = (250, 234, 200)
MARK = (40, 110, 220)


def _xy(col: int, row: int) -> tuple[int, int]:
    return MARGIN + col * CELL, MARGIN + row * CELL


def _grid(draw: ImageDraw.ImageDraw) -> None:
    for row in range(10):
        draw.line([_xy(0, row), _xy(8, row)], fill=LINE, width=2)
    for col in range(9):
        if col in (0, 8):
            draw.line([_xy(col, 0), _xy(col, 9)], fill=LINE, width=2)
        else:
            # 中间的竖线在楚河汉界处断开
            draw.line([_xy(col, 0), _xy(col, 4)], fill=LINE, width=2)
            draw.line([_xy(col, 5), _xy(col, 9)], fill=LINE, width=2)
    for top in (0, 7):
        draw.line([_xy(3, top), _xy(5, top + 2)], fill=LINE, width=2)
        draw.line([_xy(5, top), _xy(3, top + 2)], fill=LINE, width=2)
    x0, y0 = _xy(0, 0)
    x1, y1 = _xy(8, 9)
    draw.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], outline=LINE, width=3)
    river_y = MARGIN + int(4.5 * CELL)
    river = font(CJK_FONT, 28)
    draw.text((_xy(2, 0)[0], river_y), "楚 河", font=river, fill=LINE, anchor="mm")
    draw.text((_xy(6, 0)[0], river_y), "汉 界", font=river, fill=LINE, anchor="mm")
    small = font(CJK_FONT, 16)
    for col in range(9):
        x = _xy(col, 0)[0]
        draw.text((x, MARGIN - 44), "ABCDEFGHI"[col], font=small, fill=LINE, anchor="mm")
        draw.text((x, HEIGHT - MARGIN + 44), "ABCDEFGHI"[col], font=small, fill=LINE, anchor="mm")
    for row in range(10):
        y = _xy(0, row)[1]
        draw.text((MARGIN - 44, y), str(row + 1), font=small, fill=LINE, anchor="mm")
        draw.text((WIDTH - MARGIN + 44, y), str(row + 1), font=small, fill=LINE, anchor="mm")


def render(pos: XiangqiPosition, last: Move | None) -> bytes:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    _grid(draw)
    if last and not last.is_pass:
        # 上一步的起点画小圈
        x, y = _xy(last.frm % 9, last.frm // 9)
        draw.ellipse([x - 9, y - 9, x + 9, y + 9], outline=MARK, width=3)
    check = RULES.king_square(pos, pos.side) if RULES.in_check(pos) else -1
    piece_font = font(CJK_FONT, 30)
    for sq, piece in enumerate(pos.board):
        if piece == ".":
            continue
        x, y = _xy(sq % 9, sq // 9)
        color = RED if piece.isupper() else BLACK
        if last and not last.is_pass and sq == last.to:
            draw.ellipse([x - 29, y - 29, x + 29, y + 29], outline=MARK, width=4)
        if sq == check:
            draw.ellipse([x - 30, y - 30, x + 30, y + 30], outline=(230, 40, 40), width=5)
        draw.ellipse([x - 25, y - 25, x + 25, y + 25], fill=FACE, outline=color, width=3)
        draw.ellipse([x - 20, y - 20, x + 20, y + 20], outline=color, width=1)
        draw.text((x, y), RULES.label(piece), font=piece_font, fill=color, anchor="mm")
    return to_png(image)
