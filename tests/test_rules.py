"""特殊规则与记谱的定点测试。"""

from core.games import CHESS, XIANGQI, Move
from core.games.base import PASS


def play(rules, moves, pos=None):
    """按字符串走法依次走子，返回 (局面列表, 走法列表)。"""
    pos = pos or rules.initial()
    positions, objs = [pos], []
    for text in moves:
        m = rules.parse_move(text)
        legal = rules.legal_moves(positions[-1])
        assert m in legal, f"{text} 不合法"
        positions.append(rules.apply(positions[-1], m))
        objs.append(m)
    return positions, objs


# ---------- 中国象棋 ----------
def test_xiangqi_flying_general_is_illegal():
    # 帅将同列，中间只隔一个车：车离开该列会让将帅照面
    pos = XIANGQI.from_fen("4k4/9/9/9/9/9/9/9/4R4/4K4 w - - 0 1")
    assert XIANGQI.moves_from(pos, XIANGQI.parse_square("e9"))
    rook = XIANGQI.parse_square("e9")
    assert all(m.to % 9 == 4 for m in XIANGQI.moves_from(pos, rook))


def test_xiangqi_horse_leg_and_elephant_eye():
    # 马 b9 的竖向马腿 b8 被兵塞住；相 c10 的象眼 b9 被马塞住
    pos = XIANGQI.from_fen("3k5/9/9/9/9/9/9/1P7/1N7/2B1K4 w - - 0 1")
    horse = {XIANGQI.square_name(m.to) for m in XIANGQI.moves_from(pos, XIANGQI.parse_square("b9"))}
    assert horse == {"d8", "d10"}
    elephant = {XIANGQI.square_name(m.to) for m in XIANGQI.moves_from(pos, XIANGQI.parse_square("c10"))}
    assert elephant == {"e8"}


def test_xiangqi_stalemate_loses():
    # 黑将 d1 无路可走但没有被将军：困毙判负
    pos = XIANGQI.from_fen("3k5/4R4/9/9/9/9/9/9/9/5K3 b - - 0 1")
    assert not XIANGQI.in_check(pos)
    result = XIANGQI.outcome([pos], [])
    assert result and result.winner == "w" and result.reason == "困毙"


def test_xiangqi_perpetual_check_loses():
    # 红车来回将军，黑将来回躲；同一局面第三次出现时判红方长将负
    start = XIANGQI.from_fen("4k4/R8/9/9/9/9/9/9/9/3K5 w - - 0 1")
    cycle = ["a2-a1", "e1-e2", "a1-a2", "e2-e1"] * 2
    positions, moves = play(XIANGQI, cycle, start)
    for i in range(1, len(positions) - 1):
        assert XIANGQI.outcome(positions[: i + 1], moves[:i]) is None
    result = XIANGQI.outcome(positions, moves)
    assert result.winner == "b" and result.reason == "长将"


def test_xiangqi_perpetual_check_after_quiet_cycle():
    # 先双方来回走闲着转一圈，再开始红车长将：只看最近一个循环，仍判红方长将负
    start = XIANGQI.from_fen("4k4/R8/9/9/9/9/9/9/9/3K5 w - - 0 1")
    quiet = ["a2-a3", "e1-f1", "a3-a2", "f1-e1"]  # 车在第 2、3 行走动，将不到第 1 行的将
    positions, moves = play(XIANGQI, quiet, start)
    cycle = ["a2-a1", "e1-e2", "a1-a2", "e2-e1"]
    result = None
    for text in cycle * 2:
        move = XIANGQI.parse_move(text)
        positions, moves = positions + [XIANGQI.apply(positions[-1], move)], moves + [move]
        result = XIANGQI.outcome(positions, moves)
        if result:
            break
    assert result is not None and result.winner == "b" and result.reason == "长将"


def test_xiangqi_notation():
    pos = XIANGQI.initial()
    assert XIANGQI.notation(pos, XIANGQI.parse_move("h8-e8")) == "炮二平五"
    after = XIANGQI.apply(pos, XIANGQI.parse_move("h8-e8"))
    assert XIANGQI.notation(after, XIANGQI.parse_move("h1-g3")) == "马8进7"
    assert XIANGQI.notation(pos, XIANGQI.parse_move("a10-a9")) == "车九进一"
    # 同列两相不用前 / 后，同列两炮要用
    pos = XIANGQI.from_fen("3k5/9/9/9/9/2B6/9/7C1/7C1/2B1K4 w - - 0 1")
    assert XIANGQI.notation(pos, XIANGQI.parse_move("c6-e8")) == "相七退五"
    assert XIANGQI.notation(pos, XIANGQI.parse_move("h8-e8")) == "前炮平五"


def test_xiangqi_pass_turn():
    pos = XIANGQI.initial()
    passed = XIANGQI.pass_turn(pos)
    assert passed.side == "b" and passed.board == pos.board
    assert XIANGQI.parse_move("pass") == PASS


# ---------- 国际象棋 ----------
def test_chess_castling_through_check_is_illegal():
    pos = CHESS.from_fen("4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1")
    targets = {CHESS.square_name(m.to) for m in CHESS.moves_from(pos, CHESS.parse_square("e1"))}
    assert "c1" in targets  # 长易位路径安全
    assert "g1" not in targets  # f1 被车攻击，不能短易位


def test_chess_en_passant_and_promotion():
    positions, _ = play(CHESS, ["e2-e4", "a7-a6", "e4-e5", "d7-d5"])
    pos = positions[-1]
    ep = CHESS.parse_move("e5-d6")
    assert ep in CHESS.legal_moves(pos)
    after = CHESS.apply(pos, ep)
    assert after.board[CHESS.parse_square("d5")] == "."
    promo = CHESS.from_fen("8/P7/8/8/8/8/8/k6K w - - 0 1")
    moves = CHESS.moves_from(promo, CHESS.parse_square("a7"))
    assert sorted(m.promo for m in moves) == ["b", "n", "q", "r"]


def test_chess_mate_and_stalemate():
    positions, moves = play(CHESS, ["f2-f3", "e7-e5", "g2-g4", "d8-h4"])
    result = CHESS.outcome(positions, moves)
    assert result.winner == "b" and result.reason == "将死"
    stale = CHESS.from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert CHESS.outcome([stale], []).reason == "逼和"


def test_chess_draw_rules():
    assert CHESS.outcome([CHESS.from_fen("8/8/4k3/8/8/3NK3/8/8 w - - 0 1")], []).reason == "子力不足"
    shuffle = ["g1-f3", "g8-f6", "f3-g1", "f6-g8"] * 2
    positions, moves = play(CHESS, shuffle)
    assert CHESS.outcome(positions, moves).reason == "三次重复"


def test_chess_san():
    pos = CHESS.initial()
    assert CHESS.notation(pos, CHESS.parse_move("g1-f3")) == "Nf3"
    assert CHESS.notation(pos, CHESS.parse_move("e2-e4")) == "e4"
    mate = play(CHESS, ["f2-f3", "e7-e5", "g2-g4"])[0][-1]
    assert CHESS.notation(mate, CHESS.parse_move("d8-h4")) == "Qh4#"
    castle = CHESS.from_fen("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    assert CHESS.notation(castle, Move(60, 62)) == "O-O"
