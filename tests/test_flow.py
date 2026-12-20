"""对局流程测试：用假时钟和固定随机数，不碰网络。"""

import random

from core import actions
from core.actions import ACK_DENIED, ACK_FAILED, ACK_OK, ACK_REPEATED, Settings
from core.protocol import decode, encode
from core.room import Room

S = Settings(move_timeout=100, join_timeout=110)
A, B, C = "user_a", "user_b", "user_c"


def new_game(game="xiangqi", now=1000.0):
    room = Room(id="123456", game=game, group="g", platform="p", creator=A)
    actions.create(room, now, S)
    room.msgs["waiting"] = "w-msg"
    plan = actions.join(room, B, now, S, random.Random(1))
    room.msgs["board"] = "b-msg"
    return room, deliver(room, plan)


def deliver(room, plan, log=[0]):  # noqa: B006
    """模拟消息发送成功：记下消息 ID。"""
    for out in plan.sends:
        log[0] += 1
        room.store(out.slot, f"{out.slot}-{log[0]}")
    return plan


def press(room, user, op, *args, now=1000.0, ver=None, sent=True):
    """点一个按钮。"""
    click = decode(encode(room.id, room.ver if ver is None else ver, op, *args))
    plan = actions.click(room, user, click, now, S)
    return deliver(room, plan) if sent else plan


def labels(out):
    return ["".join(b.label for b in line) for line in out.keyboard]


def slots(plan):
    return [o.slot for o in plan.sends]


def draw(room, user):
    return deliver(room, actions.offer_draw(room, user, 1000.0, S))


def test_protocol_roundtrip():
    c = decode(encode("123456", 3, "m", "h8-e8"))
    assert (c.room, c.ver, c.op, c.args) == ("123456", 3, "m", ("h8-e8",))
    assert decode("qqbtn:abc") is None


def test_join_starts_game_and_recalls_waiting_card():
    room, plan = new_game()
    assert room.state == "playing" and set(room.players.values()) == {A, B}
    assert plan.recall == ["w-msg"]
    assert plan.sends[0].slot == "board" and plan.sends[0].image
    assert room.deadline == 1100.0


def test_creator_cannot_join_own_room():
    room = Room(id="1", game="xiangqi", group="g", platform="p", creator=A)
    actions.create(room, 0, S)
    assert actions.join(room, A, 0, S).sends == []
    assert room.state == "waiting"


def test_select_and_move_on_same_board():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    assert press(room, black, "p", "h10").ack == ACK_DENIED  # 不是黑方的回合
    assert press(room, red, "p", "e6").ack == ACK_FAILED  # 没选子时点空格
    plan = press(room, red, "p", "h10")  # 马只能在自己半边走
    assert plan.sends == [] and room.selected == "h10"  # 选子不发新消息
    old_ver, boards = room.ver, [room.msgs["board"], *room.msgs["halves"]]
    plan = press(room, red, "p", "g8")
    assert room.ver == old_ver + 1 and room.notations[-1] == "马二进三"
    assert plan.recall == boards and slots(plan) == ["board", "halves"] and room.selected == ""
    assert press(room, red, "p", "g8", ver=old_ver).sends == []  # 落点连点两下只走一步
    assert press(room, black, "p", "h1", ver=old_ver).sends == [] and room.selected == ""


def test_timeout_passes_turn_then_second_timeout_loses():
    room, _ = new_game()
    red = room.players["w"]
    plan = actions.timeout(room, 1100.0, S)
    assert room.position.side == "b" and room.moves[-1] == "pass"
    assert "超时" in plan.sends[0].text
    actions.timeout(room, 1200.0, S)  # 黑方也超时一次
    plan = actions.timeout(room, 1300.0, S)  # 红方连续第二次超时
    assert plan.outcome.winner == "b" and plan.outcome.reason == "超时"
    assert plan.remove and red  # 对局结束


def test_check_and_checkmate_effects():
    from core import texts

    room, _ = new_game("chess")
    for move in ["f2-f3", "e7-e5", "g2-g4"]:
        plan = press(room, room.mover(), "m", move)
        assert texts.CHECK not in plan.sends[0].text
    plan = press(room, room.mover(), "m", "d8-h4")  # 最快的将死
    assert slots(plan) == ["checkmate", "result"] and plan.outcome.reason == "将死"
    assert not plan.sends[0].image and plan.sends[0].keyboard is None
    # 将军写在下一手的棋盘消息里，不多发消息
    room, _ = new_game("chess")
    for move in ["e2-e4", "e7-e5", "d1-h5", "b8-c6", "h5-f7"]:
        plan = press(room, room.mover(), "m", move)
    assert slots(plan) == ["board"] and texts.CHECK in plan.sends[0].text.split("\n")
    assert slots(actions.resign(room, A)) == ["result"]  # 认输不触发


def test_timeout_while_in_check_loses():
    room, _ = new_game("chess")
    for move in ["e2-e4", "e7-e5", "d1-h5", "b8-c6", "h5-f7"]:  # Qxf7+，黑王还能吃后
        press(room, room.mover(), "m", move)
    assert room.state == "playing" and room.rules.in_check(room.position)
    plan = actions.timeout(room, 2000.0, S)
    assert plan.outcome.winner == "w" and plan.outcome.reason == "超时"


def test_promotion_asks_for_piece():
    room, _ = new_game("chess")
    room.fens = ["8/P7/8/8/8/8/8/k6K w - - 0 1"]
    room._positions = []
    mover = room.mover()
    plan = press(room, mover, "m", "a7-a8")
    assert plan.sends[0].text == "兵升变为？"
    press(room, mover, "m", "a7-a8n")
    assert room.position.board[0] == "N"


def test_reject_and_draw():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    draw(room, red)
    room.msgs["req"] = "req-msg"
    plan = press(room, black, "q", room.pending["id"], "n")
    assert plan.recall == ["req-msg"] and "拒绝" in plan.sends[0].text
    draw(room, black)
    assert press(room, C, "q", room.pending["id"], "y").ack == ACK_DENIED  # 观众不能点
    assert press(room, black, "q", room.pending["id"], "y").ack == ACK_DENIED  # 自己不能同意
    plan = press(room, red, "q", room.pending["id"], "y")
    assert plan.outcome.winner is None and plan.outcome.reason == "双方同意"


def test_draw_offer_once_per_turn():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    draw(room, red)
    press(room, black, "q", room.pending["id"], "n")
    assert "已经求过" in draw(room, red).sends[0].text  # 同一回合被拒后不能再刷
    press(room, red, "m", "h8-e8")
    assert "已经求过" in draw(room, red).sends[0].text  # 对方还没走，仍是同一回合
    press(room, black, "m", "h1-g3")
    assert draw(room, red).sends[0].slot == "req"  # 双方各走一步后可以再提


def test_resign_and_cancel():
    room, _ = new_game()
    plan = actions.resign(room, room.players["b"])
    assert plan.outcome.winner == "w" and plan.outcome.reason == "认输"
    assert actions.resign(room, C).ack == ACK_DENIED
    waiting = Room(id="2", game="chess", group="g", platform="p", creator=A)
    actions.create(waiting, 0, S)
    assert actions.cancel(waiting, B).ack == ACK_DENIED
    assert actions.cancel(waiting, A).remove


def test_room_persistence_roundtrip():
    room, _ = new_game()
    press(room, room.mover(), "m", "h8-e8")
    clone = Room.from_dict(room.to_dict())
    assert clone.position == room.position and clone.notations == room.notations
    # 旧存档里多出来的字段（如已移除的悔棋次数）不影响读取
    assert Room.from_dict({**room.to_dict(), "undo_used": {"w": 1}}).ver == room.ver


def test_board_keyboard_layout():
    room, plan = new_game()  # 象棋的炮第一步就能过河，开局即整盘
    assert slots(plan) == ["board", "halves"] and [o.image for o in plan.sends] == [True, False]
    top, bottom = map(labels, plan.sends)
    assert len(top) == len(bottom) == 5 and all(len(line) == 9 for line in top + bottom)
    assert top[0] == "車馬象士将士象馬車" and bottom[-1] == "车马相仕帅仕相马车"
    assert all(b.perm == "mover" for o in plan.sends for line in o.keyboard for b in line)
    _, plan = new_game("chess")  # 国际象棋第一步用不到对面，只发自己这几行
    assert slots(plan) == ["board"] and [len(line) for line in labels(plan.sends[0])] == [8] * 5


def test_display_text():
    from core import texts

    assert texts.clock(0) == "08:00:00"  # 固定北京时间


def test_paused_game_resumes_with_fresh_clock():
    for act in ("click", "resend"):
        room, _ = new_game()
        room.paused = True
        if act == "click":
            plan = press(room, room.mover(), "n", now=9000.0)
        else:
            plan = actions.resend(room, 9000.0, S)
        assert not room.paused and room.deadline == 9100.0 and plan.changed
    assert actions.IDLE.changed is False  # 共享的空计划不能被改动


def test_find_game_and_menus():
    import re
    from pathlib import Path
    from urllib.parse import quote

    from core import texts
    from core.games import find_game

    names = {"象棋": "xiangqi", "中国象棋": "xiangqi", "国际象棋": "chess", "国象": "chess", "Chess": "chess"}
    assert {k: find_game(k).key for k in names} == names
    assert find_game("") is None and find_game("围棋") is None
    assert "暂时没有" in texts.choose_game(unknown=True)
    # 帮助菜单要覆盖所有已注册的指令，且都是蓝字
    main = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    commands = re.findall(r'@filter\.command\("(.+?)"', main)
    menu = texts.help_text(100)
    assert len(commands) == 7
    assert all(f'text="{quote("/" + c, safe="")}' in menu for c in commands)


def test_both_offering_draw_is_agreement():
    room, _ = new_game()
    draw(room, room.players["w"])
    plan = draw(room, room.players["b"])
    assert plan.outcome.winner is None and plan.outcome.reason == "双方同意"


def test_stale_click_resends_board_only_when_paused():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    press(room, red, "m", "h8-e8", sent=False)
    assert press(room, red, "p", "h8", ver=1).sends == []
    room.paused = True  # 新棋盘没发出去，群里只有旧棋盘
    assert press(room, C, "p", "h8", ver=1).ack == ACK_DENIED and room.paused  # 观众不行
    plan = press(room, black, "p", "h1", now=5000.0, ver=1)
    assert plan.sends[0].slot == "board" and not room.paused and room.deadline == 5100.0
    assert press(room, black, "p", "h1", ver=1).sends == []  # 连点只重发一次


def test_select_and_land_across_messages():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    for sq in ("h8", "b10", "h8"):  # 选子、换选都不发消息，能不能过河都一样
        plan = press(room, red, "p", sq)
        assert plan.ack == ACK_OK and plan.sends == plan.recall == [] and room.selected == sq
    plan = press(room, red, "p", "h4")  # 下半盘选子，上半盘落子
    assert room.notations[-1] == "炮二进四" and slots(plan) == ["board", "halves"]
    assert labels(plan.sends[0])[0] == "車馬象士将士象馬車"  # 后手方也是先上后下
    press(room, black, "p", "b3")
    press(room, black, "p", "b7")
    assert len(room.moves) == 2


def test_chess_full_board_splits_evenly():
    room, _ = new_game("chess")
    assert slots(press(room, room.mover(), "m", "e2-e4")) == ["board"]
    plan = press(room, room.mover(), "m", "e7-e5")  # 白象能到 a6 了
    assert slots(plan) == ["board", "halves"]
    assert [len(o.keyboard) for o in plan.sends] == [4, 4] and plan.sends[1].text == "第 4–1 行"


def test_click_result_follows_current_selection():
    """同一个按钮的结果由点击时选中的棋子决定，全程不发文字。"""
    room, _ = new_game()
    red = room.players["w"]

    def tap(sq):
        plan = press(room, red, "p", sq)
        assert plan.sends == []
        return plan.ack, room.selected

    assert tap("g8") == (ACK_FAILED, "")  # 还没选子
    assert tap("i10") == (ACK_OK, "i10")
    assert tap("i10") == (ACK_REPEATED, "i10")  # 重复点不会取消
    assert tap("g8") == (ACK_FAILED, "i10")  # 车走不到，选中不变
    assert tap("h10") == (ACK_OK, "h10")  # 换成马
    assert press(room, red, "p", "g8").ack == ACK_OK and len(room.moves) == 1  # 同一格变成能走
    room, _ = new_game()
    red = room.players["w"]
    room.fens[-1] = "4k4/9/9/9/9/9/9/4r4/4N4/R3K4 w - - 0 1"  # 马被牵制，一步都走不了
    room._positions = []
    assert tap("a10") == (ACK_OK, "a10")
    assert tap("e9") == (ACK_FAILED, "")  # 不会留着之前选的车
    assert tap("a9") == (ACK_FAILED, "") and len(room.moves) == 0


def test_timeout_sends_one_message_then_completes_on_click():
    """双方都挂机时，同一次点击最多回复 5 条。"""
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    total = len(press(room, red, "m", "h8-e8").sends)
    for now in (1100.0, 1200.0, 1300.0):
        plan = deliver(room, actions.timeout(room, now, S))
        total += len(plan.sends)
    assert plan.outcome and total == 5
    # 人回来了：点一下就补齐整盘，选中的棋子保留
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    plan = deliver(room, actions.timeout(room, 1100.0, S))
    assert slots(plan) == ["board"]
    old = room.msgs["board"]
    assert press(room, red, "p", "b3").sends == []  # 没轮到的人点了不算
    plan = press(room, black, "p", "b3")
    assert plan.recall == [old] and slots(plan) == ["board", "halves"] and room.selected == "b3"
    press(room, black, "p", "b7")
    assert room.moves[-1] == "b3-b7"


def test_resend_keeps_selection():
    room, _ = new_game()
    red = room.players["w"]
    press(room, red, "p", "h8")
    old = [room.msgs["board"], *room.msgs["halves"]]
    plan = deliver(room, actions.resend(room, 1000.0, S))
    assert plan.recall == old and slots(plan) == ["board", "halves"]
    clone = Room.from_dict(room.to_dict())
    assert clone.selected == "h8" and clone.msgs == room.msgs
    press(clone, red, "p", "e8")
    assert clone.notations == ["炮二平五"]
