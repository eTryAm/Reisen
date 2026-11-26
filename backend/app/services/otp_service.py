"""
Pluggable Notification & SMS OTP delivery service.

Supports:
- disabled: Safe default while provider credentials & Indian DLT are pending (fails closed on send with HTTP 503)
- development: Console/dev-mode only (strictly fails closed in production!)
- fast2sms_whatsapp: Fast2SMS WhatsApp Business API (no Indian TRAI DLT required)
- fast2sms: Fast2SMS DLT/OTP SMS API (requires Indian DLT Entity ID, Sender ID, and Template ID)
- msg91: MSG91 OTP API (requires Auth Key, DLT Entity ID in production, and Template ID)
- twilio: Twilio Programmable Messaging REST API (for future enablement)

Actual SMS delivery stays disabled (`OTP_PROVIDER=disabled`) unless real credentials
and required DLT parameters are configured.
"""

from abc import ABC, abstractmethod
from typing import Any

from fastapi import HTTPException, status
import httpx
import structlog

from app.core.config import get_settings

logger = structlog.get_logger()


class OTPProvider(ABC):
    provider_name: str

    @abstractmethod
    async def send_otp(self, mobile_number: str, otp: str) -> None:
        ...


# Backward-compatible type alias for existing imports
SMSProvider = OTPProvider


class DisabledOTPProvider(OTPProvider):
    provider_name = "disabled"

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "OTP delivery is currently disabled. Configure OTP_PROVIDER along with "
                "approved SMS credentials and Indian DLT registration before enabling SMS OTP."
            ),
        )


class DevelopmentSMSProvider(OTPProvider):
    provider_name = "development"

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        settings = get_settings()
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Development OTP provider cannot be used in production",
            )
        logger.info("Dev OTP issued", mobile_ending=mobile_number[-4:])


class TwilioSMSProvider(OTPProvider):
    provider_name = "twilio"

    def __init__(self, account_sid: str, auth_token: str, from_number: str) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        to_num = mobile_number if mobile_number.startswith("+") else f"+91{mobile_number}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                url,
                auth=(self.account_sid, self.auth_token),
                data={
                    "From": self.from_number,
                    "To": to_num,
                    "Body": f"Your Reisen verification code is {otp}. Valid for 10 minutes.",
                },
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to dispatch OTP via Twilio",
                )


class MSG91SMSProvider(OTPProvider):
    provider_name = "msg91"

    def __init__(
        self,
        auth_key: str,
        template_id: str,
        sender_id: str = "REISEN",
        dlt_entity_id: str = "",
    ) -> None:
        self.auth_key = auth_key
        self.template_id = template_id
        self.sender_id = sender_id
        self.dlt_entity_id = dlt_entity_id

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        to_num = mobile_number.lstrip("+")
        if len(to_num) == 10:
            to_num = f"91{to_num}"
        payload: dict[str, Any] = {
            "template_id": self.template_id,
            "mobile": to_num,
            "otp": otp,
        }
        if self.sender_id:
            payload["sender"] = self.sender_id
        if self.dlt_entity_id:
            payload["DLT_TE_ID"] = self.dlt_entity_id
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://control.msg91.com/api/v5/otp",
                headers={"authkey": self.auth_key, "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to dispatch OTP via MSG91",
                )
            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("type") == "error":
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"MSG91 rejected OTP request: {body.get('message', 'unknown error')}",
                    )
            except ValueError:
                pass


class Fast2SMSSMSProvider(OTPProvider):
    provider_name = "fast2sms"

    def __init__(
        self,
        api_key: str,
        *,
        route: str = "dlt",
        sender_id: str = "",
        template_id: str = "",
        dlt_entity_id: str = "",
    ) -> None:
        self.api_key = api_key
        self.route = route
        self.sender_id = sender_id
        self.template_id = template_id
        self.dlt_entity_id = dlt_entity_id

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        clean_num = mobile_number.lstrip("+")
        if clean_num.startswith("91") and len(clean_num) == 12:
            clean_num = clean_num[2:]

        if self.route == "dlt":
            payload: dict[str, Any] = {
                "route": "dlt",
                "sender_id": self.sender_id,
                "message": self.template_id,
                "variables_values": otp,
                "numbers": clean_num,
            }
            if self.dlt_entity_id:
                payload["entity_id"] = self.dlt_entity_id
        else:
            payload = {"route": self.route, "variables_values": otp, "numbers": clean_num}

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://www.fast2sms.com/dev/bulkV2",
                headers={"authorization": self.api_key, "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Failed to dispatch OTP via Fast2SMS",
                )
            try:
                body = resp.json()
                if isinstance(body, dict) and body.get("return") is False:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Fast2SMS rejected OTP request",
                    )
            except ValueError:
                pass


class Fast2SMSWhatsAppOTPProvider(OTPProvider):
    """
    Fast2SMS WhatsApp Business Cloud API OTP provider (DLT-free).

    Supports:
    - Simple template mode (`message_id`): GET https://www.fast2sms.com/dev/whatsapp
    - Meta Authentication template mode (`template_name`): POST /dev/whatsapp/{version}/{phone_number_id}/messages
    """

    provider_name = "fast2sms_whatsapp"

    def __init__(
        self,
        api_key: str,
        phone_number_id: str,
        *,
        message_id: str = "",
        template_name: str = "",
        language: str = "en",
        api_version: str = "v26.0",
        include_button_otp: bool = True,
    ) -> None:
        self.api_key = api_key
        self.phone_number_id = phone_number_id
        self.message_id = message_id
        self.template_name = template_name
        self.language = language or "en"
        self.api_version = api_version or "v26.0"
        self.include_button_otp = include_button_otp

    async def send_otp(self, mobile_number: str, otp: str) -> None:
        clean_num = mobile_number.lstrip("+")
        if clean_num.startswith("91") and len(clean_num) == 12:
            clean_num = clean_num[2:]

        async with httpx.AsyncClient(timeout=12.0) as client:
            if self.template_name:
                url = f"https://www.fast2sms.com/dev/whatsapp/{self.api_version}/{self.phone_number_id}/messages"
                components: list[dict[str, Any]] = [
                    {"type": "body", "parameters": [{"type": "text", "text": otp}]}
                ]
                if self.include_button_otp:
                    components.append(
                        {
                            "type": "button",
                            "sub_type": "url",
                            "index": "0",
                            "parameters": [{"type": "text", "text": otp}],
                        }
                    )
                resp = await client.post(
                    url,
                    headers={"Authorization": self.api_key, "Content-Type": "application/json"},
                    json={
                        "messaging_product": "whatsapp",
                        "recipient_type": "individual",
                        "to": f"91{clean_num}",
                        "type": "template",
                        "template": {
                            "name": self.template_name,
                            "language": {"code": self.language},
                            "components": components,
                        },
                    },
                )
            else:
                resp = await client.get(
                    "https://www.fast2sms.com/dev/whatsapp",
                    headers={"Authorization": self.api_key},
                    params={
                        "message_id": self.message_id,
                        "phone_number_id": self.phone_number_id,
                        "numbers": clean_num,
                        "variables_values": otp,
                    },
                )

        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to dispatch OTP via Fast2SMS WhatsApp",
            )
        try:
            body = resp.json()
            if isinstance(body, dict) and (
                body.get("status") is False or body.get("return") is False
            ):
                msg = body.get("message") or "Fast2SMS WhatsApp rejected OTP request"
                if isinstance(msg, list):
                    msg = "; ".join(str(x) for x in msg)
                logger.warning("Fast2SMS WhatsApp OTP rejected", reason=str(msg))
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Fast2SMS WhatsApp error: {msg}",
                )
        except ValueError:
            pass


def _is_unset_credential(val: str) -> bool:
    low = (val or "").strip().lower()
    return (
        not low
        or low == "not-needed-in-dev"
        or "replace_with" in low
        or "placeholder" in low
        or "your-" in low
    )


def _is_dlt_configured_for_provider(provider: str) -> bool:
    settings = get_settings()
    if provider == "fast2sms":
        return not (
            _is_unset_credential(settings.DLT_ENTITY_ID)
            or _is_unset_credential(settings.FAST2SMS_SENDER_ID)
            or _is_unset_credential(settings.FAST2SMS_TEMPLATE_ID)
        )
    if provider == "msg91":
        return not (
            _is_unset_credential(settings.MSG91_TEMPLATE_ID)
            or _is_unset_credential(settings.MSG91_SENDER_ID)
            or _is_unset_credential(settings.DLT_ENTITY_ID)
        )
    return True


def get_otp_provider() -> OTPProvider:
    settings = get_settings()
    provider = settings.effective_otp_provider

    if provider == "disabled":
        return DisabledOTPProvider()

    if provider == "development":
        if settings.is_production:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="OTP_PROVIDER=development is forbidden in production",
            )
        return DevelopmentSMSProvider()

    if provider == "twilio":
        sid = (settings.TWILIO_ACCOUNT_SID or "").strip()
        tok = (settings.TWILIO_AUTH_TOKEN or settings.SMS_API_KEY or "").strip()
        frm = (settings.TWILIO_FROM_NUMBER or "").strip()
        if _is_unset_credential(sid) or _is_unset_credential(tok) or _is_unset_credential(frm):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Twilio OTP provider is not configured",
            )
        return TwilioSMSProvider(sid, tok, frm)

    if provider == "msg91":
        auth_key = (settings.MSG91_AUTH_KEY or settings.SMS_API_KEY or "").strip()
        tpl_id = (settings.MSG91_TEMPLATE_ID or "").strip()
        sender_id = (settings.MSG91_SENDER_ID or "").strip()
        dlt_entity = (settings.DLT_ENTITY_ID or "").strip()
        if _is_unset_credential(auth_key) or _is_unset_credential(tpl_id):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="MSG91 OTP provider is not configured",
            )
        if settings.is_production and (
            _is_unset_credential(dlt_entity) or _is_unset_credential(sender_id)
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="MSG91 requires Indian DLT Entity ID and Sender ID in production",
            )
        return MSG91SMSProvider(auth_key, tpl_id, sender_id or "REISEN", dlt_entity)

    if provider == "fast2sms":
        api_key = (settings.FAST2SMS_API_KEY or settings.SMS_API_KEY or "").strip()
        route = (settings.FAST2SMS_ROUTE or "dlt").strip().lower()
        sender_id = (settings.FAST2SMS_SENDER_ID or "").strip()
        tpl_id = (settings.FAST2SMS_TEMPLATE_ID or "").strip()
        dlt_entity = (settings.DLT_ENTITY_ID or "").strip()
        if _is_unset_credential(api_key):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Fast2SMS OTP provider is not configured",
            )
        if route == "dlt" or settings.is_production:
            if (
                _is_unset_credential(dlt_entity)
                or _is_unset_credential(sender_id)
                or _is_unset_credential(tpl_id)
            ):
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Fast2SMS requires Indian DLT Entity ID, Sender ID, and Template ID in production",
                )
        return Fast2SMSSMSProvider(
            api_key,
            route=route,
            sender_id=sender_id,
            template_id=tpl_id,
            dlt_entity_id=dlt_entity,
        )

    if provider == "fast2sms_whatsapp":
        api_key = (settings.FAST2SMS_API_KEY or settings.SMS_API_KEY or "").strip()
        phone_number_id = (settings.FAST2SMS_WHATSAPP_PHONE_NUMBER_ID or "").strip()
        message_id = (settings.FAST2SMS_WHATSAPP_MESSAGE_ID or "").strip()
        template_name = (settings.FAST2SMS_WHATSAPP_TEMPLATE_NAME or "").strip()
        if (
            _is_unset_credential(api_key)
            or _is_unset_credential(phone_number_id)
            or (_is_unset_credential(message_id) and _is_unset_credential(template_name))
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Fast2SMS WhatsApp OTP provider requires API Key, phone_number_id, and message_id or template_name",
            )
        return Fast2SMSWhatsAppOTPProvider(
            api_key,
            phone_number_id,
            message_id=message_id,
            template_name=template_name,
            language=(settings.FAST2SMS_WHATSAPP_LANGUAGE or "en").strip(),
            api_version=(settings.FAST2SMS_WHATSAPP_API_VERSION or "v26.0").strip(),
            include_button_otp=settings.FAST2SMS_WHATSAPP_INCLUDE_BUTTON_OTP,
        )

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Unsupported OTP provider: {provider}",
    )


# Backward-compatible factory name
get_sms_provider = get_otp_provider


class NotificationOTPService:
    """Provider-independent OTP notification service facade."""

    @staticmethod
    async def send_otp(mobile_number: str, otp: str) -> str:
        provider = get_otp_provider()
        await provider.send_otp(mobile_number, otp)
        return provider.provider_name

    @staticmethod
    def status_summary() -> dict[str, Any]:
        settings = get_settings()
        provider_name = settings.effective_otp_provider
        if provider_name == "disabled":
            return {
                "otp_provider": "disabled",
                "otp_enabled": False,
                "dlt_configured": False,
                "ready": True,
            }
        try:
            provider = get_otp_provider()
            return {
                "otp_provider": provider.provider_name,
                "otp_enabled": True,
                "dlt_configured": _is_dlt_configured_for_provider(provider.provider_name),
                "ready": True,
            }
        except HTTPException:
            return {
                "otp_provider": provider_name,
                "otp_enabled": False,
                "dlt_configured": False,
                "ready": False,
            }
