from typing import Any

import pytest

from field_service_login import FieldLoginService, WorkOrder


class RecordingOtp:
    def __init__(self) -> None:
        self.verified: list[tuple[str, str, str]] = []

    def send_code(self, phone: str, request_id: str) -> dict[str, Any]:
        return {"accepted": True}

    def verify_code(self, phone: str, code: str, request_id: str) -> dict[str, Any]:
        self.verified.append((phone, code, request_id))
        return {"verified": True}


def test_verified_assignee_can_open_dispatch_context() -> None:
    otp = RecordingOtp()
    order = WorkOrder(
        "WO-1042",
        "tech-7",
        "en_route",
        ["https://photos.example/WO-1042/site.jpg"],
        "Confirm valve serial number.",
    )
    login = FieldLoginService(otp, {order.work_order_id: order})

    opened = login.verify_and_open(
        "+15551234567", "731204", "tech-7", "WO-1042", "verify-WO-1042-tech-7"
    )

    assert opened.dispatch_status == "en_route"
    assert opened.photo_urls == ["https://photos.example/WO-1042/site.jpg"]
    assert otp.verified == [
        ("+15551234567", "731204", "verify-WO-1042-tech-7")
    ]


def test_verified_non_assignee_cannot_open_work_order() -> None:
    order = WorkOrder("WO-1042", "tech-7", "en_route", [], "Check in with dispatch.")
    login = FieldLoginService(RecordingOtp(), {order.work_order_id: order})

    with pytest.raises(PermissionError):
        login.verify_and_open(
            "+15551234567",
            "731204",
            "tech-9",
            "WO-1042",
            "verify-WO-1042-tech-9",
        )
