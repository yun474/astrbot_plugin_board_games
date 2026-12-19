"""战绩：按群统计每人每个棋种的胜 / 和 / 负。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .games import Outcome


def write_json(path: Path, data: object) -> None:
    """先写临时文件再替换，避免写到一半崩溃留下坏文件。"""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


class Stats:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data: dict[str, dict[str, dict[str, list[int]]]] = {}
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))

    def get(self, group: str, user: str) -> dict[str, list[int]]:
        return self.data.get(group, {}).get(user, {})

    def record(self, group: str, game: str, players: dict[str, str], outcome: Outcome) -> None:
        if players.get("w") == players.get("b"):
            return  # 自己和自己下不计战绩
        for side, user in players.items():
            row = self.data.setdefault(group, {}).setdefault(user, {}).setdefault(game, [0, 0, 0])
            if outcome.winner is None:
                row[1] += 1
            elif outcome.winner == side:
                row[0] += 1
            else:
                row[2] += 1
        write_json(self.path, self.data)
