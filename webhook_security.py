from typing import Any
from standardwebhooks.webhooks import Webhook, WebhookVerificationError


class WebhookSignatureError(Exception):
    """Error lanzado cuando la firma Standard Webhooks no es válida."""


def verify_pey_webhook(raw_body: bytes, headers: dict[str, str], secret: str) -> dict[str, Any]:
    """
    Valida la firma criptográfica Standard Webhooks enviada por pey
    usando la librería oficial `standardwebhooks`.

    Encabezados requeridos por el estándar:
    - webhook-id
    - webhook-timestamp
    - webhook-signature
    """
    if not secret or not secret.strip():
        raise WebhookSignatureError(
            "PEY_WEBHOOK_SECRET no está configurado en el servidor."
        )

    normalized_headers = {k.lower(): v for k, v in headers.items()}

    if "webhook-signature" not in normalized_headers:
        raise WebhookSignatureError("Falta el encabezado obligatorio 'webhook-signature'.")

    try:
        wh = Webhook(secret.strip())
        payload = wh.verify(raw_body, normalized_headers)
        if not isinstance(payload, dict):
            raise WebhookSignatureError("El payload del webhook no es un objeto JSON válido.")
        return payload
    except WebhookVerificationError as exc:
        raise WebhookSignatureError(f"Firma de webhook inválida: {exc}") from exc
    except Exception as exc:
        raise WebhookSignatureError(f"No se pudo verificar el webhook: {exc}") from exc
