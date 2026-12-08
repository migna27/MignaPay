from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Cobro(Base):
    """Registro de órdenes de cobro CoDi® generadas en MignaPay."""

    __tablename__ = "cobros"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, index=True)
    codi_qr_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    concept: Mapped[str] = mapped_column(String(40), nullable=False)
    num_ref: Mapped[str] = mapped_column(String(7), index=True, nullable=False)
    expiration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=600)

    qr_string: Mapped[str] = mapped_column(Text, nullable=False)
    qr_image: Mapped[str | None] = mapped_column(Text, nullable=True)

    payment_link_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payment_link_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Estados: PENDIENTE | PAGADO | EXPIRADO
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDIENTE", index=True)

    # Datos de liquidación bancaria recibidos vía webhook o sincronización
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    api_key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    date_paid_unix: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookLog(Base):
    """Bitácora de auditoría de eventos webhook recibidos desde pey."""

    __tablename__ = "webhook_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    webhook_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    codi_qr_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    transaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_raw: Mapped[str] = mapped_column(Text, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
