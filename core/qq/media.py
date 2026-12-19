"""QQ 官方素材库：棋盘图边传边删。

流程参考 astrbot_plugin_qqofficial_buttons/core/media.py：
prepare → PUT 预签名地址 → complete，域名 api.bot.qq.com。
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

import aiohttp
from astrbot.api import logger

FILE_PREFIX = "bg_"
# 本插件棋盘图的完整文件名：bg_<6 位房间号>_<局面版本>.png；不能只看前缀，会误删用户的背景图
LEFTOVER = re.compile(r"bg_\d{6}_\d+\.png")
# 正在发送的图片文件名，清理残留时要跳过
in_use: set[str] = set()


def _route(method: str, path: str, **params: Any) -> Any:
    from botpy.http import Route

    class MediaRoute(Route):
        DOMAIN = "api.bot.qq.com"

    return MediaRoute(method, path, **params)


async def upload(http: Any, file_name: str, data: bytes) -> dict[str, Any]:
    md5 = hashlib.md5(data).hexdigest()
    prepare = await http.request(
        _route("POST", "/v2/media-images/prepare"),
        json={
            "file_name": file_name,
            "file_size": len(data),
            "content_type": "image/png",
            "md5": md5,
            "sha1": hashlib.sha1(data).hexdigest(),
        },
    )
    if not prepare:
        raise RuntimeError("素材上传准备失败：接口没有返回结果")
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.put(
            prepare["presigned_url"], data=data, headers={"Content-Type": "image/png"}
        ) as resp:
            if resp.status >= 300:
                raise RuntimeError(f"素材上传失败：HTTP {resp.status}")
            etag = str(resp.headers.get("ETag") or "").strip('"') or md5
    result = await http.request(
        _route("POST", "/v2/media-images/complete"),
        json={"upload_id": prepare["upload_id"], "md5": etag},
    )
    if not result or not result.get("url"):
        raise RuntimeError("素材上传完成接口没有返回图片地址")
    return result


async def delete(http: Any, image_id: str) -> None:
    try:
        await http.request(
            _route("DELETE", "/v2/media-images/{image_id}/delete", image_id=image_id)
        )
    except Exception as exc:
        logger.warning(f"[棋类对战] 素材 {image_id} 删除失败：{exc}")


async def cleanup_leftovers(http: Any) -> int:
    """删掉上次异常退出残留的棋盘图，只认本插件自己的文件名。"""
    removed, cursor = 0, ""
    for _ in range(10):  # 素材库最多 100 张，翻几页足够
        params = {"cursor": cursor} if cursor else None
        result = await http.request(_route("GET", "/v2/media-images"), params=params)
        for item in (result or {}).get("images") or []:
            name = str(item.get("file_name", ""))
            if LEFTOVER.fullmatch(name) and name not in in_use:
                await delete(http, item["image_id"])
                removed += 1
        cursor = (result or {}).get("next_cursor") or ""
        if not cursor:
            break
    return removed
