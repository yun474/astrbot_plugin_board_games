"""单局对局的状态，以及与 JSON 之间的转换。"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

from .games import GAMES, Move, Rules

WAITING, PLAYING = "waiting", "playing"
# 回合内会被撤回的消息槽位
TRANSIENT = ("board", "halves", "op", "hint", "req", "notes")


def new_msgs() -> dict[str, Any]:
    return {"waiting": "", "board": "", "halves": [], "op": "", "hint": "", "req": "", "notes": []}


@dataclass
class Room:
    id: str
    game: str
    group: str
    platform: str
    creator: str
    state: str = WAITING
    deadline: float = 0.0
    ver: int = 0
    paused: bool = False  # 机器人离线太久或棋盘没发出去，停表等人回来
    players: dict[str, str] = field(default_factory=dict)  # "w"/"b" → 用户
    fens: list[str] = field(default_factory=list)
    moves: list[str] = field(default_factory=list)
    notations: list[str] = field(default_factory=list)
    timeouts: dict[str, int] = field(default_factory=lambda: {"w": 0, "b": 0})
    draw_ply: dict[str, int] = field(default_factory=dict)  # 各方上次求和时的步数
    pending: dict[str, Any] | None = None  # 挂着的求和请求 {"id", "kind": "draw", "by"}
    req_seq: int = 0
    selected: str = ""  # 行动方选中的格子
    hint: str = ""  # 当前提示消息的文字，同样的提示不重复发
    msgs: dict[str, Any] = field(default_factory=new_msgs)
    reply: dict[str, Any] | None = None  # 回复凭证，见 qq/sender.py
    # 运行时缓存，不持久化
    _positions: list = field(default_factory=list, repr=False)

    # ---------- 基本信息 ----------
    @property
    def rules(self) -> Rules:
        return GAMES[self.game]

    @property
    def positions(self) -> list:
        if len(self._positions) != len(self.fens):
            self._positions = [self.rules.from_fen(f) for f in self.fens]
        return self._positions

    @property
    def position(self):
        return self.positions[-1]

    @property
    def move_objs(self) -> list[Move]:
        return [self.rules.parse_move(m) for m in self.moves]

    def side_of(self, user: str) -> str | None:
        """用户执哪一方；自己和自己下时返回当前行动方。"""
        sides = [s for s, u in self.players.items() if u == user]
        if not sides:
            return None
        if len(sides) == 2:
            return self.position.side
        return sides[0]

    def mover(self) -> str:
        return self.players[self.position.side]

    def users(self) -> set[str]:
        return set(self.players.values()) or {self.creator}

    # ---------- 局面变化 ----------
    def start(self, players: dict[str, str]) -> None:
        self.players = players
        self.state = PLAYING
        self.ver = 1
        pos = self.rules.initial()
        self.fens = [self.rules.to_fen(pos)]
        self._positions = [pos]

    def push(self, pos, move: Move, notation: str) -> None:
        self.positions.append(pos)
        self.fens.append(self.rules.to_fen(pos))
        self.moves.append(self.rules.move_str(move))
        self.notations.append(notation)

    # ---------- 消息槽位 ----------
    def store(self, slot: str, msg_id: str) -> None:
        if isinstance(self.msgs.get(slot), list):
            self.msgs[slot].append(msg_id)
        elif slot in self.msgs:
            self.msgs[slot] = msg_id

    def take(self, *slots: str) -> list[str]:
        """取出并清空这些槽位里的消息 ID，用于撤回。"""
        ids: list[str] = []
        for slot in slots:
            value = self.msgs.get(slot)
            if isinstance(value, list):
                ids.extend(value)
                self.msgs[slot] = []
            elif value:
                ids.append(value)
                self.msgs[slot] = ""
        return ids

    # ---------- 持久化 ----------
    def to_dict(self) -> dict[str, Any]:
        data = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Room:
        # 只取当前版本认识的字段，旧存档里多出的字段直接忽略
        known = {f.name for f in fields(cls) if not f.name.startswith("_")}
        room = cls(**{k: v for k, v in data.items() if k in known})
        room.msgs = {**new_msgs(), **(room.msgs or {})}
        return room
