from typing import Any
import httpx

from config import Settings


class PeyAPIError(Exception):
    """Error controlado al comunicarse con la API productiva de pey."""

    def __init__(self, message: str, status_code: int = 502, error_type: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_type = error_type


class PeyClient:
    """Cliente HTTP asíncrono para la API productiva de pey (https://api.pey.mx)."""

    def __init__(self, settings: Settings) -> None:
        self.base_url = settings.pey_api_url.rstrip("/")
        self.api_key = settings.pey_api_key.strip()
        self.bank_account_id = settings.pey_bank_account_id.strip()

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise PeyAPIError(
                "PEY_API_KEY no está configurada. Agrega tu clave de producción en el archivo .env.",
                status_code=503,
                error_type="MISSING_API_KEY",
            )
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _handle_error(self, response: httpx.Response) -> None:
        try:
            data = response.json()
            err = data.get("error", {}) if isinstance(data, dict) else {}
            message = err.get("message") or data.get("message") or response.text
            error_type = err.get("type")
        except Exception:
            message = response.text or f"HTTP {response.status_code}"
            error_type = None

        raise PeyAPIError(
            message=f"Error de pey ({response.status_code}): {message}",
            status_code=response.status_code if 400 <= response.status_code < 500 else 502,
            error_type=error_type,
        )

    async def create_codi_qr(
        self,
        *,
        amount: float,
        concept: str,
        expiration: int,
        num_ref: str,
        generate_image: bool = False,
        metadata: dict[str, str | int | float | bool | None] | None = None,
    ) -> dict[str, Any]:
        """
        POST https://api.pey.mx/codi/qr
        Retorna: {"id": "...", "qrString": "...", "qrImage": "...|null"}
        """
        payload: dict[str, Any] = {
            "amount": amount,
            "concept": concept,
            "expiration": expiration,
            "numRef": num_ref,
            "generateImage": generate_image,
        }
        if self.bank_account_id:
            payload["bankAccountId"] = self.bank_account_id
        if metadata:
            payload["metadata"] = metadata

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/codi/qr",
                    headers=self._headers(),
                    json=payload,
                )
            except httpx.RequestError as exc:
                raise PeyAPIError(
                    f"No se pudo conectar con api.pey.mx: {exc}",
                    status_code=502,
                    error_type="NETWORK_ERROR",
                ) from exc

        if response.status_code not in (200, 201):
            self._handle_error(response)

        return response.json()

    async def create_payment_link(
        self,
        *,
        amount: float,
        success_url: str,
        back_url: str,
        client_reference_id: str,
        metadata: dict[str, str | int | float | bool | None] | None = None,
    ) -> dict[str, Any]:
        """
        POST https://api.pey.mx/payment-link/create
        Retorna: {"id": "...", "url": "https://app.pey.mx/payment-link/..."}
        """
        payload: dict[str, Any] = {
            "amount": amount,
            "successUrl": success_url,
            "backUrl": back_url,
            "hasTip": False,
            "clientReferenceId": client_reference_id,
            "isMultiplePayments": False,
        }
        if metadata:
            payload["metadata"] = metadata

        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/payment-link/create",
                    headers=self._headers(),
                    json=payload,
                )
            except httpx.RequestError as exc:
                raise PeyAPIError(
                    f"No se pudo conectar con api.pey.mx: {exc}",
                    status_code=502,
                    error_type="NETWORK_ERROR",
                ) from exc

        if response.status_code not in (200, 201):
            self._handle_error(response)

        return response.json()

    async def get_codi_qr_transactions(self, codi_qr_id: str) -> dict[str, Any]:
        """
        GET https://api.pey.mx/transaction/codi/qr/{id}
        Consulta transacciones pagadas asociadas a un QR CoDi como respaldo de conciliación.
        """
        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/transaction/codi/qr/{codi_qr_id}",
                    headers=self._headers(),
                )
            except httpx.RequestError as exc:
                raise PeyAPIError(
                    f"No se pudo consultar la transacción en api.pey.mx: {exc}",
                    status_code=502,
                    error_type="NETWORK_ERROR",
                ) from exc

        if response.status_code != 200:
            self._handle_error(response)

        return response.json()
