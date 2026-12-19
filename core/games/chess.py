"""国际象棋规则。

坐标：列 a–h 从左到右，行 8–1 从上到下（白方在下）。下标 0 = a8，63 = h1。
棋子：K 王、Q 后、R 车、B 象、N 马、P 兵（小写为黑方）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .base import Move, Outcome, Rules, other, side_of

W = H = 8
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

ORTH = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
KNIGHT = ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))
KING = ORTH + DIAG
# 角格 → 失去的易位权
CORNER_RIGHTS = {63: "K", 56: "Q", 7: "k", 0: "q"}


@dataclass(frozen=True)
class ChessPosition:
    board: tuple[str, ...]
    side: str
    castling: str = "KQkq"
    ep: int = -1  # 过路兵目标格
    halfmove: int = 0
    fullmove: int = 1


def _inside(c: int, r: int) -> bool:
    return 0 <= c < W and 0 <= r < H


def _attacked(board: tuple[str, ...] | list[str], sq: int, by: str) -> bool:
    """格子 sq 是否被 by 方攻击。"""
    c, r = sq % W, sq // W
    up = by == "w"
    pawn, knight, king = ("P", "N", "K") if up else ("p", "n", "k")
    rook_like = ("R", "Q") if up else ("r", "q")
    bishop_like = ("B", "Q") if up else ("b", "q")
    # 白兵在下方往上吃，黑兵在上方往下吃
    pr = r + 1 if up else r - 1
    for dc in (1, -1):
        if _inside(c + dc, pr) and board[pr * W + c + dc] == pawn:
            return True
    for dc, dr in KNIGHT:
        if _inside(c + dc, r + dr) and board[(r + dr) * W + c + dc] == knight:
            return True
    for dc, dr in KING:
        if _inside(c + dc, r + dr) and board[(r + dr) * W + c + dc] == king:
            return True
    for dirs, sliders in ((ORTH, rook_like), (DIAG, bishop_like)):
        for dc, dr in dirs:
            nc, nr = c + dc, r + dr
            while _inside(nc, nr):
                p = board[nr * W + nc]
                if p != ".":
                    if p in sliders:
                        return True
                    break
                nc, nr = nc + dc, nr + dr
    return False


class ChessRules(Rules):
    key = "chess"
    name = "国际象棋"
    short = "国象"
    aliases = ("西洋棋",)
    width = W
    height = H
    side_names = {"w": "白", "b": "黑"}
    side_icons = {"w": "⚪", "b": "⚫"}
    labels = {
        "K": "王", "Q": "后", "R": "车", "B": "象", "N": "马", "P": "兵",
        "k": "王", "q": "后", "r": "车", "b": "象", "n": "马", "p": "兵",
    }
    # 两页重叠第 5、4 行（下标 3、4），中局多数走法一页就能完成
    pages = ((0, 1, 2, 3, 4), (3, 4, 5, 6, 7))
    page_names = ("上页（8–4 行）", "下页（5–1 行）")
    default_page = {"w": 1, "b": 0}

    # ---------- 坐标与 FEN ----------
    def square_name(self, sq: int) -> str:
        return "abcdefgh"[sq % W] + str(8 - sq // W)

    def parse_square(self, name: str) -> int:
        col = "abcdefgh".index(name[0].lower())
        row = 8 - int(name[1:])
        if not _inside(col, row):
            raise ValueError(name)
        return row * W + col

    def initial(self) -> ChessPosition:
        return self.from_fen(START_FEN)

    def from_fen(self, fen: str) -> ChessPosition:
        parts = fen.split()
        board: list[str] = []
        for line in parts[0].split("/"):
            for ch in line:
                board.extend("." * int(ch) if ch.isdigit() else ch)
        if len(board) != W * H:
            raise ValueError("FEN 棋盘大小不对")
        castling = parts[2] if len(parts) > 2 and parts[2] != "-" else ""
        ep = self.parse_square(parts[3]) if len(parts) > 3 and parts[3] != "-" else -1
        halfmove = int(parts[4]) if len(parts) > 4 else 0
        fullmove = int(parts[5]) if len(parts) > 5 else 1
        return ChessPosition(tuple(board), parts[1], castling, ep, halfmove, fullmove)

    def to_fen(self, pos: ChessPosition) -> str:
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
        ep = self.square_name(pos.ep) if pos.ep >= 0 else "-"
        return (
            f"{'/'.join(rows)} {pos.side} {pos.castling or '-'} {ep} "
            f"{pos.halfmove} {pos.fullmove}"
        )

    # ---------- 走法生成 ----------
    def _pseudo(self, pos: ChessPosition) -> list[Move]:
        board, side = pos.board, pos.side
        out: list[Move] = []
        for sq, piece in enumerate(board):
            if piece == "." or side_of(piece) != side:
                continue
            c, r = sq % W, sq // W
            kind = piece.upper()
            if kind == "P":
                self._pawn_moves(pos, sq, out)
            elif kind in "NK":
                for dc, dr in KNIGHT if kind == "N" else KING:
                    nc, nr = c + dc, r + dr
                    if _inside(nc, nr):
                        target = board[nr * W + nc]
                        if target == "." or side_of(target) != side:
                            out.append(Move(sq, nr * W + nc))
            else:
                dirs = {"R": ORTH, "B": DIAG, "Q": KING}[kind]
                for dc, dr in dirs:
                    nc, nr = c + dc, r + dr
                    while _inside(nc, nr):
                        target = board[nr * W + nc]
                        if target != "." and side_of(target) == side:
                            break
                        out.append(Move(sq, nr * W + nc))
                        if target != ".":
                            break
                        nc, nr = nc + dc, nr + dr
        return out

    def _pawn_moves(self, pos: ChessPosition, sq: int, out: list[Move]) -> None:
        board, side = pos.board, pos.side
        c, r = sq % W, sq // W
        fwd, start, last = (-1, 6, 0) if side == "w" else (1, 1, 7)

        def push(to: int) -> None:
            if to // W == last:
                out.extend(Move(sq, to, p) for p in "qrbn")
            else:
                out.append(Move(sq, to))

        one = (r + fwd) * W + c
        if board[one] == ".":
            push(one)
            two = (r + 2 * fwd) * W + c
            if r == start and board[two] == ".":
                out.append(Move(sq, two))
        for dc in (1, -1):
            if not _inside(c + dc, r + fwd):
                continue
            to = (r + fwd) * W + c + dc
            target = board[to]
            if (target != "." and side_of(target) != side) or to == pos.ep:
                push(to)

    def _castles(self, pos: ChessPosition) -> list[Move]:
        board, side = pos.board, pos.side
        enemy = other(side)
        home = 60 if side == "w" else 4  # e1 / e8
        rights = pos.castling
        out = []
        if board[home] != ("K" if side == "w" else "k") or _attacked(board, home, enemy):
            return out
        rook = "R" if side == "w" else "r"
        short, long_ = ("K", "Q") if side == "w" else ("k", "q")
        if (
            short in rights
            and board[home + 3] == rook
            and board[home + 1] == board[home + 2] == "."
            and not _attacked(board, home + 1, enemy)
            and not _attacked(board, home + 2, enemy)
        ):
            out.append(Move(home, home + 2))
        if (
            long_ in rights
            and board[home - 4] == rook
            and board[home - 1] == board[home - 2] == board[home - 3] == "."
            and not _attacked(board, home - 1, enemy)
            and not _attacked(board, home - 2, enemy)
        ):
            out.append(Move(home, home - 2))
        return out

    def _board_after(self, pos: ChessPosition, move: Move) -> list[str]:
        board = list(pos.board)
        piece = board[move.frm]
        kind = piece.upper()
        if kind == "P" and move.to == pos.ep and move.frm % W != move.to % W:
            # 吃过路兵：被吃的兵在起点同一行
            board[(move.frm // W) * W + move.to % W] = "."
        if kind == "K" and abs(move.to - move.frm) == 2:
            # 王车易位：车跳到王的另一侧
            if move.to > move.frm:
                board[move.frm + 1], board[move.frm + 3] = board[move.frm + 3], "."
            else:
                board[move.frm - 1], board[move.frm - 4] = board[move.frm - 4], "."
        board[move.to], board[move.frm] = piece, "."
        if move.promo:
            board[move.to] = move.promo.upper() if pos.side == "w" else move.promo
        return board

    def legal_moves(self, pos: ChessPosition) -> list[Move]:
        side, enemy = pos.side, other(pos.side)
        king = "K" if side == "w" else "k"
        legal = []
        for move in self._pseudo(pos):
            board = self._board_after(pos, move)
            k = move.to if board[move.to] == king else board.index(king)
            if not _attacked(board, k, enemy):
                legal.append(move)
        return legal + self._castles(pos)

    def apply(self, pos: ChessPosition, move: Move) -> ChessPosition:
        board = self._board_after(pos, move)
        piece = pos.board[move.frm]
        kind = piece.upper()
        capture = pos.board[move.to] != "." or (kind == "P" and move.to == pos.ep)
        rights = pos.castling
        if kind == "K":
            rights = rights.replace(*(("K", "") if pos.side == "w" else ("k", "")))
            rights = rights.replace(*(("Q", "") if pos.side == "w" else ("q", "")))
        for sq in (move.frm, move.to):
            if sq in CORNER_RIGHTS:
                rights = rights.replace(CORNER_RIGHTS[sq], "")
        ep = -1
        if kind == "P" and abs(move.to - move.frm) == 2 * W:
            ep = (move.frm + move.to) // 2
        return ChessPosition(
            tuple(board),
            other(pos.side),
            rights,
            ep,
            0 if capture or kind == "P" else pos.halfmove + 1,
            pos.fullmove + (1 if pos.side == "b" else 0),
        )

    def pass_turn(self, pos: ChessPosition) -> ChessPosition:
        return ChessPosition(
            pos.board,
            other(pos.side),
            pos.castling,
            -1,
            pos.halfmove + 1,
            pos.fullmove + (1 if pos.side == "b" else 0),
        )

    def in_check(self, pos: ChessPosition) -> bool:
        return _attacked(pos.board, self.king_square(pos, pos.side), other(pos.side))

    # ---------- 终局判定 ----------
    def _key(self, pos: ChessPosition) -> str:
        # 过路兵格只在真的能吃时才计入重复局面
        ep = ""
        if pos.ep >= 0:
            pawn = "P" if pos.side == "w" else "p"
            row = pos.ep // W + (1 if pos.side == "w" else -1)
            for dc in (1, -1):
                c = pos.ep % W + dc
                if _inside(c, row) and pos.board[row * W + c] == pawn:
                    ep = str(pos.ep)
        return "".join(pos.board) + pos.side + pos.castling + ep

    def _insufficient(self, pos: ChessPosition) -> bool:
        rest = [(sq, p) for sq, p in enumerate(pos.board) if p not in ".Kk"]
        if not rest:
            return True
        if len(rest) == 1 and rest[0][1] in "BbNn":
            return True
        if all(p in "Bb" for _, p in rest):
            colors = {(sq % W + sq // W) % 2 for sq, _ in rest}
            return len(colors) == 1
        return False

    def outcome(self, positions: list, moves: list[Move]) -> Outcome | None:
        pos = positions[-1]
        if not self.legal_moves(pos):
            if self.in_check(pos):
                return Outcome(other(pos.side), "将死")
            return Outcome(None, "逼和")
        if self._insufficient(pos):
            return Outcome(None, "子力不足")
        if pos.halfmove >= 100:
            return Outcome(None, "五十步规则")
        key = self._key(pos)
        if sum(1 for p in positions if self._key(p) == key) >= 3:
            return Outcome(None, "三次重复")
        return None

    # ---------- SAN 记谱 ----------
    def notation(self, pos: ChessPosition, move: Move) -> str:
        if move.is_pass:
            return "超时跳过"
        piece = pos.board[move.frm]
        kind = piece.upper()
        files = "abcdefgh"
        if kind == "K" and abs(move.to - move.frm) == 2:
            san = "O-O" if move.to > move.frm else "O-O-O"
        elif kind == "P":
            capture = move.frm % W != move.to % W
            san = (files[move.frm % W] + "x" if capture else "") + self.square_name(move.to)
            if move.promo:
                san += "=" + move.promo.upper()
        else:
            capture = pos.board[move.to] != "."
            rivals = [
                m for m in self.legal_moves(pos)
                if m.to == move.to and m.frm != move.frm and pos.board[m.frm] == piece
            ]
            hint = ""
            if rivals:
                if all(m.frm % W != move.frm % W for m in rivals):
                    hint = files[move.frm % W]
                elif all(m.frm // W != move.frm // W for m in rivals):
                    hint = str(8 - move.frm // W)
                else:
                    hint = self.square_name(move.frm)
            san = kind + hint + ("x" if capture else "") + self.square_name(move.to)
        after = self.apply(pos, move)
        if self.in_check(after):
            san += "#" if not self.legal_moves(after) else "+"
        return san


RULES = ChessRules()
__all__ = ["RULES", "ChessPosition", "ChessRules"]
