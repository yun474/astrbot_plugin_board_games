"""对局流程测试：用假时钟和固定随机数，不碰网络。"""

import random

from core import actions
from core.actions import ACK_DENIED, Settings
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


def deliver(room, plan):
    """模拟消息发送成功：启用新键盘。"""
    for out in plan.sends:
        if out.kb:
            room.activate(out.slot, out.kb)
    return plan


def press(room, user, op, *args, now=1000.0, ver=None, kb=None, sent=True):
    """点一个按钮；默认点在最新一组可用的键盘上。"""
    kb = (room.live or [0])[-1] if kb is None else kb
    click = decode(encode(room.id, room.ver if ver is None else ver, op, *args, kb=kb))
    plan = actions.click(room, user, click, now, S)
    return deliver(room, plan) if sent else plan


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


def test_select_then_move_and_stale_buttons():
    room, _ = new_game()
    red = room.players["w"]
    black = room.players["b"]
    assert press(room, black, "s", "h8", 1).ack == ACK_DENIED  # 不是黑方的回合
    plan = press(room, red, "s", "h8", 1)
    assert plan.sends[0].slot == "op" and "可走" in plan.sends[0].text
    room.msgs["op"] = "op-msg"
    old_ver = room.ver
    plan = press(room, red, "m", "h8-e8")
    assert room.ver == old_ver + 1 and room.notations[-1] == "炮二平五"
    assert set(plan.recall) == {"b-msg", "op-msg"}
    assert plan.sends[0].slot == "board"
    # 旧版本号的按钮作废
    assert press(room, black, "s", "h1", 0, ver=old_ver).sends == []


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
    press(room, red, "d")
    room.msgs["req"] = "req-msg"
    plan = press(room, black, "q", room.pending["id"], "n")
    assert plan.recall == ["req-msg"] and "拒绝" in plan.sends[0].text
    press(room, black, "d")
    assert press(room, C, "q", room.pending["id"], "y").ack == ACK_DENIED  # 观众不能点
    assert press(room, black, "q", room.pending["id"], "y").ack == ACK_DENIED  # 自己不能同意
    plan = press(room, red, "q", room.pending["id"], "y")
    assert plan.outcome.winner is None and plan.outcome.reason == "双方同意"


def test_draw_offer_once_per_turn():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    press(room, red, "d")
    press(room, black, "q", room.pending["id"], "n")
    assert press(room, red, "d").sends == []  # 同一回合被拒后不能再刷
    press(room, red, "m", "h8-e8")
    assert press(room, red, "d").sends == []  # 对方还没走，仍是同一回合
    press(room, black, "m", "h1-g3")
    assert press(room, red, "d").sends[0].slot == "req"  # 双方各走一步后可以再提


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
    room, plan = new_game()
    keyboard = plan.sends[0].keyboard
    assert len(keyboard) == 5 and all(len(line) == 10 for line in keyboard)
    assert [line[-1].label for line in keyboard] == ["·", "和", "·", "·", "⇅"]
    assert all(len(b.label) == 1 for line in keyboard for b in line)


def test_flip_respects_requested_page():
    room, _ = new_game()
    red = room.players["w"]
    plan = press(room, red, "s", "h10", 1)  # 马的目标都在下半盘
    assert "可走 2 处" in plan.sends[0].text
    plan = press(room, red, "f", 0, "h10")  # 主动翻到上半盘，不能被自动翻回来
    first_row = "".join(b.label for b in plan.sends[0].keyboard[0])
    assert first_row.startswith("車馬象士将士象馬車")


def test_resend_keeps_selection_message():
    room, _ = new_game()
    room.msgs["op"] = "op-msg"
    plan = actions.resend(room, 1000.0, S)
    assert plan.recall == ["b-msg"] and room.msgs["op"] == "op-msg"


def test_display_text():
    from core import texts

    assert texts.clock(0) == "08:00:00"  # 固定北京时间
    room, _ = new_game("chess")
    plan = press(room, room.mover(), "s", "e2", 1)
    assert "e2" in plan.sends[0].text  # 国际象棋坐标用小写
    room, _ = new_game()
    plan = press(room, room.mover(), "s", "h8", 1)
    assert "H8" in plan.sends[0].text  # 象棋坐标与棋盘图一致用大写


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
    assert len(commands) == 6
    assert all(f'text="{quote("/" + c, safe="")}' in menu for c in commands)


def test_each_keyboard_works_only_once():
    room, _ = new_game()
    red, board = room.players["w"], room.board_kb
    assert press(room, red, "f", 0, kb=board).sends  # 第一下有效
    assert press(room, red, "f", 0, kb=board).sends == []  # 手抖的第二下作废
    op = room.live[-1]
    assert press(room, red, "s", "h8", 1, kb=op).sends
    assert press(room, red, "x", kb=op).recall == [] and room.live != [board]  # 旧消息的「取」也作废
    room.msgs["op"] = "op-msg"
    selected = room.live[-1]
    assert press(room, red, "x", kb=selected).recall == ["op-msg"]
    assert press(room, red, "m", "h8-e8", kb=selected).sends == []  # 取消后不能再用它走子
    assert press(room, red, "s", "h8", 1, kb=board).sends  # 取消后棋盘可以重新选子
    last = room.live[-1]
    assert press(room, red, "m", "h8-e8", kb=last).sends
    assert press(room, red, "m", "h8-e8", kb=last).sends == [] and len(room.moves) == 1


def test_blank_click_and_failed_send_keep_keyboard():
    room, _ = new_game()
    red, board = room.players["w"], room.board_kb
    press(room, red, "n", kb=board)  # 点空格不消耗
    press(room, red, "s", "h8", 1, kb=board, sent=False)  # 消息没发出去
    assert press(room, red, "s", "h8", 1, kb=board).sends  # 还能再点，不会卡住


def test_resent_board_is_usable_while_selecting():
    room, _ = new_game()
    red = room.players["w"]
    old = room.board_kb
    press(room, red, "s", "h8", 1)
    op = room.live[-1]
    deliver(room, actions.resend(room, 1000.0, S))
    assert old not in room.live and set(room.live) == {op, room.board_kb}
    clone = Room.from_dict(room.to_dict())
    assert clone.live == room.live and clone.board_kb == room.board_kb
    assert press(room, red, "s", "b8", 1, kb=room.board_kb).sends
    assert press(room, red, "m", "h8-e8", kb=op).sends == []  # 换选后旧选子消息作废


def test_both_offering_draw_is_agreement():
    room, _ = new_game()
    press(room, room.players["w"], "d")
    plan = press(room, room.players["b"], "d")
    assert plan.outcome.winner is None and plan.outcome.reason == "双方同意"


def test_new_board_usable_even_without_send_result():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    press(room, red, "m", "h8-e8", sent=False)  # 已送达但没收到回包
    assert press(room, black, "s", "h1", 0, kb=room.board_kb).sends


def test_stale_click_resends_board_only_when_paused():
    room, _ = new_game()
    red, black = room.players["w"], room.players["b"]
    old = room.board_kb
    press(room, red, "m", "h8-e8", sent=False)
    assert press(room, red, "s", "h8", 1, ver=1, kb=old).sends == []
    room.paused = True  # 新棋盘没发出去，群里只有旧棋盘
    assert press(room, C, "n", ver=1, kb=old).ack == ACK_DENIED and room.paused  # 观众不行
    plan = press(room, black, "n", now=5000.0, ver=1, kb=old)
    assert plan.sends[0].slot == "board" and not room.paused and room.deadline == 5100.0
    assert press(room, black, "n", ver=1, kb=old).sends == []  # 连点只重发一次
