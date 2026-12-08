import asyncio
import json
import random
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from config import Settings, get_settings
from database import get_db, init_db
from models import Cobro, WebhookLog
from pey_client import PeyAPIError, PeyClient
from realtime import broker
from schemas import (
    CobroResponse,
    CobroStatusResponse,
    ConfigPublicResponse,
    CreateCobroRequest,
    DailySummaryResponse,
    PaymentLinkResponse,
)
from webhook_security import WebhookSignatureError, verify_pey_webhook

BASE_DIR = Path(__file__).resolve().parent


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _refresh_expiration(cobro: Cobro, db: Session) -> bool:
    """Marca como EXPIRADO un cobro pendiente cuya vigencia ya venció."""
    if cobro.status == "PENDIENTE" and cobro.expires_at is not None:
        if _utc_now() >= _as_utc(cobro.expires_at):
            cobro.status = "EXPIRADO"
            db.commit()
            db.refresh(cobro)
            return True
    return False


def _generate_num_ref() -> str:
    """Genera una referencia numérica aleatoria de 7 dígitos compatible con CoDi."""
    return f"{random.randint(1000000, 9999999)}"


def _serialize_status_event(cobro: Cobro) -> dict[str, Any]:
    return {
        "id": cobro.id,
        "codi_qr_id": cobro.codi_qr_id,
        "status": cobro.status,
        "amount": cobro.amount,
        "concept": cobro.concept,
        "num_ref": cobro.num_ref,
        "transaction_id": cobro.transaction_id,
        "date_paid_unix": cobro.date_paid_unix,
        "paid_at": cobro.paid_at.isoformat() if cobro.paid_at else None,
        "expires_at": cobro.expires_at.isoformat() if cobro.expires_at else None,
    }


def get_pey_client(settings: Settings = Depends(get_settings)) -> PeyClient:
    return PeyClient(settings)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="MignaPay · Terminal CoDi® POS",
    description="Terminal Punto de Venta Web con cobros CoDi® en tiempo real vía API productiva de pey.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/", include_in_schema=False)
async def serve_pos():
    index_path = BASE_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Interfaz POS no encontrada.")
    return FileResponse(index_path)


@app.get("/app.js", include_in_schema=False)
async def serve_app_js():
    js_path = BASE_DIR / "app.js"
    if not js_path.exists():
        raise HTTPException(status_code=404, detail="Script POS no encontrado.")
    return FileResponse(js_path, media_type="application/javascript")


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "mignapay", "timestamp": _utc_now().isoformat()}


@app.get("/api/config", response_model=ConfigPublicResponse)
async def get_public_config(settings: Settings = Depends(get_settings)):
    return ConfigPublicResponse(
        merchant_name=settings.merchant_name,
        api_configured=bool(settings.pey_api_key.strip()),
        webhook_configured=bool(settings.pey_webhook_secret.strip()),
    )


@app.post("/api/cobros/crear", response_model=CobroResponse, status_code=status.HTTP_201_CREATED)
async def crear_cobro(
    payload: CreateCobroRequest,
    db: Session = Depends(get_db),
    pey: PeyClient = Depends(get_pey_client),
):
    """Solicita un Mensaje de Cobro CoDi® (QR dinámico) a pey en producción y lo guarda en SQLite."""
    order_id = str(uuid.uuid4())
    num_ref = payload.num_ref or _generate_num_ref()

    try:
        pey_response = await pey.create_codi_qr(
            amount=payload.amount,
            concept=payload.concept,
            expiration=payload.expiration,
            num_ref=num_ref,
            generate_image=payload.generate_image,
            metadata={"orderId": order_id, "source": "mignapay_pos"},
        )
    except PeyAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    codi_qr_id = pey_response.get("id")
    qr_string = pey_response.get("qrString")
    qr_image = pey_response.get("qrImage")

    if not codi_qr_id or not qr_string:
        raise HTTPException(
            status_code=502,
            detail="Respuesta inesperada de pey: faltan los campos 'id' o 'qrString'.",
        )

    now = _utc_now()
    expires_at = (
        now + timedelta(seconds=payload.expiration)
        if payload.expiration > 0
        else None
    )

    cobro = Cobro(
        id=order_id,
        codi_qr_id=codi_qr_id,
        amount=payload.amount,
        concept=payload.concept,
        num_ref=num_ref,
        expiration_seconds=payload.expiration,
        qr_string=qr_string,
        qr_image=qr_image,
        status="PENDIENTE",
        created_at=now,
        expires_at=expires_at,
    )
    db.add(cobro)
    db.commit()
    db.refresh(cobro)
    return cobro


@app.post("/api/cobros/{order_id}/payment-link", response_model=PaymentLinkResponse)
async def crear_link_de_pago(
    order_id: str,
    db: Session = Depends(get_db),
    pey: PeyClient = Depends(get_pey_client),
    settings: Settings = Depends(get_settings),
):
    """Genera un Link de Pago hospedado en pey para compartir por WhatsApp o navegador."""
    cobro = db.get(Cobro, order_id)
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")

    if cobro.payment_link_url and cobro.payment_link_id:
        return PaymentLinkResponse(
            order_id=cobro.id,
            payment_link_id=cobro.payment_link_id,
            payment_link_url=cobro.payment_link_url,
        )

    base_url = settings.base_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(
            status_code=400,
            detail="Para generar Links de Pago, BASE_URL debe ser una URL pública con HTTPS (ej. tu dominio de Render).",
        )

    try:
        link_res = await pey.create_payment_link(
            amount=cobro.amount,
            success_url=f"{base_url}/?payment=success&order={cobro.id}",
            back_url=f"{base_url}/?payment=cancel&order={cobro.id}",
            client_reference_id=cobro.id,
            metadata={"codiQrId": cobro.codi_qr_id, "numRef": cobro.num_ref},
        )
    except PeyAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    cobro.payment_link_id = link_res.get("id")
    cobro.payment_link_url = link_res.get("url")
    db.commit()
    db.refresh(cobro)

    if not cobro.payment_link_id or not cobro.payment_link_url:
        raise HTTPException(status_code=502, detail="pey no devolvió la URL del link de pago.")

    return PaymentLinkResponse(
        order_id=cobro.id,
        payment_link_id=cobro.payment_link_id,
        payment_link_url=cobro.payment_link_url,
    )


@app.post("/api/cobros/{order_id}/sync", response_model=CobroStatusResponse)
async def sincronizar_cobro_con_pey(
    order_id: str,
    db: Session = Depends(get_db),
    pey: PeyClient = Depends(get_pey_client),
):
    """
    Consulta directamente GET /transaction/codi/qr/{codi_qr_id} en pey
    como respaldo de conciliación en caso de retraso de red o webhook.
    """
    cobro = db.get(Cobro, order_id)
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")

    if cobro.status == "PAGADO":
        return CobroStatusResponse(**_serialize_status_event(cobro))

    try:
        tx_data = await pey.get_codi_qr_transactions(cobro.codi_qr_id)
    except PeyAPIError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    transactions = (
        tx_data.get("transactions")
        or tx_data.get("items")
        or tx_data.get("data")
        or []
    )
    if isinstance(transactions, list) and len(transactions) > 0:
        first_tx = transactions[0]
        tx_id = first_tx.get("transactionId") or first_tx.get("id")
        date_paid_unix = first_tx.get("datePaid")
        cobro.status = "PAGADO"
        cobro.transaction_id = tx_id
        if isinstance(date_paid_unix, int):
            cobro.date_paid_unix = date_paid_unix
            cobro.paid_at = datetime.fromtimestamp(date_paid_unix, tz=timezone.utc)
        else:
            cobro.paid_at = _utc_now()
        db.commit()
        db.refresh(cobro)
        await broker.publish(cobro.id, _serialize_status_event(cobro))
    else:
        _refresh_expiration(cobro, db)

    return CobroStatusResponse(**_serialize_status_event(cobro))


@app.get("/api/cobros/resumen", response_model=DailySummaryResponse)
async def obtener_resumen_del_dia(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Devuelve el corte de caja e historial de cobros más recientes."""
    cobros = list(
        db.scalars(select(Cobro).order_by(desc(Cobro.created_at)).limit(100))
    )

    changed = False
    now = _utc_now()
    for cobro in cobros:
        if cobro.status == "PENDIENTE" and cobro.expires_at is not None:
            if now >= _as_utc(cobro.expires_at):
                cobro.status = "EXPIRADO"
                changed = True
    if changed:
        db.commit()

    pagados = [c for c in cobros if c.status == "PAGADO"]
    pendientes = [c for c in cobros if c.status == "PENDIENTE"]
    expirados = [c for c in cobros if c.status == "EXPIRADO"]

    total_recaudado = round(sum(c.amount for c in pagados), 2)
    ticket_promedio = round(total_recaudado / len(pagados), 2) if pagados else 0.0

    return DailySummaryResponse(
        merchant_name=settings.merchant_name,
        total_recaudado=total_recaudado,
        total_pagados=len(pagados),
        total_pendientes=len(pendientes),
        total_expirados=len(expirados),
        ticket_promedio=ticket_promedio,
        cobros=[CobroResponse.model_validate(c) for c in cobros],
    )


@app.get("/api/cobros/{order_id}/status", response_model=CobroStatusResponse)
async def obtener_estado_cobro(order_id: str, db: Session = Depends(get_db)):
    """Endpoint ligero de consulta de estatus (respaldo de sondeo)."""
    cobro = db.get(Cobro, order_id)
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")
    _refresh_expiration(cobro, db)
    return CobroStatusResponse(**_serialize_status_event(cobro))


@app.get("/api/cobros/{order_id}/stream")
async def stream_estado_cobro(
    order_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    """Canal Server-Sent Events (SSE) para confirmación instantánea sin recargar la página."""
    cobro = db.get(Cobro, order_id)
    if not cobro:
        raise HTTPException(status_code=404, detail="Cobro no encontrado.")
    _refresh_expiration(cobro, db)

    initial_snapshot = _serialize_status_event(cobro)

    async def event_generator():
        yield f"event: status\ndata: {json.dumps(initial_snapshot)}\n\n"
        if initial_snapshot["status"] in ("PAGADO", "EXPIRADO"):
            return

        queue = broker.subscribe(order_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_data = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: status\ndata: {json.dumps(event_data)}\n\n"
                    if event_data.get("status") in ("PAGADO", "EXPIRADO"):
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broker.unsubscribe(order_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/webhook/pey")
async def recibir_webhook_pey(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """
    Receptor oficial de webhooks de pey.
    1. Valida la firma Standard Webhooks (`webhook-signature`) usando PEY_WEBHOOK_SECRET.
    2. Registra el evento en bitácora de auditoría.
    3. Procesa `type == "codi.qr.payment_received"`, actualiza la orden a PAGADO
       y emite el evento en tiempo real por SSE.
    """
    raw_body = await request.body()
    headers = dict(request.headers)

    try:
        payload = verify_pey_webhook(
            raw_body=raw_body,
            headers=headers,
            secret=settings.pey_webhook_secret,
        )
    except WebhookSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    event_type = str(payload.get("type", ""))
    codi_qr_id = payload.get("codiQrId")
    transaction_id = payload.get("transactionId")
    num_ref = payload.get("numRef")
    date_paid = payload.get("datePaid")
    api_key_id = payload.get("apiKeyId")

    log_entry = WebhookLog(
        webhook_id=request.headers.get("webhook-id"),
        event_type=event_type or "unknown",
        codi_qr_id=codi_qr_id,
        transaction_id=transaction_id,
        payload_raw=raw_body.decode("utf-8", errors="replace"),
    )
    db.add(log_entry)
    db.commit()

    if event_type != "codi.qr.payment_received":
        return {"received": True, "processed": False, "reason": f"Evento ignorado: {event_type}"}

    cobro = None
    if codi_qr_id:
        cobro = db.scalar(select(Cobro).where(Cobro.codi_qr_id == codi_qr_id))
    if cobro is None and num_ref:
        cobro = db.scalar(
            select(Cobro)
            .where(Cobro.num_ref == str(num_ref))
            .order_by(desc(Cobro.created_at))
        )

    if cobro is None:
        return {
            "received": True,
            "processed": False,
            "reason": "Orden no encontrada en la base local.",
        }

    # Idempotencia: si ya está pagada con la misma transacción, responder 200 sin duplicar
    if cobro.status == "PAGADO" and cobro.transaction_id == transaction_id:
        return {"received": True, "processed": True, "idempotent": True, "order_id": cobro.id}

    cobro.status = "PAGADO"
    cobro.transaction_id = transaction_id
    cobro.api_key_id = api_key_id
    if isinstance(date_paid, int):
        cobro.date_paid_unix = date_paid
        cobro.paid_at = datetime.fromtimestamp(date_paid, tz=timezone.utc)
    else:
        cobro.paid_at = _utc_now()

    db.commit()
    db.refresh(cobro)

    await broker.publish(cobro.id, _serialize_status_event(cobro))

    return {
        "received": True,
        "processed": True,
        "order_id": cobro.id,
        "transaction_id": cobro.transaction_id,
        "status": cobro.status,
    }
