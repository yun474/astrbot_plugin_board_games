"""按钮回调数据的编码与解码。

格式：bg1|<房间号>|<局面版本 ver>[.<键盘编号 kb>]|<操作>[:<参数>...]
棋盘类键盘都带编号，用过一次就作废（见 Room.live），避免手抖连点。
  s:<格>:<页>        选中棋子
  m:<走法>           走子，走法如 h8-e8、e7-e8q
  f:<页>[:<格>]      翻页（可保留选中的格）
  x                  取消选择
  d                  求和
  n                  占位，不做任何事
  j / c              等待阶段：加入 / 发起人取消
  q:<请求号>:y|n     同意 / 拒绝请求
"""

from __future__ import annotations

from dataclasses import dataclass

PREFIX = "bg1"


@dataclass(frozen=True)
class Click:
    room: str
    ver: int
    op: str
    args: tuple[str, ...]
    kb: int = 0


def encode(room: str, ver: int, op: str, *args: object, kb: int = 0) -> str:
    tag = f"{ver}.{kb}" if kb else str(ver)
    return "|".join((PREFIX, room, tag, ":".join((op, *map(str, args)))))


def decode(data: str) -> Click | None:
    """不是本插件的按钮，或格式不对，返回 None。"""
    parts = str(data or "").split("|")
    if len(parts) != 4 or parts[0] != PREFIX:
        return None
    try:
        ver, _, kb = parts[2].partition(".")
        numbers = int(ver), int(kb or 0)
    except ValueError:
        return None
    op, *args = parts[3].split(":")
    return Click(parts[1], numbers[0], op, tuple(args), numbers[1])
