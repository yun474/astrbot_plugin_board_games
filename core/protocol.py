"""按钮回调数据的编码与解码。

格式：bg1|<房间号>|<局面版本 ver>|<操作>[:<参数>...]
局面一变 ver 就变，旧消息上的按钮随之作废。
  p:<格>             点了棋盘上的一格，是选子还是落子由房间状态决定
  m:<走法>           升变走法，如 e7-e8q
  x                  取消升变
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


def encode(room: str, ver: int, op: str, *args: object) -> str:
    return "|".join((PREFIX, room, str(ver), ":".join((op, *map(str, args)))))


def decode(data: str) -> Click | None:
    """不是本插件的按钮，或格式不对，返回 None。"""
    parts = str(data or "").split("|")
    if len(parts) != 4 or parts[0] != PREFIX:
        return None
    try:
        ver = int(parts[2])
    except ValueError:
        return None
    op, *args = parts[3].split(":")
    return Click(parts[1], ver, op, tuple(args))
