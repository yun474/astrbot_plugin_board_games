"""棋类规则的通用接口。

规则层只处理局面与走法，不涉及 QQ、图片和房间，便于单独测试。
棋盘统一用一维元组表示：下标 = 行 * 宽 + 列，第 0 行在最上方；
"." 表示空格，大写为先手方（红 / 白，记作 "w"），小写为后手方（黑，记作 "b"）。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Move:
    frm: int
    to: int
    promo: str = ""  # 国际象棋升变：q / r / b / n

    @property
    def is_pass(self) -> bool:
        return self.frm < 0


# 超时跳过一步时使用的"空着"
PASS = Move(-1, -1)


@dataclass(frozen=True)
class Outcome:
    winner: str | None  # "w" / "b"；None 表示和棋
    reason: str


def other(side: str) -> str:
    return "b" if side == "w" else "w"


def side_of(piece: str) -> str:
    return "w" if piece.isupper() else "b"


class Rules:
    """各棋种规则的基类。"""

    key = ""
    name = ""  # 全称，如"中国象棋"
    short = ""  # 简称，如"象棋"
    aliases: tuple[str, ...] = ()  # /开始下棋 还认得的其他叫法
    width = 0
    height = 0
    side_names = {"w": "", "b": ""}
    side_icons = {"w": "", "b": ""}
    labels: dict[str, str] = {}  # 棋子 → 按钮上的单字
    # 棋盘消息的按钮显示各方自己半边的行号（0 为最上方），其余的行是另半边
    own_rows: dict[str, tuple[int, ...]] = {}
    divider = ""  # 拼整盘时下半块消息的文字

    # ---------- 坐标 ----------
    def col(self, sq: int) -> int:
        return sq % self.width

    def row(self, sq: int) -> int:
        return sq // self.width

    def square(self, col: int, row: int) -> int:
        return row * self.width + col

    def square_name(self, sq: int) -> str:
        raise NotImplementedError

    def parse_square(self, name: str) -> int:
        raise NotImplementedError

    def display_square(self, sq: int) -> str:
        """给玩家看的坐标写法。"""
        return self.square_name(sq)

    def rows_name(self, rows: tuple[int, ...]) -> str:
        first, last = (self.square_name(self.square(0, r))[1:] for r in (rows[0], rows[-1]))
        return f"第 {first}–{last} 行"

    # ---------- 走法字符串（持久化与回调数据共用） ----------
    def move_str(self, move: Move) -> str:
        if move.is_pass:
            return "pass"
        return self.square_name(move.frm) + "-" + self.square_name(move.to) + move.promo

    def parse_move(self, text: str) -> Move:
        if text == "pass":
            return PASS
        frm, rest = text.split("-", 1)
        promo = rest[-1] if rest and rest[-1] in "qrbn" else ""
        to = rest[:-1] if promo else rest
        return Move(self.parse_square(frm), self.parse_square(to), promo)

    # ---------- 需要子类实现 ----------
    def initial(self):
        raise NotImplementedError

    def from_fen(self, fen: str):
        raise NotImplementedError

    def to_fen(self, pos) -> str:
        raise NotImplementedError

    def legal_moves(self, pos) -> list[Move]:
        raise NotImplementedError

    def apply(self, pos, move: Move):
        raise NotImplementedError

    def pass_turn(self, pos):
        raise NotImplementedError

    def in_check(self, pos) -> bool:
        raise NotImplementedError

    def outcome(self, positions: list, moves: list[Move]) -> Outcome | None:
        """判断最后一个局面是否终局；positions[i] 由 moves[i-1] 走出。"""
        raise NotImplementedError

    def notation(self, pos, move: Move) -> str:
        raise NotImplementedError

    # ---------- 通用辅助 ----------
    def moves_from(self, pos, sq: int, legal: list[Move] | None = None) -> list[Move]:
        legal = self.legal_moves(pos) if legal is None else legal
        return [m for m in legal if m.frm == sq]

    def label(self, piece: str) -> str:
        return self.labels.get(piece, "·")

    def count(self, pos, side: str) -> int:
        return sum(1 for p in pos.board if p != "." and side_of(p) == side)

    def king_square(self, pos, side: str) -> int:
        return pos.board.index("K" if side == "w" else "k")

    def perft(self, pos, depth: int) -> int:
        """穷举 depth 步内的局面数，用于校验走法生成。"""
        if depth == 0:
            return 1
        moves = self.legal_moves(pos)
        if depth == 1:
            return len(moves)
        return sum(self.perft(self.apply(pos, m), depth - 1) for m in moves)
