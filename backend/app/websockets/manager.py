"""
WebSocket connection manager with Redis Pub/Sub cross-worker fan-out.

Within a single worker, tracks active WebSocket connections by `user_id` and
`user_type`. Across multiple workers, publishes events to Redis Pub/Sub channel
`reisen:ws:events` with `origin = instance_id` deduplication.
"""

import asyncio
from collections import defaultdict
import json
from typing import Any, Iterable, Optional
from uuid import UUID, uuid4

from fastapi import WebSocket
import redis.asyncio as aioredis
import structlog

from app.core.config import get_settings

logger = structlog.get_logger()
WS_PUBSUB_CHANNEL = "reisen:ws:events"


class ConnectionManager:
    def __init__(self) -> None:
        self.instance_id: str = uuid4().hex
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._user_types: dict[str, str] = {}
        self._ride_subscribers: dict[str, set[str]] = defaultdict(set)
        self._redis_client: Optional[aioredis.Redis] = None
        self._pubsub: Optional[aioredis.client.PubSub] = None
        self._listener_task: Optional[asyncio.Task] = None

    async def start_redis_listener(self) -> None:
        """Start background Redis Pub/Sub subscriber (fails gracefully if Redis offline)."""
        settings = get_settings()
        if settings.ENVIRONMENT == "testing" or self._listener_task is not None:
            return
        try:
            client = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=5,
                health_check_interval=30,
                retry_on_timeout=True,
            )
            await client.ping()
            pubsub = client.pubsub()
            await pubsub.subscribe(WS_PUBSUB_CHANNEL)
            self._redis_client = client
            self._pubsub = pubsub
            self._listener_task = asyncio.create_task(self._pubsub_loop())
            logger.info("WebSocket Redis Pub/Sub listener started", channel=WS_PUBSUB_CHANNEL)
        except Exception as exc:
            logger.warning("WebSocket Redis Pub/Sub unavailable; running single-worker mode", error=str(exc))
            await self.stop_redis_listener()

    async def stop_redis_listener(self) -> None:
        """Cleanly cancel Redis Pub/Sub listener and close connections."""
        if self._listener_task is not None:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
            self._listener_task = None
        if self._pubsub is not None:
            try:
                await self._pubsub.unsubscribe(WS_PUBSUB_CHANNEL)
                await self._pubsub.aclose()
            except Exception:
                pass
            self._pubsub = None
        if self._redis_client is not None:
            try:
                await self._redis_client.aclose()
            except Exception:
                pass
            self._redis_client = None

    async def _pubsub_loop(self) -> None:
        if self._pubsub is None:
            return
        try:
            async for message in self._pubsub.listen():
                if message.get("type") != "message":
                    continue
                raw = message.get("data")
                if not raw:
                    continue
                try:
                    envelope = json.loads(raw)
                except Exception:
                    continue
                if envelope.get("origin") == self.instance_id:
                    continue
                payload = envelope.get("payload")
                if not isinstance(payload, dict):
                    continue
                scope = envelope.get("scope")
                if scope == "admins":
                    await self._deliver_local_admins(payload)
                elif scope == "users":
                    for uid in envelope.get("user_ids", []):
                        await self._deliver_local_user(uid, payload)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("WebSocket Redis Pub/Sub loop stopped", error=str(exc))

    async def _publish(self, scope: str, payload: dict[str, Any], user_ids: list[str] | None = None) -> None:
        if self._redis_client is None:
            return
        try:
            envelope = {
                "origin": self.instance_id,
                "scope": scope,
                "user_ids": user_ids or [],
                "payload": payload,
            }
            await self._redis_client.publish(WS_PUBSUB_CHANNEL, json.dumps(envelope))
        except Exception:
            pass

    async def connect(self, websocket: WebSocket, user_id: str, user_type: str) -> None:
        await websocket.accept()
        self._connections[user_id].add(websocket)
        self._user_types[user_id] = user_type

    def disconnect(self, websocket: WebSocket, user_id: str) -> None:
        sockets = self._connections.get(user_id)
        if sockets and websocket in sockets:
            sockets.discard(websocket)
        if sockets is not None and len(sockets) == 0:
            self._connections.pop(user_id, None)
            self._user_types.pop(user_id, None)
            for rid in list(self._ride_subscribers.keys()):
                subs = self._ride_subscribers.get(rid)
                if subs:
                    subs.discard(user_id)
                    if not subs:
                        self._ride_subscribers.pop(rid, None)

    def subscribe_ride(self, user_id: str | UUID, ride_id: str | UUID) -> None:
        self._ride_subscribers[str(ride_id)].add(str(user_id))

    def unsubscribe_ride(self, user_id: str | UUID, ride_id: str | UUID) -> None:
        rid = str(ride_id)
        subs = self._ride_subscribers.get(rid)
        if subs:
            subs.discard(str(user_id))
            if not subs:
                self._ride_subscribers.pop(rid, None)

    def clear_ride_subscriptions(self, ride_id: str | UUID) -> None:
        self._ride_subscribers.pop(str(ride_id), None)

    def has_ride_subscribers(self, ride_id: str | UUID) -> bool:
        return bool(self._ride_subscribers.get(str(ride_id)))

    async def broadcast_ride_location(
        self,
        ride_id: str | UUID,
        passenger_user_id: Optional[str | UUID],
        payload: dict[str, Any],
    ) -> None:
        targets: list[str] = []
        if passenger_user_id:
            targets.append(str(passenger_user_id))
        for uid in self._ride_subscribers.get(str(ride_id), ()):
            if uid not in targets:
                targets.append(uid)
        if targets:
            await self.broadcast_to_users(targets, payload)

    def is_connected(self, user_id: str | UUID) -> bool:
        return bool(self._connections.get(str(user_id)))

    async def _deliver_local_user(self, uid: str, payload: dict[str, Any]) -> None:
        sockets = list(self._connections.get(uid, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(ws, uid)

    async def _deliver_local_admins(self, payload: dict[str, Any]) -> None:
        admin_uids = [uid for uid, utype in list(self._user_types.items()) if utype == "admin"]
        for uid in admin_uids:
            await self._deliver_local_user(uid, payload)

    async def send_to_user(self, user_id: str | UUID, payload: dict[str, Any]) -> None:
        uid = str(user_id)
        await self._deliver_local_user(uid, payload)
        await self._publish("users", payload, user_ids=[uid])

    async def broadcast_to_users(
        self, user_ids: Iterable[str | UUID], payload: dict[str, Any]
    ) -> None:
        uid_list = [str(u) for u in user_ids]
        if not uid_list:
            return
        for uid in uid_list:
            await self._deliver_local_user(uid, payload)
        await self._publish("users", payload, user_ids=uid_list)

    async def broadcast_to_admins(self, payload: dict[str, Any]) -> None:
        await self._deliver_local_admins(payload)
        await self._publish("admins", payload)


ws_manager = ConnectionManager()
