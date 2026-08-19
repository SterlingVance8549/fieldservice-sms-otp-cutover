from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    import httpx

BASE_URL = "https://api.infrai.cc"


@dataclass(frozen=True)
class InfraiError(Exception):
    code: str
    detail: dict[str, Any]
    status_code: int

    def __str__(self) -> str:
        return f"{self.code}: {self.detail.get('message', 'request rejected')}"


class InfraiSmsGateway:
    """The two Infrai calls needed by field-service login."""

    def __init__(
        self,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_attempts: int = 3,
    ) -> None:
        import httpx

        key = api_key or os.environ.get("INFRAI_API_KEY", "")
        if not key:
            raise RuntimeError("INFRAI_API_KEY is required")
        self._key = key
        self._client = httpx.Client(
            base_url=BASE_URL, transport=transport, timeout=10.0
        )
        self._sleep = sleep
        self._max_attempts = max_attempts

    def send_code(self, phone: str, request_id: str) -> dict[str, Any]:
        return self._post("/v1/sms/otp", {"to": phone}, request_id)

    def verify_code(self, phone: str, code: str, request_id: str) -> dict[str, Any]:
        return self._post(
            "/v1/sms/verify", {"to": phone, "code": code}, request_id
        )

    def _post(
        self, path: str, body: dict[str, Any], request_id: str
    ) -> dict[str, Any]:
        for attempt in range(self._max_attempts):
            response = self._client.request(
                method="POST",
                url=path,
                headers={
                    "Authorization": f"Bearer {self._key}",
                    "Idempotency-Key": request_id,
                },
                json=body,
            )
            try:
                envelope = response.json()
            except ValueError as exc:
                raise InfraiError(
                    "INVALID_RESPONSE", {"message": "Response was not JSON"}, 502
                ) from exc

            if envelope.get("ok"):
                return envelope.get("data") or {}
            if response.status_code == 429 and attempt + 1 < self._max_attempts:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else float(2**attempt)
                self._sleep(delay)
                continue

            error = envelope.get("error") or {"message": "Request rejected"}
            raise InfraiError(
                str(error.get("code", "REQUEST_REJECTED")),
                error,
                response.status_code,
            )

        raise RuntimeError("request attempts exhausted")


@dataclass(frozen=True)
class WorkOrder:
    work_order_id: str
    technician_id: str
    dispatch_status: str
    photo_urls: list[str]
    follow_up: str


class FieldLoginService:
    def __init__(self, otp: Any, work_orders: dict[str, WorkOrder]) -> None:
        self._otp = otp
        self._work_orders = work_orders

    def begin(self, phone: str, request_id: str) -> dict[str, Any]:
        return self._otp.send_code(phone, request_id)

    def verify_and_open(
        self,
        phone: str,
        code: str,
        technician_id: str,
        work_order_id: str,
        request_id: str,
    ) -> WorkOrder:
        self._otp.verify_code(phone, code, request_id)
        order = self._work_orders[work_order_id]
        if order.technician_id != technician_id:
            raise PermissionError("work order is assigned to another technician")
        return order
