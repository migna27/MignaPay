import base64
import json
import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from standardwebhooks.webhooks import Webhook

# Configurar entorno de prueba aislado antes de importar la app
TEST_SECRET = "whsec_" + base64.b64encode(b"mignapay-test-webhook-secret-32b").decode("utf-8")
os.environ["DATABASE_URL"] = "sqlite:///./test_mignapay.db"
os.environ["PEY_API_KEY"] = "sk_live_test_key"
os.environ["PEY_WEBHOOK_SECRET"] = TEST_SECRET
os.environ["BASE_URL"] = "https://mignapay.onrender.com"

from config import get_settings  # noqa: E402
from database import Base, engine  # noqa: E402
from main import app, get_pey_client  # noqa: E402


class FakePeyClient:
    async def create_codi_qr(self, *, amount, concept, expiration, num_ref, generate_image=False, metadata=None):
        return {
            "id": f"IDC{num_ref}",
            "qrString": json.dumps({"TYP": 1, "v": "01", "ic": 0, "IDC": f"IDC{num_ref}"}),
            "qrImage": None,
        }

    async def create_payment_link(self, *, amount, success_url, back_url, client_reference_id, metadata=None):
        return {
            "id": "01HXYZLINK1234567890",
            "url": "https://app.pey.mx/payment-link/01HXYZLINK1234567890",
        }

    async def get_codi_qr_transactions(self, codi_qr_id):
        return {"transactions": []}


@pytest.fixture(autouse=True)
def setup_test_db():
    get_settings.cache_clear()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_pey_client] = lambda: FakePeyClient()
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_full_codi_payment_and_standard_webhook_flow():
    with TestClient(app) as client:
        # 1. Interfaz web y healthcheck
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 200

        # 2. Validación de expiración mínima (pey requiere 0 o >= 360)
        bad_exp = client.post(
            "/api/cobros/crear",
            json={"amount": 10.0, "concept": "Prueba", "expiration": 120},
        )
        assert bad_exp.status_code == 422

        # 3. Crear cobro CoDi válido
        create_res = client.post(
            "/api/cobros/crear",
            json={
                "amount": 150.50,
                "concept": "Pedido #12345",
                "num_ref": "12345",
                "expiration": 600,
            },
        )
        assert create_res.status_code == 201
        order = create_res.json()
        assert order["status"] == "PENDIENTE"
        assert order["codi_qr_id"] == "IDC12345"

        # 4. Generar Link de Pago opcional
        link_res = client.post(f"/api/cobros/{order['id']}/payment-link")
        assert link_res.status_code == 200
        assert link_res.json()["payment_link_url"].startswith("https://app.pey.mx/payment-link/")

        # 5. Webhook con firma inválida debe ser rechazado (401)
        bad_wh = client.post(
            "/webhook/pey",
            content=b'{"type":"codi.qr.payment_received"}',
            headers={
                "webhook-id": "msg_invalid",
                "webhook-timestamp": str(int(datetime.now(timezone.utc).timestamp())),
                "webhook-signature": "v1,invalidsignature",
            },
        )
        assert bad_wh.status_code == 401

        # 6. Webhook firmado correctamente con Standard Webhooks
        wh_payload = {
            "amount": 150.50,
            "apiKeyId": "01M3QMMR6X9CBVDY1SF3G8QBJW",
            "codiQrId": "IDC12345",
            "concept": "Pedido #12345",
            "datePaid": int(datetime.now(timezone.utc).timestamp()),
            "numRef": "12345",
            "transactionId": "01HXYZTXN1234567890RSTUVWX",
            "type": "codi.qr.payment_received",
        }
        raw_payload = json.dumps(wh_payload)
        wh_id = "msg_test_001"
        now = datetime.now(timezone.utc)
        signature = Webhook(TEST_SECRET).sign(wh_id, now, raw_payload)

        ok_wh = client.post(
            "/webhook/pey",
            content=raw_payload.encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "webhook-id": wh_id,
                "webhook-timestamp": str(int(now.timestamp())),
                "webhook-signature": signature,
            },
        )
        assert ok_wh.status_code == 200
        assert ok_wh.json()["processed"] is True
        assert ok_wh.json()["status"] == "PAGADO"

        # 7. Verificar estatus actualizado y corte de caja
        status_res = client.get(f"/api/cobros/{order['id']}/status")
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "PAGADO"
        assert status_res.json()["transaction_id"] == "01HXYZTXN1234567890RSTUVWX"

        resumen = client.get("/api/cobros/resumen").json()
        assert resumen["total_pagados"] == 1
        assert resumen["total_recaudado"] == 150.50
