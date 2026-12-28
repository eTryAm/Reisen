"""Provider-agnostic push notification adapters and durable outbox service."""

from app.services.push.base import (
    DeliveryOutcome,
    DeliveryResult,
    PushMessage,
    PushProvider,
    hash_push_token,
    mask_token_hash,
    sanitize_push_payload,
    validate_web_push_endpoint,
)
from app.services.push.fcm_adapter import FcmHttpV1Adapter
from app.services.push.ride_events import (
    RIDE_OFFER_ENTITY_TYPE,
    RIDE_STATUS_ENTITY_TYPE,
    cancel_pending_ride_offer_pushes,
    enqueue_captain_ride_offer_push,
    enqueue_customer_ride_status_push,
)
from app.services.push.web_push_adapter import WebPushAdapter, validate_vapid_settings
from app.services.push.service import (
    CAPTAIN_ANDROID_PACKAGE,
    CUSTOMER_ANDROID_PACKAGE,
    PushOutboxWorker,
    cancel_pending_entity_deliveries,
    deactivate_user_subscriptions,
    enqueue_push_deliveries,
    notify_push_worker,
    register_or_refresh_subscription,
    resolve_user_app_scope,
    revoke_subscription,
)

__all__ = [
    "CAPTAIN_ANDROID_PACKAGE",
    "CUSTOMER_ANDROID_PACKAGE",
    "DeliveryOutcome",
    "DeliveryResult",
    "FcmHttpV1Adapter",
    "PushMessage",
    "PushOutboxWorker",
    "PushProvider",
    "RIDE_OFFER_ENTITY_TYPE",
    "RIDE_STATUS_ENTITY_TYPE",
    "WebPushAdapter",
    "cancel_pending_entity_deliveries",
    "cancel_pending_ride_offer_pushes",
    "deactivate_user_subscriptions",
    "enqueue_captain_ride_offer_push",
    "enqueue_customer_ride_status_push",
    "enqueue_push_deliveries",
    "hash_push_token",
    "mask_token_hash",
    "notify_push_worker",
    "register_or_refresh_subscription",
    "resolve_user_app_scope",
    "revoke_subscription",
    "sanitize_push_payload",
    "validate_vapid_settings",
    "validate_web_push_endpoint",
]
