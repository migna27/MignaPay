import re
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateCobroRequest(BaseModel):
    """Solicitud para generar un Mensaje de Cobro CoDi® vía pey."""

    amount: float = Field(..., ge=0.01, le=500000.0, description="Monto en MXN (pesos mexicanos).")
    concept: str = Field(..., min_length=1, max_length=40, description="Concepto del cobro (máx. 40 caracteres).")
    num_ref: str | None = Field(
        default=None,
        description="Referencia numérica opcional de 1 a 7 dígitos (si se omite, se genera automáticamente).",
    )
    expiration: int = Field(
        default=600,
        description="Vigencia en segundos: 0 (sin expiración) o >= 360 segundos (mínimo 6 minutos según pey).",
    )
    generate_image: bool = Field(
        default=False,
        description="Si es True, solicita a pey la imagen PNG base64 del QR además de qrString.",
    )

    @field_validator("amount")
    @classmethod
    def round_amount(cls, value: float) -> float:
        return round(value, 2)

    @field_validator("concept")
    @classmethod
    def clean_concept(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El concepto no puede estar vacío.")
        return cleaned[:40]

    @field_validator("num_ref")
    @classmethod
    def validate_num_ref(cls, value: str | None) -> str | None:
        if value is None or value.strip() == "":
            return None
        cleaned = value.strip()
        if not re.fullmatch(r"[0-9]{1,7}", cleaned):
            raise ValueError("La referencia numérica (numRef) debe contener entre 1 y 7 dígitos.")
        return cleaned

    @field_validator("expiration")
    @classmethod
    def validate_expiration(cls, value: int) -> int:
        if value != 0 and value < 360:
            raise ValueError("La expiración debe ser 0 (sin expiración) o mínimo 360 segundos (6 minutos).")
        return value


class CobroResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    codi_qr_id: str
    amount: float
    concept: str
    num_ref: str
    expiration_seconds: int
    qr_string: str
    qr_image: str | None = None
    payment_link_id: str | None = None
    payment_link_url: str | None = None
    status: Literal["PENDIENTE", "PAGADO", "EXPIRADO"]
    transaction_id: str | None = None
    date_paid_unix: int | None = None
    created_at: datetime
    expires_at: datetime | None = None
    paid_at: datetime | None = None


class CobroStatusResponse(BaseModel):
    id: str
    codi_qr_id: str
    status: Literal["PENDIENTE", "PAGADO", "EXPIRADO"]
    amount: float
    concept: str
    num_ref: str
    transaction_id: str | None = None
    date_paid_unix: int | None = None
    paid_at: datetime | None = None
    expires_at: datetime | None = None


class DailySummaryResponse(BaseModel):
    merchant_name: str
    total_recaudado: float
    total_pagados: int
    total_pendientes: int
    total_expirados: int
    ticket_promedio: float
    cobros: list[CobroResponse]


class PaymentLinkResponse(BaseModel):
    order_id: str
    payment_link_id: str
    payment_link_url: str


class ConfigPublicResponse(BaseModel):
    merchant_name: str
    api_configured: bool
    webhook_configured: bool
    environment: str = "Producción · api.pey.mx"
