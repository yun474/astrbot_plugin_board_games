"""点击处理的时序测试：用假的 QQ 接口，不碰网络。"""

import asyncio
import logging
import sys
import time
from types import ModuleType, SimpleNamespace

try:
    import astrbot.api  # noqa: F401
except ImportError:  # 单测环境没有装 AstrBot，只用到 logger
    _api = ModuleType("astrbot.api")
    _api.logger = logging.getLogger("board_games_test")
    sys.modules["astrbot"] = ModuleType("astrbot")
    sys.modules["astrbot.api"] = _api

from core import manager as manager_module
from core.actions import Settings
from core.manager import GameManager
from core.protocol import Click
from core.qq import media


class FakeApi:
    _http = SimpleNamespace(_token=1)

    def __init__(self):
        self.gates = {}  # 点击 ID → 放行这次回执的开关
        self.acks = []
        self.count = 0

    async def on_interaction_result(self, iid, code):
        if iid in self.gates:
            await self.gates[iid].wait()
        self.acks.append(code)

    async def post_group_message(self, group_openid, **payload):
        self.count += 1
        return {"id": f"m{self.count}"}


async def _new_game(tmp_path, monkeypatch, game):
    async def upload(http, name, data):
        return {"url": "http://example.invalid/a.png"}

    async def recall(api, group, msg_id):
        return True

    monkeypatch.setattr(media, "upload", upload)
    monkeypatch.setattr(manager_module.sender, "recall", recall)
    monkeypatch.setattr(manager_module, "render_room", lambda room: b"png")
    api = FakeApi()
    context = SimpleNamespace(platform_manager=SimpleNamespace(get_insts=list))
    manager = GameManager(context, tmp_path, Settings(), 300, 30)
    await manager.create(api, "p", "g", "user_a", "msg", game)
    room = manager.room_in_group("g")
    await _tap(manager, api, room, "user_b", "j", n=0)
    return manager, api, room


async def _tap(manager, api, room, user, op, *args, n):
    interaction = SimpleNamespace(
        id=f"i{n}", event_id=f"e{n}", group_member_openid=user, group_openid="g")
    await manager.on_click(api, "p", interaction, Click(room.id, room.ver, op, args))


def test_fast_clicks_run_in_order(tmp_path, monkeypatch):
    """换选后马上落子：前一次点击的回执再慢，也不能被后一次插队。"""
    async def run():
        manager, api, room = await _new_game(tmp_path, monkeypatch, "xiangqi")
        red = room.players["w"]
        api.gates = {"i1": asyncio.Event(), "i2": asyncio.Event()}

        def tap(n, square):
            return asyncio.create_task(_tap(manager, api, room, red, "p", square, n=n))

        first = tap(1, "i10")  # 点车，占着锁等回执
        await asyncio.sleep(0.01)
        second = tap(2, "h8")  # 改点炮，这次回执一直没返回
        await asyncio.sleep(0.01)
        api.gates["i1"].set()
        await first
        await tap(3, "i8")  # 点两者都能到的格子
        api.gates["i2"].set()
        await second
        assert room.moves == ["h8-i8"]
        await manager.shutdown()

    asyncio.run(run())


def test_failed_click_refreshes_reply_context(tmp_path, monkeypatch):
    """离线恢复后只点错一下，也要换成新的回复凭证，否则超时消息发不出去。"""
    async def run():
        manager, api, room = await _new_game(tmp_path, monkeypatch, "chess")
        room.paused = True
        room.reply["at"] = time.time() - 400
        await _tap(manager, api, room, room.mover(), "p", "e5", n=1)
        assert api.acks[-1] == 1 and not room.paused
        assert room.reply["id"] == "e1" and time.time() - room.reply["at"] < 5
        await manager.shutdown()

    asyncio.run(run())
