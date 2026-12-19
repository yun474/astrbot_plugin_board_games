"""perft：穷举若干步内的局面数，与公认数值比对，校验走法生成是否正确。"""

import pytest

from core.games import CHESS, XIANGQI

CHESS_CASES = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", [20, 400, 8902, 197281]),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", [48, 2039, 97862]),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", [14, 191, 2812, 43238]),
    ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", [6, 264, 9467]),
    ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", [44, 1486, 62379]),
]


@pytest.mark.parametrize("fen,expected", CHESS_CASES)
def test_chess_perft(fen, expected):
    pos = CHESS.from_fen(fen)
    for depth, count in enumerate(expected, 1):
        assert CHESS.perft(pos, depth) == count, f"深度 {depth}"


def test_xiangqi_perft():
    pos = XIANGQI.initial()
    for depth, count in enumerate([44, 1920, 79666], 1):
        assert XIANGQI.perft(pos, depth) == count, f"深度 {depth}"


@pytest.mark.parametrize("rules", [CHESS, XIANGQI])
def test_fen_roundtrip(rules):
    pos = rules.initial()
    assert rules.to_fen(rules.from_fen(rules.to_fen(pos))) == rules.to_fen(pos)
