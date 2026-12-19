"""棋种注册表：新增棋种只需实现 Rules 并登记在这里。"""

from .base import PASS, Move, Outcome, Rules, other
from .chess import RULES as CHESS
from .xiangqi import RULES as XIANGQI

GAMES: dict[str, Rules] = {XIANGQI.key: XIANGQI, CHESS.key: CHESS}


def find_game(text: str) -> Rules | None:
    """按全称、简称、英文键或别名查找棋种。"""
    text = text.strip().lower()
    for rules in GAMES.values():
        if text in (rules.key, rules.name, rules.short, *rules.aliases):
            return rules
    return None


__all__ = ["GAMES", "PASS", "Move", "Outcome", "Rules", "find_game", "other"]
