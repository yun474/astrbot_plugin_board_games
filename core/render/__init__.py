"""棋盘图片：局面 → PNG 字节。绘图是同步的，调用方应放进线程里跑。"""

from __future__ import annotations

from ..room import Room
from . import chess_board, xiangqi_board

RENDERERS = {"xiangqi": xiangqi_board.render, "chess": chess_board.render}
# 原图尺寸（宽, 高），用于计算消息里的显示高度
SIZES = {
    "xiangqi": (xiangqi_board.WIDTH, xiangqi_board.HEIGHT),
    "chess": (chess_board.SIZE, chess_board.SIZE),
}


def render_room(room: Room) -> bytes:
    last = room.rules.parse_move(room.moves[-1]) if room.moves else None
    return RENDERERS[room.game](room.position, last)
