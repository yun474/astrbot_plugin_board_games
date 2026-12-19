"""棋类对战：QQ 官方机器人按钮下中国象棋、国际象棋。"""

from __future__ import annotations

import time
from pathlib import Path

from astrbot.api import AstrBotConfig
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools

from .core import actions, texts
from .core.actions import Settings
from .core.games import find_game
from .core.manager import GameManager
from .core.qq.callbacks import SUPPORTED_PLATFORMS

PLUGIN_NAME = "astrbot_plugin_board_games"


def _clamp(value: object, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


class BoardGames(Star):
    def __init__(self, context: Context, config: AstrBotConfig | None = None) -> None:
        super().__init__(context)
        config = config or {}
        settings = Settings(
            # 双方都离开时，最多 3 个回合后判负；总时长要小于回复凭证有效期，结算才发得出去
            move_timeout=_clamp(config.get("move_timeout"), 30, 95, 90),
            join_timeout=_clamp(config.get("join_timeout"), 30, 110, 110),
            self_play=bool(config.get("allow_self_play", False)),
        )
        self.manager = GameManager(
            context,
            Path(StarTools.get_data_dir(PLUGIN_NAME)),
            settings,
            image_width=_clamp(config.get("image_width"), 150, 600, 300),
            max_rooms=_clamp(config.get("max_active_rooms"), 1, 200, 30),
        )

    async def initialize(self) -> None:
        self.manager.load()
        self.manager.bind()

    @filter.on_platform_loaded()
    async def on_platform_loaded(self) -> None:
        self.manager.bind()

    async def terminate(self) -> None:
        await self.manager.shutdown()

    # ---------- 工具 ----------
    @staticmethod
    def _group(event: AstrMessageEvent) -> str:
        return str(getattr(event.message_obj.raw_message, "group_openid", "") or "")

    @staticmethod
    def _supported(event: AstrMessageEvent) -> bool:
        return event.get_platform_name() in SUPPORTED_PLATFORMS

    async def _reply(self, event: AstrMessageEvent, text: str) -> None:
        await self.manager.reply(
            event.bot.api, self._group(event), str(event.message_obj.message_id), text
        )

    async def _open(self, event: AstrMessageEvent, kind: str) -> str | None:
        """开局；返回需要用普通方式回复的文字（非官机平台或私聊）。"""
        if not self._supported(event):
            return "棋类对战目前只支持 QQ 官方机器人"
        event.stop_event()
        group = self._group(event)
        if not group:
            return "请在群里开局"
        rules = find_game(kind)
        if rules is None:
            await self._reply(event, texts.choose_game(unknown=bool(kind)))
            return None
        text = await self.manager.create(
            event.bot.api,
            event.get_platform_id(),
            group,
            event.get_sender_id(),
            str(event.message_obj.message_id),
            rules.key,
        )
        if text:
            await self._reply(event, text)
        return None

    # ---------- 指令 ----------
    @filter.command("开始下棋")
    async def start(self, event: AstrMessageEvent, kind: str = ""):
        """开一局棋：/开始下棋 象棋、/开始下棋 国际象棋"""
        text = await self._open(event, kind)
        if text:
            yield event.plain_result(text)

    @filter.command("棋局")
    async def show(self, event: AstrMessageEvent):
        """重新发送本群当前棋盘"""
        if not self._supported(event) or not self._group(event):
            return
        event.stop_event()
        room = self.manager.room_in_group(self._group(event))
        if room is None or room.state != "playing":
            text = "本群没有进行中的对局" if room is None else "对局还在等待对手加入"
            await self._reply(event, text)
            return
        await self.manager.run(
            self._group(event),
            str(event.message_obj.message_id),
            event.bot.api,
            lambda room: actions.resend(room, time.time(), self.manager.settings),
        )

    async def _act(self, event: AstrMessageEvent, make_plan) -> None:
        """对局中的指令。不在对局里的人发送时静默忽略，免得刷屏。"""
        if not self._supported(event) or not self._group(event):
            return
        event.stop_event()
        await self.manager.run(
            self._group(event), str(event.message_obj.message_id), event.bot.api, make_plan
        )

    @filter.command("翻页")
    async def flip(self, event: AstrMessageEvent):
        """把按钮换到另外半个棋盘"""
        user, settings = event.get_sender_id(), self.manager.settings
        await self._act(event, lambda room: actions.flip(room, user, time.time(), settings))

    @filter.command("求和")
    async def draw(self, event: AstrMessageEvent):
        """请求和棋；对方已求和时视为同意"""
        user, settings = event.get_sender_id(), self.manager.settings
        await self._act(event, lambda room: actions.offer_draw(room, user, time.time(), settings))

    @filter.command("认输")
    async def resign(self, event: AstrMessageEvent):
        """认输（等待阶段为取消房间）"""
        user = event.get_sender_id()
        await self._act(event, lambda room: actions.resign(room, user))

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("结束棋局")
    async def end(self, event: AstrMessageEvent):
        """管理员强制结束本群对局，不记战绩"""
        if not self._supported(event) or not self._group(event):
            return
        event.stop_event()
        done = await self.manager.run(
            self._group(event), str(event.message_obj.message_id), event.bot.api, actions.admin_end
        )
        if not done:
            await self._reply(event, "本群没有对局")

    @filter.command("战绩")
    async def stats(self, event: AstrMessageEvent):
        """查看自己在本群的战绩"""
        if not self._supported(event) or not self._group(event):
            return
        event.stop_event()
        await self._reply(event, self.manager.stats_text(self._group(event), event.get_sender_id()))

    @filter.command("下棋帮助")
    async def help(self, event: AstrMessageEvent):
        """棋类对战的玩法说明"""
        if not self._supported(event):
            return
        event.stop_event()
        if self._group(event):
            await self._reply(event, texts.help_text(self.manager.settings.move_timeout))
        else:
            yield event.plain_result("下棋只能在群里玩，在群里发送 /开始下棋 开局")
