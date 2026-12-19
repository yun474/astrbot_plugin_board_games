"""接力式绑定 QQ 官方机器人的按钮回调。

做法与 astrbot_plugin_qqofficial_buttons 一致：保存原来的 on_interaction_create，
换成自己的函数；不是本插件的按钮（前缀不是 bg1|）就交还给原处理者，两个插件可以共存。
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from astrbot.api import logger

from ..protocol import Click, decode

SUPPORTED_PLATFORMS = ("qq_official", "qq_official_webhook")

Handler = Callable[[Any, str, Any, Click], Awaitable[None]]


def _client(platform: Any) -> Any:
    return platform.get_client() if hasattr(platform, "get_client") else platform.client


class CallbackBinder:
    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self._bound: dict[int, tuple[Any, Any, Any]] = {}

    def bind(self, platforms: list[Any]) -> None:
        for platform in platforms:
            if platform.meta().name not in SUPPORTED_PLATFORMS:
                continue
            client = _client(platform)
            if id(client) in self._bound:
                continue
            previous = getattr(client, "on_interaction_create", None)
            platform_id = platform.meta().id

            async def receive(interaction, *, _client=client, _prev=previous, _pid=platform_id):
                resolved = getattr(getattr(interaction, "data", None), "resolved", None)
                data = getattr(resolved, "button_data", "")
                click = decode(str(data or ""))
                if click is not None:
                    await self.handler(_client.api, _pid, interaction, click)
                    return
                if _prev is not None:
                    await _prev(interaction)

            client.on_interaction_create = receive
            self._bound[id(client)] = (client, previous, receive)
            if platform.meta().name == "qq_official":
                # WebSocket 需要声明互动事件 intent；已连接时要重载平台才生效
                platform.intents.interaction = True
                client.intents = platform.intents.value
                if getattr(client, "_active_websockets", None):
                    logger.warning("[棋类对战] QQ 平台已连接，请重载一次该平台，按钮才会有反应")
            logger.info(f"[棋类对战] 已绑定 {platform_id} 的按钮回调")

    def unbind(self) -> None:
        for client, previous, receive in self._bound.values():
            if getattr(client, "on_interaction_create", None) is receive:
                if previous is None:
                    del client.on_interaction_create
                else:
                    client.on_interaction_create = previous
        self._bound.clear()
