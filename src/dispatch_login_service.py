from __future__ import annotations

import os
from dataclasses import asdict
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from field_service_login import (
    FieldLoginService,
    InfraiError,
    InfraiSmsGateway,
    WorkOrder,
)


class SendCodeRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    request_id: str = Field(min_length=8, max_length=100)


class VerifyLoginRequest(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    code: str = Field(min_length=4, max_length=10)
    technician_id: str
    work_order_id: str
    request_id: str = Field(min_length=8, max_length=100)


def build_service() -> FieldLoginService:
    orders = {
        "WO-1042": WorkOrder(
            work_order_id="WO-1042",
            technician_id="tech-7",
            dispatch_status="en_route",
            photo_urls=["https://photos.example/WO-1042/site.jpg"],
            follow_up="Confirm replacement valve serial number on arrival.",
        )
    }
    return FieldLoginService(InfraiSmsGateway(), orders)


app = FastAPI(title="Field-service SMS login")


def service() -> FieldLoginService:
    return build_service()


@app.post("/login/code")
def send_code(body: SendCodeRequest) -> dict[str, Any]:
    try:
        result = service().begin(body.phone, body.request_id)
        return {"sent": True, "result": result}
    except InfraiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@app.post("/login/verify")
def verify_login(body: VerifyLoginRequest) -> dict[str, Any]:
    try:
        order = service().verify_and_open(
            body.phone,
            body.code,
            body.technician_id,
            body.work_order_id,
            body.request_id,
        )
        return {"authenticated": True, "work_order": asdict(order)}
    except InfraiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except (KeyError, PermissionError) as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


if __name__ == "__main__":
    import uvicorn

    if not os.environ.get("INFRAI_API_KEY"):
        raise SystemExit("Set INFRAI_API_KEY before starting the service")
    uvicorn.run(app, host="127.0.0.1", port=8000)
