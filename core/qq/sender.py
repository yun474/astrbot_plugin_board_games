"""组装 markdown + 按钮发到群里，以及撤回。

官方机器人在群里只能被动回复：要带上某条消息的 msg_id 或某次点击的 event_id
（回复凭证）。凭证在房间里随每次点击 / 指令更新，超时换手也借用它。
"""

from __future__ import annotations

import time
from typing import Any

from astrbot.api import logger

from ..games import other
from ..room import Room
from ..views import (
    PERM_ALL,
    PERM_CREATOR,
    PERM_MOVER,
    PERM_OPPONENT,
    Keyboard,
)
from . import media

# 被动回复凭证的有效期按 5 分钟估计，留一点余量
REPLY_TTL = 290


def new_ctx(kind: str, ref: str, now: float | None = None) -> dict[str, Any]:
    """kind 为 "event"（按钮点击）或 "msg"（群消息）。"""
    return {"kind": kind, "id": ref, "at": now or time.time(), "used": 0}


def _users(room: Room, perm: str) -> list[str] | None:
    """按钮权限 → 可点击的用户列表；None 表示所有人。"""
    if perm == PERM_ALL:
        return None
    if perm == PERM_CREATOR or not room.players:
        return [room.creator]
    if perm == PERM_MOVER:
        return [room.mover()]
    if perm == PERM_OPPONENT and room.pending:
        return [room.players[other(room.pending["by"])]]
    return sorted(set(room.players.values()))


def keyboard_json(room: Room, keyboard: Keyboard) -> dict[str, Any]:
    rows = []
    for r, line in enumerate(keyboard):
        buttons = []
        for c, button in enumerate(line):
            users = _users(room, button.perm)
            permission = {"type": 2} if users is None else {"type": 0, "specify_user_ids": users}
            buttons.append({
                "id": f"{r}_{c}",
                "render_data": {
                    "label": button.label,
                    "visited_label": button.label,
                    "style": button.style,
                },
                "action": {
                    "type": 1,
                    "permission": permission,
                    "data": button.data,
                    "unsupport_tips": "请升级 QQ 后再操作",
                },
            })
        rows.append({"buttons": buttons})
    return {"content": {"rows": rows}}


def ctx_alive(ctx: dict[str, Any] | None, now: float | None = None) -> bool:
    return bool(ctx) and (now or time.time()) - ctx["at"] < REPLY_TTL


async def send(
    api: Any,
    group: str,
    ctx: dict[str, Any] | None,
    text: str,
    keyboard: dict[str, Any] | None = None,
    image: bytes | None = None,
    image_size: tuple[int, int] = (300, 300),
    file_name: str = "bg_board.png",
) -> str | None:
    """发一条群消息，返回消息 ID；凭证过期或发送失败返回 None。"""
    if not ctx_alive(ctx):
        logger.info("[棋类对战] 回复凭证已过期，跳过发送")
        return None
    uploaded = None
    try:
        if image is not None:
            media.in_use.add(file_name)
            try:
                uploaded = await media.upload(api._http, file_name, image)
                url = str(uploaded["url"]).replace(")", "%29")
                w, h = image_size
                text = f"![棋盘 #{w}px #{h}px]({url})\n{text}"
            except Exception as exc:
                # 按钮本身就是棋盘，没有图也能下
                logger.warning(f"[棋类对战] 棋盘图上传失败，改发不带图的棋盘：{exc}")
        ctx["used"] += 1
        payload: dict[str, Any] = {
            "msg_type": 2,
            "markdown": {"content": text},
            "msg_seq": ctx["used"],
            ("event_id" if ctx["kind"] == "event" else "msg_id"): ctx["id"],
        }
        if keyboard:
            payload["keyboard"] = keyboard
        result = await api.post_group_message(group_openid=group, **payload)
        return str((result or {}).get("id") or "") or None
    except Exception as exc:
        logger.warning(f"[棋类对战] 群消息发送失败：{exc}")
        return None
    finally:
        # 边传边删：发完（不管成败）立刻删除素材
        if uploaded and uploaded.get("image_id"):
            await media.delete(api._http, uploaded["image_id"])
        media.in_use.discard(file_name)


async def recall(api: Any, group: str, msg_id: str) -> bool:
    from botpy.http import Route

    route = Route(
        "DELETE",
        "/v2/groups/{group_openid}/messages/{message_id}",
        group_openid=group,
        message_id=msg_id,
    )
    try:
        await api._http.request(route)
        return True
    except Exception as exc:
        logger.debug(f"[棋类对战] 撤回 {msg_id} 失败：{exc}")
        return False
