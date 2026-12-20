"""房间管理：房间表、每局一把锁、每局一个定时任务、持久化，以及执行动作计划。"""

from __future__ import annotations

import asyncio
import json
import random
import time
from pathlib import Path
from typing import Any

from astrbot.api import logger

from . import actions, texts
from .actions import DENIED, Plan, Settings
from .protocol import Click
from .qq import media, sender
from .qq.callbacks import SUPPORTED_PLATFORMS, CallbackBinder
from .render import SIZES, render_room
from .room import WAITING, Room
from .stats import Stats, write_json

DEDUP_SECONDS = 300
# 超时处理比截止时刻晚这么多秒，说明机器人中途离线过
OFFLINE_SECONDS = 10


class GameManager:
    def __init__(self, context: Any, data_dir: Path, settings: Settings, image_width: int, max_rooms: int):
        self.context = context
        self.settings = settings
        self.image_width = image_width
        self.max_rooms = max_rooms
        self.path = data_dir / "rooms.json"
        self.stats = Stats(data_dir / "stats.json")
        self.rooms: dict[str, Room] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.timers: dict[str, asyncio.Task] = {}
        self.images: dict[str, tuple[int, bytes]] = {}
        self.seen: dict[str, float] = {}
        self.cleaned: set[str] = set()  # 已清理过残留素材的平台
        self.background: set[asyncio.Task] = set()
        self.binder = CallbackBinder(self.on_click)

    # ---------- 生命周期 ----------
    def load(self) -> None:
        if not self.path.exists():
            return
        for rid, data in json.loads(self.path.read_text(encoding="utf-8")).items():
            try:
                self.rooms[rid] = Room.from_dict(data)
            except Exception as exc:  # 存档格式变化时跳过坏数据，不影响其他房间
                logger.warning(f"[棋类对战] 房间 {rid} 读取失败，已丢弃：{exc}")
        for room in self.rooms.values():
            self.schedule(room)
        logger.info(f"[棋类对战] 已恢复 {len(self.rooms)} 个房间")

    def save(self) -> None:
        write_json(self.path, {rid: room.to_dict() for rid, room in self.rooms.items()})

    def bind(self) -> None:
        platforms = [
            p for p in self.context.platform_manager.get_insts()
            if p.meta().name in SUPPORTED_PLATFORMS
        ]
        self.binder.bind(platforms)
        for platform_id in {p.meta().id for p in platforms} - self.cleaned:
            self.cleaned.add(platform_id)
            self._spawn(self._cleanup_media(platform_id))

    async def _cleanup_media(self, platform_id: str) -> None:
        api = await self._wait_api(platform_id)  # 平台刚加载时还没登录
        try:
            removed = await media.cleanup_leftovers(api._http)
            if removed:
                logger.info(f"[棋类对战] 清理了 {removed} 张残留棋盘图")
        except Exception as exc:
            logger.debug(f"[棋类对战] 残留素材清理失败：{exc}")

    async def shutdown(self) -> None:
        self.binder.unbind()
        # 等正在发送的那一步做完再停，否则它会在停用后又启动定时器、覆盖存档
        for rid in list(self.rooms):
            async with self.lock(rid):
                pass
        for task in list(self.timers.values()) + list(self.background):
            task.cancel()
        self.timers.clear()
        self.save()

    # ---------- 查询 ----------
    def lock(self, rid: str) -> asyncio.Lock:
        return self.locks.setdefault(rid, asyncio.Lock())

    def room_in_group(self, group: str) -> Room | None:
        return next((r for r in self.rooms.values() if r.group == group), None)

    def room_of_user(self, user: str) -> Room | None:
        return next((r for r in self.rooms.values() if user in r.users()), None)

    def api_for(self, platform_id: str) -> Any:
        """平台已加载且已登录才返回接口；AstrBot 启动时插件先于平台初始化。"""
        for p in self.context.platform_manager.get_insts():
            if p.meta().id == platform_id:
                client = p.get_client() if hasattr(p, "get_client") else p.client
                if getattr(client.api._http, "_token", None) is not None:
                    return client.api
        return None

    async def _wait_api(self, platform_id: str) -> Any:
        """一直等到平台登录；房间移除或插件停用时任务会被取消。"""
        while (api := self.api_for(platform_id)) is None:
            await asyncio.sleep(1)
        return api

    def _new_id(self) -> str:
        while True:
            rid = f"{random.randint(100000, 999999)}"
            if rid not in self.rooms:
                return rid

    # ---------- 按钮点击 ----------
    async def on_click(self, api: Any, platform_id: str, interaction: Any, click: Click) -> None:
        iid = str(getattr(interaction, "id", "") or "")
        now = time.time()
        self.seen = {k: t for k, t in self.seen.items() if now - t < DEDUP_SECONDS}
        if iid in self.seen:
            await self._ack(api, iid, 0)
            return
        self.seen[iid] = now
        user = str(getattr(interaction, "group_member_openid", "") or "")
        group = str(getattr(interaction, "group_openid", "") or "")
        room = self.rooms.get(click.room)
        if room is None or room.group != group or not user:
            await self._ack(api, iid, 0)  # 房间已结束：只回执
            return
        if not self._may_click(room, user, click):
            await self._ack(api, iid, DENIED.ack)
            return
        # 前一个操作正在传图发消息时先回执，不让这次点击一直转圈；
        # 平时先判断再回执，走不到、重复选子等结果由 QQ 直接提示
        lock = self.lock(room.id)
        acked = lock.locked()
        if acked:
            # 放后台发：等回执再排队的话，后一次点击会插到前面，走错棋
            self._spawn(self._ack(api, iid, 0))
        async with lock:
            if self.rooms.get(room.id) is not room:
                if not acked:
                    await self._ack(api, iid, 0)
                return
            plan = actions.click(room, user, click, time.time(), self.settings)
            if not acked:
                await self._ack(api, iid, plan.ack)
            if plan.ack != DENIED.ack:
                # 对局双方的点击都刷新回复凭证（点错也算），超时换手时用最新的
                event_id = str(getattr(interaction, "event_id", "") or iid)
                room.reply = sender.new_ctx("event", event_id)
            await self.execute(room, plan, api)

    def _may_click(self, room: Room, user: str, click: Click) -> bool:
        """锁外的快速权限判断：观众、已在别的房间的人直接回执无权限。"""
        if room.state == WAITING:
            if click.op == "j":
                busy = self.room_of_user(user)
                return busy is None or busy is room
            return click.op != "c" or user == room.creator
        return user in room.players.values()

    @staticmethod
    async def _ack(api: Any, iid: str, code: int) -> None:
        try:
            await api.on_interaction_result(iid, code)
        except Exception as exc:
            logger.debug(f"[棋类对战] 回执失败：{exc}")

    # ---------- 执行计划 ----------
    async def execute(self, room: Room, plan: Plan, api: Any) -> None:
        sent_all = True
        for out in plan.sends:
            image = await self._image(room) if out.image else None
            keyboard = sender.keyboard_json(room, out.keyboard) if out.keyboard else None
            msg_id = await sender.send(
                api, room.group, room.reply, out.text, keyboard, image,
                self._image_size(room), f"{media.FILE_PREFIX}{room.id}_{room.ver}.png",
            )
            if msg_id:
                room.store(out.slot, msg_id)
            else:
                sent_all = False
                if out.slot in ("board", "halves"):
                    # 行动方看不到完整棋盘：停表，等有人点棋盘或发 /棋局，不冤枉判负
                    room.paused = True
                    break  # 上半盘没发出去时，不单独发下半盘
        # 新消息没发出去时不撤旧消息，免得群里连一张棋盘都没有；对局已结束则一定要撤
        if (sent_all or plan.remove) and plan.recall:
            if plan.fallback:
                # 取消房间：卡片撤不掉时才补一句文字
                results = [await sender.recall(api, room.group, m) for m in plan.recall]
                if not all(results):
                    await sender.send(api, room.group, room.reply, plan.fallback)
            else:
                self._spawn(self._recall_all(api, room.group, plan.recall))
        elif plan.recall:
            # 留着 ID，下一张棋盘发出后一起撤
            room.msgs["notes"].extend(plan.recall)
        if plan.outcome is not None and plan.record:
            self.stats.record(room.group, room.game, room.players, plan.outcome)
        if plan.remove:
            self._remove(room)
        elif plan.changed:
            self.schedule(room)
        if plan.changed or plan.remove:
            self.save()

    async def _recall_all(self, api: Any, group: str, ids: list[str]) -> None:
        for msg_id in ids:
            await sender.recall(api, group, msg_id)

    async def _image(self, room: Room) -> bytes:
        cached = self.images.get(room.id)
        if cached and cached[0] == room.ver:
            return cached[1]
        data = await asyncio.to_thread(render_room, room)
        self.images[room.id] = (room.ver, data)
        return data

    def _image_size(self, room: Room) -> tuple[int, int]:
        w, h = SIZES[room.game]
        return self.image_width, round(self.image_width * h / w)

    def _remove(self, room: Room) -> None:
        self.rooms.pop(room.id, None)
        self.images.pop(room.id, None)
        timer = self.timers.pop(room.id, None)
        if timer and timer is not asyncio.current_task():
            timer.cancel()

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self.background.add(task)
        task.add_done_callback(self.background.discard)

    # ---------- 定时器 ----------
    def schedule(self, room: Room) -> None:
        old = self.timers.pop(room.id, None)
        if old and old is not asyncio.current_task():
            old.cancel()
        if room.paused:
            return
        self.timers[room.id] = asyncio.create_task(self._fire(room.id, room.ver, room.deadline))

    async def _fire(self, rid: str, ver: int, deadline: float) -> None:
        await asyncio.sleep(max(0.0, deadline - time.time()))
        try:
            room = self.rooms.get(rid)
            if room is None:
                return
            # 重启时 deadline 可能已过，但 QQ 平台还没连上：等连上再处理，
            # 否则局面换手了却一条消息都发不出去
            api = await self._wait_api(room.platform)
            async with self.lock(rid):
                room = self.rooms.get(rid)
                if room is None or room.ver != ver or room.deadline != deadline:
                    return
                offline = time.time() - deadline > OFFLINE_SECONDS
                if offline and room.state != WAITING and not sender.ctx_alive(room.reply):
                    # 离线太久，凭证过期发不出消息：暂停计时，不悄悄跳步或判负
                    room.paused = True
                    self.timers.pop(rid, None)
                    self.save()
                    return
                plan = actions.timeout(room, time.time(), self.settings)
                await self.execute(room, plan, api)
        except Exception as exc:
            logger.error(f"[棋类对战] 房间 {rid} 超时处理失败：{exc}", exc_info=True)

    # ---------- 指令 ----------
    async def create(
        self, api: Any, platform_id: str, group: str, user: str, msg_id: str, game: str
    ) -> str | None:
        """开局；返回需要回复的提示文字，None 表示已经发过消息。"""
        current = self.room_in_group(group)
        if current is not None and current.state == WAITING:
            return f"本群已有{current.rules.name}对局在等待对手，点卡片上的「加入对局」即可"
        if current is not None:
            return f"本群已有{current.rules.name}对局（房间 {current.id}），发送 /棋局 查看"
        busy = self.room_of_user(user)
        if busy is not None:
            return f"你已经在房间 {busy.id} 的对局里了"
        if len(self.rooms) >= self.max_rooms:
            return "当前对局太多，请稍后再试"
        room = Room(id=self._new_id(), game=game, group=group, platform=platform_id, creator=user)
        room.reply = sender.new_ctx("msg", msg_id)
        self.rooms[room.id] = room
        async with self.lock(room.id):
            await self.execute(room, actions.create(room, time.time(), self.settings), api)
        if not room.msgs["waiting"]:
            self._remove(room)
            self.save()
            return "开局消息发送失败，请稍后再试"
        return None

    async def run(self, group: str, msg_id: str, api: Any, make_plan) -> bool:
        """对本群的房间执行一个动作；本群没有房间返回 False。"""
        room = self.room_in_group(group)
        if room is None:
            return False
        async with self.lock(room.id):
            if self.rooms.get(room.id) is not room:
                return False
            plan = make_plan(room)
            if plan.sends or plan.recall:
                room.reply = sender.new_ctx("msg", msg_id)
            await self.execute(room, plan, api)
        return True

    async def reply(self, api: Any, group: str, msg_id: str, text: str) -> None:
        await sender.send(api, group, sender.new_ctx("msg", msg_id), text)

    def stats_text(self, group: str, user: str) -> str:
        return texts.stats(user, self.stats.get(group, user))
