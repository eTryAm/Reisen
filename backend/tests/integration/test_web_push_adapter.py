"""
V1 Web Push (VAPID RFC 8292 + aes128gcm RFC 8291) adapter, config, API,
and outbox worker integration tests.

All EC P-256 VAPID keys and subscriber keys are generated ephemerally at
test runtime — zero real or hardcoded private keys exist in source code.
"""

import base64
from datetime import datetime, timedelta, timezone
import json
import os
import re
import struct
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
import structlog

from app.core.config import Settings, validate_production_settings
from app.core.database import Base
from app.core.security import create_access_token
from app.models.notification import Notification, NotificationTemplate
from app.models.push_notification import (
    DeliveryStatus,
    NotificationDelivery,
    PushSubscription,
)
from app.models.user import User, UserType
from app.schemas.push_notification import PushSubscriptionCreate
from app.services.push import (
    DeliveryOutcome,
    PushMessage,
    PushOutboxWorker,
    WebPushAdapter,
    enqueue_push_deliveries,
    register_or_refresh_subscription,
    validate_vapid_settings,
)

TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
VALID_ENDPOINT = "https://fcm.googleapis.com/fcm/send/synth-endpoint-token-0123456789"
SYNTH_SUBJECT = "mailto:ops@reisen.example.invalid"


def _b64u_enc(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_dec(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + pad).encode("ascii"))


def _gen_vapid_pair():
    """Generate an ephemeral P-256 VAPID keypair in raw base64url + PKCS#8 PEM formats."""
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_bytes = priv.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    priv_scalar = priv.private_numbers().private_value.to_bytes(32, "big")
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    return _b64u_enc(pub_bytes), _b64u_enc(priv_scalar), priv_pem, priv.public_key()


def _gen_subscriber_keys():
    """Simulate a browser PushSubscription keypair (p256dh + 16-byte auth)."""
    ua_priv = ec.generate_private_key(ec.SECP256R1())
    ua_pub_bytes = ua_priv.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    auth_secret = os.urandom(16)
    return ua_priv, ua_pub_bytes, auth_secret, _b64u_enc(ua_pub_bytes), _b64u_enc(auth_secret)


def _decrypt_aes128gcm(body: bytes, ua_priv, ua_pub_bytes: bytes, auth_secret: bytes) -> bytes:
    """Independent RFC 8291 single-record `aes128gcm` receiver decryption."""
    salt = body[:16]
    rs = struct.unpack(">I", body[16:20])[0]
    assert rs == 4096
    idlen = body[20]
    assert idlen == 65
    as_pub_bytes = body[21 : 21 + idlen]
    ciphertext = body[21 + idlen :]

    as_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub_bytes)
    ecdh_secret = ua_priv.exchange(ec.ECDH(), as_pub)
    key_info = b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth_secret, info=key_info).derive(
        ecdh_secret
    )
    cek = HKDF(
        algorithm=hashes.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00"
    ).derive(ikm)
    nonce = HKDF(
        algorithm=hashes.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00"
    ).derive(ikm)
    padded = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert padded.endswith(b"\x02")
    return padded[:-1]


def _make_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "testing",
        "SECRET_KEY": "s" * 48,
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "REDIS_URL": "redis://localhost:6379/0",
        "SMS_PROVIDER": "disabled",
        "FCM_ENABLED": False,
        "WEB_PUSH_ENABLED": False,
        "PUSH_ENVIRONMENT": "development",
        "VAPID_PUBLIC_KEY": "",
        "VAPID_PRIVATE_KEY": "",
        "VAPID_SUBJECT": "",
        "VAPID_KEY_ID": "",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_default_push_flags_are_disabled():
    s = Settings(SECRET_KEY="s" * 48, DATABASE_URL="sqlite+aiosqlite:///:memory:")
    assert s.FCM_ENABLED is False
    assert s.WEB_PUSH_ENABLED is False


@pytest.mark.asyncio
async def test_web_push_adapter_success_roundtrip_encryption_and_vapid_jwt():
    pub_b64, priv_b64, priv_pem, pub_key_obj = _gen_vapid_pair()
    ua_priv, ua_pub_bytes, auth_secret, p256dh_b64, auth_b64 = _gen_subscriber_keys()

    for key_label, priv_input in [("raw_b64url", priv_b64), ("pem", priv_pem)]:
        captured: list[httpx.Request] = []

        def handler(req: httpx.Request) -> httpx.Response:
            captured.append(req)
            return httpx.Response(201, headers={"Location": "https://fcm.googleapis.com/m/123"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
            adapter = WebPushAdapter(
                vapid_public_key=pub_b64,
                vapid_private_key=priv_input,
                vapid_subject=SYNTH_SUBJECT,
                vapid_key_id="k1",
                http_client=http_client,
            )
            msg = PushMessage(
                token=VALID_ENDPOINT,
                title="Captain Assigned",
                body="Arriving in 3 min",
                data={"event_type": "ride_accepted", "delivery_id": "deliv-1", "route": "/ride"},
                priority="high",
                ttl_seconds=120,
                collapse_tag="ride-offer:very-long-id-with-colons-1234567890",
                p256dh=p256dh_b64,
                auth_secret=auth_b64,
            )
            res = await adapter.send(msg)

        assert res.outcome == DeliveryOutcome.provider_accepted, key_label
        assert res.http_status == 201
        assert res.provider_message_id == "https://fcm.googleapis.com/m/123"
        assert len(captured) == 1
        req = captured[0]

        assert req.headers["Content-Encoding"] == "aes128gcm"
        assert req.headers["Content-Type"] == "application/octet-stream"
        assert req.headers["TTL"] == "120"
        assert req.headers["Urgency"] == "high"
        assert TOPIC_RE.match(req.headers["Topic"])

        # Verify RFC 8292 ES256 VAPID Authorization header
        auth_hdr = req.headers["Authorization"]
        assert auth_hdr.startswith("vapid t=")
        parts = dict(p.strip().split("=", 1) for p in auth_hdr[len("vapid ") :].split(","))
        assert parts["k"] == pub_b64
        hdr_b64, pay_b64, sig_b64 = parts["t"].split(".")
        assert json.loads(_b64u_dec(hdr_b64)) == {"typ": "JWT", "alg": "ES256"}
        claims = json.loads(_b64u_dec(pay_b64))
        assert claims["aud"] == "https://fcm.googleapis.com"
        assert claims["sub"] == SYNTH_SUBJECT
        raw_sig = _b64u_dec(sig_b64)
        assert len(raw_sig) == 64
        der_sig = encode_dss_signature(
            int.from_bytes(raw_sig[:32], "big"),
            int.from_bytes(raw_sig[32:], "big"),
        )
        pub_key_obj.verify(
            der_sig, f"{hdr_b64}.{pay_b64}".encode("ascii"), ec.ECDSA(hashes.SHA256())
        )

        # Verify RFC 8291 decryption matches exact original JSON payload
        plaintext = _decrypt_aes128gcm(req.content, ua_priv, ua_pub_bytes, auth_secret)
        decoded = json.loads(plaintext.decode("utf-8"))
        assert decoded["title"] == "Captain Assigned"
        assert decoded["body"] == "Arriving in 3 min"
        assert decoded["data"]["delivery_id"] == "deliv-1"
        assert decoded["data"]["route"] == "/ride"


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code,expected_code", [(404, "SUBSCRIPTION_NOT_FOUND"), (410, "SUBSCRIPTION_GONE")])
async def test_web_push_adapter_invalid_subscription_http_revokes(status_code, expected_code):
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _r: httpx.Response(status_code))
    ) as client:
        adapter = WebPushAdapter(
            vapid_public_key=pub_b64,
            vapid_private_key=priv_b64,
            vapid_subject=SYNTH_SUBJECT,
            http_client=client,
        )
        res = await adapter.send(
            PushMessage(
                token=VALID_ENDPOINT,
                title="t",
                body="b",
                p256dh=p256dh_b64,
                auth_secret=auth_b64,
            )
        )
    assert res.outcome == DeliveryOutcome.permanent_invalid
    assert res.revoke_subscription is True
    assert res.error_code == expected_code


@pytest.mark.asyncio
async def test_web_push_adapter_bad_endpoint_and_keys_revoke():
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()
    adapter = WebPushAdapter(
        vapid_public_key=pub_b64,
        vapid_private_key=priv_b64,
        vapid_subject=SYNTH_SUBJECT,
    )

    cases = [
        ("http://fcm.googleapis.com/fcm/send/abc123", p256dh_b64, auth_b64, "invalid_endpoint"),
        ("https://127.0.0.1/push", p256dh_b64, auth_b64, "invalid_endpoint"),
        (VALID_ENDPOINT, None, auth_b64, "missing_subscription_keys"),
        (VALID_ENDPOINT, "bad-key", auth_b64, "invalid_subscription_keys"),
        (VALID_ENDPOINT, p256dh_b64, _b64u_enc(b"short"), "invalid_subscription_keys"),
    ]
    for endpoint, p256dh, auth, expected_code in cases:
        res = await adapter.send(
            PushMessage(token=endpoint, title="t", body="b", p256dh=p256dh, auth_secret=auth)
        )
        assert res.outcome == DeliveryOutcome.permanent_invalid
        assert res.revoke_subscription is True
        assert res.error_code == expected_code


@pytest.mark.asyncio
async def test_web_push_adapter_transient_errors_and_network_timeouts():
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()

    for code, expected_err in [
        (429, "RATE_LIMITED"),
        (500, "http_500"),
        (502, "http_502"),
        (503, "http_503"),
        (504, "http_504"),
    ]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _r, sc=code: httpx.Response(sc))
        ) as client:
            adapter = WebPushAdapter(
                vapid_public_key=pub_b64,
                vapid_private_key=priv_b64,
                vapid_subject=SYNTH_SUBJECT,
                http_client=client,
            )
            res = await adapter.send(
                PushMessage(
                    token=VALID_ENDPOINT, title="t", body="b", p256dh=p256dh_b64, auth_secret=auth_b64
                )
            )
        assert res.outcome == DeliveryOutcome.transient_retry
        assert res.revoke_subscription is False
        assert res.error_code == expected_err

    for exc, expected_err in [
        (httpx.ConnectTimeout("ct"), "connect_timeout"),
        (httpx.ReadTimeout("rt"), "timeout"),
        (httpx.ConnectError("ce"), "network_error"),
    ]:
        def raise_it(_r, e=exc):
            raise e

        async with httpx.AsyncClient(transport=httpx.MockTransport(raise_it)) as client:
            adapter = WebPushAdapter(
                vapid_public_key=pub_b64,
                vapid_private_key=priv_b64,
                vapid_subject=SYNTH_SUBJECT,
                http_client=client,
            )
            res = await adapter.send(
                PushMessage(
                    token=VALID_ENDPOINT, title="t", body="b", p256dh=p256dh_b64, auth_secret=auth_b64
                )
            )
        assert res.outcome == DeliveryOutcome.transient_retry
        assert res.revoke_subscription is False
        assert res.error_code == expected_err


@pytest.mark.asyncio
async def test_web_push_adapter_config_failures_and_secret_hygiene():
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    other_pub_b64, _, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()

    # HTTP 400/401/403/413/302 -> config_error, never revoke valid subscription
    for status_code in (400, 401, 403, 413, 302):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _r, sc=status_code: httpx.Response(sc))
        ) as client:
            adapter = WebPushAdapter(
                vapid_public_key=pub_b64,
                vapid_private_key=priv_b64,
                vapid_subject=SYNTH_SUBJECT,
                http_client=client,
            )
            res = await adapter.send(
                PushMessage(
                    token=VALID_ENDPOINT, title="t", body="b", p256dh=p256dh_b64, auth_secret=auth_b64
                )
            )
        assert res.outcome == DeliveryOutcome.config_error
        assert res.revoke_subscription is False

    # Oversized payload rejected before network send
    adapter = WebPushAdapter(
        vapid_public_key=pub_b64,
        vapid_private_key=priv_b64,
        vapid_subject=SYNTH_SUBJECT,
    )
    res_big = await adapter.send(
        PushMessage(
            token=VALID_ENDPOINT,
            title="big",
            body="x" * 5000,
            p256dh=p256dh_b64,
            auth_secret=auth_b64,
        )
    )
    assert res_big.outcome == DeliveryOutcome.config_error
    assert res_big.error_code == "PAYLOAD_TOO_LARGE"

    # Mismatched / bad VAPID credentials return config_error without logging secrets
    bad_adapter = WebPushAdapter(
        vapid_public_key=other_pub_b64,
        vapid_private_key=priv_b64,
        vapid_subject=SYNTH_SUBJECT,
    )
    with structlog.testing.capture_logs() as logs:
        res_bad = await bad_adapter.send(
            PushMessage(
                token=VALID_ENDPOINT, title="t", body="b", p256dh=p256dh_b64, auth_secret=auth_b64
            )
        )
    assert res_bad.outcome == DeliveryOutcome.config_error
    assert res_bad.error_code == "vapid_config_error"
    assert res_bad.revoke_subscription is False
    rendered = json.dumps(logs)
    assert priv_b64 not in rendered
    assert auth_b64 not in rendered
    assert p256dh_b64 not in rendered
    assert VALID_ENDPOINT not in rendered

    # Shared owned client lifecycle
    c1 = await adapter._get_http_client()
    c2 = await adapter._get_http_client()
    assert c1 is c2
    await adapter.aclose()
    assert c1.is_closed


def test_vapid_settings_and_production_validation():
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    other_pub_b64, _, _, _ = _gen_vapid_pair()

    assert validate_vapid_settings(
        public_key=pub_b64, private_key=priv_b64, subject=SYNTH_SUBJECT, key_id="v1"
    ) == (pub_b64, SYNTH_SUBJECT)

    for kwargs in [
        dict(public_key="", private_key=priv_b64, subject=SYNTH_SUBJECT),
        dict(public_key="not-a-key", private_key=priv_b64, subject=SYNTH_SUBJECT),
        dict(public_key=other_pub_b64, private_key=priv_b64, subject=SYNTH_SUBJECT),
        dict(public_key=pub_b64, private_key=priv_b64, subject="http://invalid.example.com"),
        dict(public_key=pub_b64, private_key=priv_b64, subject=SYNTH_SUBJECT, key_id="k" * 33),
    ]:
        with pytest.raises(ValueError) as exc_info:
            validate_vapid_settings(**kwargs)
        assert priv_b64 not in str(exc_info.value)

    prod_base = dict(
        ENVIRONMENT="production",
        PUSH_ENVIRONMENT="production",
        SECRET_KEY="p" * 48,
        DATABASE_URL="postgresql+asyncpg://user:pass@localhost/reisen",
        SMS_PROVIDER="disabled",
        GEOAPIFY_API_KEY="real_geo_key_value_1234567890",
        OPENROUTESERVICE_API_KEY="real_ors_key_value_1234567890",
        MAP_TILE_URL="https://maps.geoapify.com/v1/tile/{z}/{x}/{y}.png?apiKey=realkey",
        CORS_ORIGINS="https://reisen.youthempowerment.in",
        FCM_ENABLED=False,
    )

    # Disabled -> no VAPID required when PUSH_ENVIRONMENT=production
    validate_production_settings(Settings(**prod_base, WEB_PUSH_ENABLED=False))

    # Missing/non-production PUSH_ENVIRONMENT fails closed even when WEB_PUSH_ENABLED=False
    with pytest.raises(RuntimeError, match="PUSH_ENVIRONMENT"):
        validate_production_settings(
            Settings(**{**prod_base, "PUSH_ENVIRONMENT": "development"}, WEB_PUSH_ENABLED=False)
        )

    # Enabled without VAPID -> fails closed
    with pytest.raises(RuntimeError, match="VAPID"):
        validate_production_settings(Settings(**prod_base, WEB_PUSH_ENABLED=True))

    # Enabled with valid ephemeral VAPID -> passes while FCM stays disabled
    validate_production_settings(
        Settings(
            **prod_base,
            WEB_PUSH_ENABLED=True,
            VAPID_PUBLIC_KEY=pub_b64,
            VAPID_PRIVATE_KEY=priv_b64,
            VAPID_SUBJECT=SYNTH_SUBJECT,
            VAPID_KEY_ID="v1",
        )
    )


@pytest_asyncio.fixture
async def wp_session_factory(tmp_path):
    db_file = tmp_path / "wp_worker.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[
                User.__table__,
                NotificationTemplate.__table__,
                Notification.__table__,
                PushSubscription.__table__,
                NotificationDelivery.__table__,
            ],
        )
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_config_endpoint_and_worker_web_push_end_to_end(client, wp_session_factory):
    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()

    disabled_cfg = _make_settings(
        WEB_PUSH_ENABLED=False,
        FCM_ENABLED=False,
        VAPID_PUBLIC_KEY=pub_b64,
        VAPID_PRIVATE_KEY=priv_b64,
        VAPID_SUBJECT=SYNTH_SUBJECT,
    )
    with patch("app.api.v1.endpoints.push_notifications.get_settings", return_value=disabled_cfg):
        r_off = await client.get("/api/v1/notifications/push/config")
        assert r_off.status_code == 200
        assert r_off.json()["vapid_public_key"] is None
        assert r_off.json()["fcm_enabled"] is False
        assert r_off.json()["web_push_enabled"] is False

    enabled_cfg = _make_settings(
        PUSH_ENVIRONMENT="preview",
        WEB_PUSH_ENABLED=True,
        FCM_ENABLED=False,
        VAPID_PUBLIC_KEY=pub_b64,
        VAPID_PRIVATE_KEY=priv_b64,
        VAPID_SUBJECT=SYNTH_SUBJECT,
    )
    with patch("app.api.v1.endpoints.push_notifications.get_settings", return_value=enabled_cfg):
        r_on = await client.get("/api/v1/notifications/push/config")
        assert r_on.status_code == 200
        body = r_on.json()
        assert body["web_push_enabled"] is True
        assert body["fcm_enabled"] is False
        assert body["vapid_public_key"] == pub_b64
        assert priv_b64 not in r_on.text
        assert SYNTH_SUBJECT not in r_on.text

    # Worker dispatches a Web Push delivery and revokes/scrubs on HTTP 410
    now = datetime.now(timezone.utc)
    async with wp_session_factory() as db:
        u = User(
            id=uuid4(),
            mobile_number="9999900011",
            user_type=UserType.passenger,
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        await db.flush()
        sub = await register_or_refresh_subscription(
            db,
            user=u,
            payload=PushSubscriptionCreate(
                provider="web_push",
                platform="web",
                endpoint_or_token=VALID_ENDPOINT,
                p256dh=p256dh_b64,
                auth_secret=auth_b64,
                vapid_key_id="v1",
            ),
            origin_header="https://reisen.youthempowerment.in",
            settings=enabled_cfg,
        )
        await enqueue_push_deliveries(
            db,
            user_ids=[u.id],
            app_scope="customer",
            event_type="ride_accepted",
            idempotency_key="wp:ok:1",
            collapse_tag="ride:wp-1",
            payload={"title": "Accepted", "body": "On the way"},
            expires_at=now + timedelta(minutes=2),
            settings=enabled_cfg,
        )
        await db.commit()
        uid, sub_id = u.id, sub.id

    mode = {"code": 201}

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _r: httpx.Response(mode["code"]))
    ) as http_client:
        adapter = WebPushAdapter(
            vapid_public_key=pub_b64,
            vapid_private_key=priv_b64,
            vapid_subject=SYNTH_SUBJECT,
            http_client=http_client,
        )
        worker = PushOutboxWorker(
            session_factory=wp_session_factory,
            providers={"web_push": adapter},
            worker_id="w-wp",
            environment="preview",
        )
        stats_ok = await worker.process_once()
        assert stats_ok["provider_accepted"] == 1

        # Second message receives 410 Gone -> subscription revoked and scrubbed
        async with wp_session_factory() as db:
            await enqueue_push_deliveries(
                db,
                user_ids=[uid],
                app_scope="customer",
                event_type="ride_arrived",
                idempotency_key="wp:gone:1",
                collapse_tag="ride:wp-2",
                payload={"title": "Arrived", "body": "At pickup"},
                expires_at=now + timedelta(minutes=2),
                settings=enabled_cfg,
            )
            await db.commit()

        mode["code"] = 410
        stats_gone = await worker.process_once()
        assert stats_gone["failed"] == 1

    async with wp_session_factory() as db:
        s_after = (
            await db.execute(select(PushSubscription).where(PushSubscription.id == sub_id))
        ).scalar_one()
        assert s_after.is_active is False
        assert s_after.revocation_reason == "SUBSCRIPTION_GONE"
        assert s_after.endpoint_or_token is None
        assert s_after.p256dh is None
        assert s_after.auth_secret is None
        delivs = (
            await db.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.idempotency_key.in_(["wp:ok:1", "wp:gone:1"])
                )
            )
        ).scalars().all()
        assert sorted(d.status for d in delivs) == [
            DeliveryStatus.failed.value,
            DeliveryStatus.provider_accepted.value,
        ]


@pytest.mark.asyncio
async def test_vapid_jwt_audience_normalizes_default_port_443():
    from app.services.push.base import validate_web_push_endpoint
    from app.services.push.web_push_adapter import _build_vapid_jwt

    pub_b64, priv_b64, _, _ = _gen_vapid_pair()
    _, _, _, p256dh_b64, auth_b64 = _gen_subscriber_keys()
    captured_auds: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        auth_header = request.headers["Authorization"]
        jwt_part = auth_header.split("vapid t=", 1)[1].split(",", 1)[0]
        claims = json.loads(_b64u_dec(jwt_part.split(".")[1]).decode("utf-8"))
        captured_auds.append(claims["aud"])
        return httpx.Response(201)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        adapter = WebPushAdapter(
            vapid_public_key=pub_b64,
            vapid_private_key=priv_b64,
            vapid_subject=SYNTH_SUBJECT,
            http_client=http_client,
        )
        for endpoint in (
            "https://fcm.googleapis.com:443/fcm/send/synth-port443-token",
            "https://fcm.googleapis.com/fcm/send/synth-normal-token",
        ):
            res = await adapter.send(
                PushMessage(
                    token=endpoint,
                    title="Test",
                    body="Check aud",
                    p256dh=p256dh_b64,
                    auth_secret=auth_b64,
                )
            )
            assert res.outcome == DeliveryOutcome.provider_accepted

    assert captured_auds == [
        "https://fcm.googleapis.com",
        "https://fcm.googleapis.com",
    ]

    # Non-default HTTPS port remains rejected by endpoint validator
    with pytest.raises(ValueError):
        validate_web_push_endpoint("https://fcm.googleapis.com:8443/fcm/send/bad")

    # Direct helper check with uppercase host and explicit :443
    priv = ec.generate_private_key(ec.SECP256R1())
    token = _build_vapid_jwt(
        endpoint_url="https://FCM.GOOGLEAPIS.COM:443/fcm/send/abc",
        private_key=priv,
        subject=SYNTH_SUBJECT,
    )
    claims = json.loads(_b64u_dec(token.split(".")[1]).decode("utf-8"))
    assert claims["aud"] == "https://fcm.googleapis.com"
