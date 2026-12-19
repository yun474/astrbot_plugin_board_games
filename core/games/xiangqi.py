"""中国象棋规则。

坐标：列 a–i 从左到右，行 1–10 从上到下（黑方在上，红方在下）。
棋子：R 车、N 马、B 相、A 仕、K 帅、C 炮、P 兵（小写为黑方）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .base import PASS, Move, Outcome, Rules, other, side_of

W, H = 9, 10
START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"

ORTH = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE = ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))
CN_NUM = "零一二三四五六七八九"
NAMES = {
    "R": "车", "N": "马", "B": "相", "A": "仕", "K": "帅", "C": "炮", "P": "兵",
    "r": "车", "n": "马", "b": "象", "a": "士", "k": "将", "c": "炮", "p": "卒",
}
# 连续多少步（半回合）无吃子判和
NO_CAPTURE_LIMIT = 120


@dataclass(frozen=True)
class XiangqiPosition:
    board: tuple[str, ...]
    side: str
    halfmove: int = 0  # 距上次吃子的步数
    fullmove: int = 1

    def key(self) -> str:
        return "".join(self.board) + self.side


def _inside(c: int, r: int) -> bool:
    return 0 <= c < W and 0 <= r < H


def _in_palace(c: int, r: int, side: str) -> bool:
    return 3 <= c <= 5 and (7 <= r <= 9 if side == "w" else 0 <= r <= 2)


def _own_half(r: int, side: str) -> bool:
    return r >= 5 if side == "w" else r <= 4


def _crossed(r: int, side: str) -> bool:
    return r <= 4 if side == "w" else r >= 5


class XiangqiRules(Rules):
    key = "xiangqi"
    name = "中国象棋"
    short = "象棋"
    width = W
    height = H
    side_names = {"w": "红", "b": "黑"}
    side_icons = {"w": "🔴", "b": "⚫"}
    labels = {
        "R": "车", "N": "马", "B": "相", "A": "仕", "K": "帅", "C": "炮", "P": "兵",
        "r": "車", "n": "馬", "b": "象", "a": "士", "k": "将", "c": "砲", "p": "卒",
    }
    pages = ((0, 1, 2, 3, 4), (5, 6, 7, 8, 9))
    page_names = ("上半盘", "下半盘")
    default_page = {"w": 1, "b": 0}

    # ---------- 坐标与 FEN ----------
    def square_name(self, sq: int) -> str:
        return "abcdefghi"[sq % W] + str(sq // W + 1)

    def display_square(self, sq: int) -> str:
        # 象棋坐标与棋盘图一致，用大写列名，如 H8
        return self.square_name(sq).upper()

    def parse_square(self, name: str) -> int:
        col = "abcdefghi".index(name[0].lower())
        row = int(name[1:]) - 1
        if not _inside(col, row):
            raise ValueError(name)
        return row * W + col

    def initial(self) -> XiangqiPosition:
        return self.from_fen(START_FEN)

    def from_fen(self, fen: str) -> XiangqiPosition:
        parts = fen.split()
        board: list[str] = []
        for line in parts[0].split("/"):
            for ch in line:
                board.extend("." * int(ch) if ch.isdigit() else ch)
        if len(board) != W * H:
            raise ValueError("FEN 棋盘大小不对")
        halfmove = int(parts[4]) if len(parts) > 4 else 0
        fullmove = int(parts[5]) if len(parts) > 5 else 1
        return XiangqiPosition(tuple(board), parts[1], halfmove, fullmove)

    def to_fen(self, pos: XiangqiPosition) -> str:
        rows = []
        for r in range(H):
            line, empty = "", 0
            for p in pos.board[r * W:(r + 1) * W]:
                if p == ".":
                    empty += 1
                    continue
                if empty:
                    line, empty = line + str(empty), 0
                line += p
            rows.append(line + (str(empty) if empty else ""))
        return f"{'/'.join(rows)} {pos.side} - - {pos.halfmove} {pos.fullmove}"

    # ---------- 走法生成 ----------
    def _pseudo(self, pos: XiangqiPosition) -> list[Move]:
        board, side = pos.board, pos.side
        out: list[Move] = []

        def add(frm: int, c: int, r: int) -> None:
            target = board[r * W + c]
            if target == "." or side_of(target) != side:
                out.append(Move(frm, r * W + c))

        for sq, piece in enumerate(board):
            if piece == "." or side_of(piece) != side:
                continue
            c, r = sq % W, sq // W
            kind = piece.upper()
            if kind == "R":
                for dc, dr in ORTH:
                    nc, nr = c + dc, r + dr
                    while _inside(nc, nr):
                        add(sq, nc, nr)
                        if board[nr * W + nc] != ".":
                            break
                        nc, nr = nc + dc, nr + dr
            elif kind == "C":
                for dc, dr in ORTH:
                    nc, nr = c + dc, r + dr
                    while _inside(nc, nr) and board[nr * W + nc] == ".":
                        out.append(Move(sq, nr * W + nc))
                        nc, nr = nc + dc, nr + dr
                    # 越过炮架找第一个子，敌子可吃
                    nc, nr = nc + dc, nr + dr
                    while _inside(nc, nr):
                        target = board[nr * W + nc]
                        if target != ".":
                            if side_of(target) != side:
                                out.append(Move(sq, nr * W + nc))
                            break
                        nc, nr = nc + dc, nr + dr
            elif kind == "N":
                for dc, dr in HORSE:
                    nc, nr = c + dc, r + dr
                    if not _inside(nc, nr):
                        continue
                    # 蹩马腿：沿长边方向的第一格必须为空
                    lc = c + (dc // 2 if abs(dc) == 2 else 0)
                    lr = r + (dr // 2 if abs(dr) == 2 else 0)
                    if board[lr * W + lc] == ".":
                        add(sq, nc, nr)
            elif kind == "B":
                for dc, dr in DIAG:
                    nc, nr = c + 2 * dc, r + 2 * dr
                    # 塞象眼、不能过河
                    if (
                        _inside(nc, nr)
                        and _own_half(nr, side)
                        and board[(r + dr) * W + c + dc] == "."
                    ):
                        add(sq, nc, nr)
            elif kind == "A":
                for dc, dr in DIAG:
                    if _in_palace(c + dc, r + dr, side):
                        add(sq, c + dc, r + dr)
            elif kind == "K":
                for dc, dr in ORTH:
                    if _in_palace(c + dc, r + dr, side):
                        add(sq, c + dc, r + dr)
            elif kind == "P":
                fwd = -1 if side == "w" else 1
                if _inside(c, r + fwd):
                    add(sq, c, r + fwd)
                if _crossed(r, side):
                    for dc in (1, -1):
                        if _inside(c + dc, r):
                            add(sq, c + dc, r)
        return out

    def _king_attacked(self, board: tuple[str, ...], side: str) -> bool:
        """side 方的帅/将是否被攻击（包括将帅照面）。"""
        k = board.index("K" if side == "w" else "k")
        kc, kr = k % W, k // W
        enemy = other(side)
        rook, cannon, horse, pawn, king = (
            ("r", "c", "n", "p", "k") if enemy == "b" else ("R", "C", "N", "P", "K")
        )
        for dc, dr in ORTH:
            c, r, screened = kc + dc, kr + dr, False
            while _inside(c, r):
                p = board[r * W + c]
                if p != ".":
                    if not screened:
                        if p == rook or (p == king and dc == 0):
                            return True
                        screened = True
                    else:
                        if p == cannon:
                            return True
                        break
                c, r = c + dc, r + dr
        for dc, dr in HORSE:
            c, r = kc + dc, kr + dr
            if _inside(c, r) and board[r * W + c] == horse:
                # 马从 (c, r) 跳到帅的位置，马腿在马旁边沿长边方向的一格
                lc = c - (dc // 2 if abs(dc) == 2 else 0)
                lr = r - (dr // 2 if abs(dr) == 2 else 0)
                if board[lr * W + lc] == ".":
                    return True
        fwd = 1 if enemy == "b" else -1  # 敌方兵的前进方向
        r = kr - fwd
        if _inside(kc, r) and board[r * W + kc] == pawn:
            return True
        for dc in (1, -1):
            c = kc + dc
            if _inside(c, kr) and board[kr * W + c] == pawn and _crossed(kr, enemy):
                return True
        return False

    def legal_moves(self, pos: XiangqiPosition) -> list[Move]:
        legal = []
        for move in self._pseudo(pos):
            board = list(pos.board)
            board[move.to], board[move.frm] = board[move.frm], "."
            if not self._king_attacked(tuple(board), pos.side):
                legal.append(move)
        return legal

    def apply(self, pos: XiangqiPosition, move: Move) -> XiangqiPosition:
        board = list(pos.board)
        captured = board[move.to] != "."
        board[move.to], board[move.frm] = board[move.frm], "."
        return XiangqiPosition(
            tuple(board),
            other(pos.side),
            0 if captured else pos.halfmove + 1,
            pos.fullmove + (1 if pos.side == "b" else 0),
        )

    def pass_turn(self, pos: XiangqiPosition) -> XiangqiPosition:
        return XiangqiPosition(
            pos.board,
            other(pos.side),
            pos.halfmove + 1,
            pos.fullmove + (1 if pos.side == "b" else 0),
        )

    def in_check(self, pos: XiangqiPosition) -> bool:
        return self._king_attacked(pos.board, pos.side)

    # ---------- 终局判定 ----------
    def outcome(self, positions: list, moves: list[Move]) -> Outcome | None:
        pos = positions[-1]
        if not self.legal_moves(pos):
            # 象棋规则：被将死或困毙都判负
            reason = "将死" if self.in_check(pos) else "困毙"
            return Outcome(other(pos.side), reason)
        key = pos.key()
        seen = [i for i, p in enumerate(positions) if p.key() == key]
        if len(seen) >= 3:
            # 简化的长将规则：只看最近一个循环（上一次出现到现在），
            # 只有一方每步都在将军判该方负，双方都在将军判和，否则按三次重复判和
            always: dict[str, bool] = {}
            for i in range(seen[-2] + 1, len(positions)):
                mover = positions[i - 1].side
                checked = not moves[i - 1].is_pass and self.in_check(positions[i])
                always[mover] = always.get(mover, True) and checked
            checkers = [s for s, v in always.items() if v]
            if len(checkers) == 1:
                return Outcome(other(checkers[0]), "长将")
            return Outcome(None, "长将判和" if checkers else "三次重复")
        if pos.halfmove >= NO_CAPTURE_LIMIT:
            return Outcome(None, "自然限着")
        return None

    # ---------- 中文记谱 ----------
    def notation(self, pos: XiangqiPosition, move: Move) -> str:
        if move.is_pass:
            return "超时跳过"
        piece = pos.board[move.frm]
        side = pos.side
        fc, fr = move.frm % W, move.frm // W
        tc, tr = move.to % W, move.to // W

        def file_no(c: int) -> int:
            # 红方从自己右手边数起（I 列为一），黑方同理（A 列为 1）
            return 9 - c if side == "w" else c + 1

        def num(n: int) -> str:
            return CN_NUM[n] if side == "w" else str(n)

        same = [r for r in range(H) if pos.board[r * W + fc] == piece]
        # 仕（士）、相（象）同列时靠进退就能区分，按竞赛规则不用前 / 后
        if len(same) > 1 and piece.upper() not in "AB":
            order = sorted(same) if side == "w" else sorted(same, reverse=True)
            idx = order.index(fr)
            tags = {2: "前后", 3: "前中后"}.get(len(order), "一二三四五")
            head = tags[idx] + NAMES[piece]
        else:
            head = NAMES[piece] + num(file_no(fc))
        if fr == tr:
            return head + "平" + num(file_no(tc))
        forward = tr < fr if side == "w" else tr > fr
        step = abs(tr - fr) if piece.upper() in "RCKP" else file_no(tc)
        return head + ("进" if forward else "退") + num(step)


RULES = XiangqiRules()
__all__ = ["RULES", "XiangqiPosition", "XiangqiRules", "PASS"]
