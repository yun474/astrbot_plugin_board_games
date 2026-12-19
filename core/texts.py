"""所有对外文案集中在这里，原则：短，别占满一屏。"""

from __future__ import annotations

import time
from urllib.parse import quote

from .games import GAMES, Outcome
from .room import Room
from .views import FLIP_LABEL


def at(user: str) -> str:
    return f'<qqbot-at-user id="{user}" />'


def clock(ts: float) -> str:
    """固定按北京时间显示，不受服务器时区影响。"""
    return time.strftime("%H:%M:%S", time.gmtime(ts + 8 * 3600))


def cmd_input(text: str, show: str) -> str:
    """蓝字指令：点击后把 text 填进输入框，用户自己按发送。"""
    return (
        f'<qqbot-cmd-input text="{quote(text, safe="")}" '
        f'show="{quote(show, safe="")}" reference="false" />'
    )


RESIGN = cmd_input("/认输", "认输")


def waiting(room: Room) -> str:
    return (
        f"🎮 **{room.rules.name}** · 房间 {room.id}\n"
        f"{at(room.creator)} 发起了对局，等待对手加入（{clock(room.deadline)} 前）"
    )


def board(room: Room, start: bool = False, note: str = "") -> str:
    rules, pos = room.rules, room.position
    w, b = room.players["w"], room.players["b"]
    mover = room.players[pos.side]
    if start:
        lines = [
            f"🎮 **{rules.name} #{room.id}** 对局开始",
            f"{rules.side_icons['w']} {at(w)}　{rules.side_icons['b']} {at(b)}",
            f"👉 {at(mover)} 先走 · ⏱ {clock(room.deadline)} 前 · {RESIGN}",
        ]
        return "\n".join(lines)
    lines = [
        f"**{rules.short} #{room.id}** · 第 {len(room.moves) + 1} 步 · "
        f"{rules.side_names['w']} {rules.count(pos, 'w')} 子 / "
        f"{rules.side_names['b']} {rules.count(pos, 'b')} 子"
    ]
    second = note or (f"上步 {room.notations[-1]}" if room.notations else "")
    if rules.in_check(pos):
        second = (second + " ⚠️将军").strip()
    if second:
        lines.append(second)
    lines.append(f"👉 {at(mover)} 走棋 · ⏱ {clock(room.deadline)} 前 · {RESIGN}")
    return "\n".join(lines)


def selected(room: Room, sq: int, here: int, other: int) -> str:
    rules = room.rules
    piece = rules.label(room.position.board[sq])
    text = f"已选 {piece} {rules.display_square(sq)} · 可走 {here + other} 处"
    if other:
        text += f"（另半盘 {other} 处，点 {FLIP_LABEL}）"
    return text


def page(room: Room, page_no: int) -> str:
    return f"查看{room.rules.page_names[page_no]}"


def promotion() -> str:
    return "兵升变为？"


def request(room: Room, by: str) -> str:
    target = room.players["b" if by == "w" else "w"]
    return f"{at(target)} 对方请求和棋，是否同意？（走子后作废）"


def rejected() -> str:
    return "对方拒绝了和棋"


def result(room: Room, outcome: Outcome) -> str:
    rules = room.rules
    head = f"🏁 **{rules.short} #{room.id}** 结束 · 共 {len(room.moves)} 步"
    if outcome.winner is None:
        body = f"🤝 和棋（{outcome.reason}）{at(room.players['w'])} {at(room.players['b'])}"
    else:
        icon = rules.side_icons[outcome.winner]
        body = f"{icon} {at(room.players[outcome.winner])} 胜（{outcome.reason}）"
    return f"{head}\n{body}"


def timeout_note(room: Room, side: str) -> str:
    return f"⏰ {room.rules.side_names[side]}方超时，跳过一步，再超时判负"


def stats(user: str, record: dict[str, list[int]]) -> str:
    parts = []
    for key, rules in GAMES.items():
        win, draw, lose = record.get(key, [0, 0, 0])
        parts.append(f"{rules.short} {win} 胜 {draw} 和 {lose} 负")
    return f"{at(user)} 本群战绩：" + " · ".join(parts)


def _cmd(text: str) -> str:
    """显示文字就是指令本身的蓝字指令。"""
    return cmd_input(text, text)


def _start_commands() -> list[str]:
    return [
        f"- {rules.side_icons['w']} {_cmd(f'/开始下棋 {rules.name}')}" for rules in GAMES.values()
    ]


def choose_game(unknown: bool = False) -> str:
    """没写棋种或棋种不认识时的选择菜单；不复述用户输入，避免被借来发 @ 标签。"""
    head = "暂时没有这种棋，试试这些" if unknown else "想下哪种棋？"
    return "\n".join([f"## ♟️ {head}", *_start_commands(), "", "> 点蓝字后按发送即可开局"])


def help_text(move_timeout: int) -> str:
    return "\n".join([
        "# ♟️ 下棋帮助",
        "",
        "## 🎮 开始下棋",
        *_start_commands(),
        "",
        "> 点蓝字再按发送，等对手点「加入对局」",
        "",
        "## 🕹️ 怎么走棋",
        "1. 点**蓝框**棋子，选中它",
        "2. 点 **◎** 或**蓝框**敌子，走过去",
        "",
        f"**{FLIP_LABEL}** 换到另半盘 · **取** 取消选中 · **和** 求和",
        "",
        "## 📋 更多指令",
        f"- {_cmd('/棋局')} 重发棋盘",
        f"- {_cmd('/认输')} 认输或取消等待",
        f"- {_cmd('/战绩')} 我的本群战绩",
        f"- {_cmd('/下棋帮助')} 打开本菜单",
        f"- {_cmd('/结束棋局')} 强制结束（管理员）",
        "",
        "***",
        f"> ⏱ 每步 {move_timeout} 秒，超时跳过一步",
        "> ⚠️ 被将军时超时，或连续两次超时，判负",
    ])
