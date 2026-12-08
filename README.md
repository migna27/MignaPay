# MignaPay · Terminal Punto de Venta CoDi® (Hackatón México 2026)

Terminal Punto de Venta Web (Web POS) de estética bancaria/pasarela de pago para cobrar en mostrador mediante **CoDi® (Banco de México)** en tiempo real a través de la **API productiva de pey**, con **0% de comisión transaccional** y liquidación SPEI inmediata.

## Arquitectura y Características

- **Backend (FastAPI + Python):**
  - Integración directa con `https://api.pey.mx/codi/qr` (`POST /api/cobros/crear`) respetando validaciones oficiales de pey (`concept <= 40`, `numRef` de 1 a 7 dígitos, `expiration == 0` o `>= 360` segundos).
  - Generación bajo demanda de **Links de Pago** (`POST /api/cobros/{order_id}/payment-link` → `/payment-link/create`).
  - Respaldo de conciliación directa (`POST /api/cobros/{order_id}/sync` → `GET /transaction/codi/qr/:id`).
  - Receptor seguro `POST /webhook/pey` con verificación criptográfica **Standard Webhooks** (`standardwebhooks`) y bitácora de auditoría en SQLite.
  - Sincronización en tiempo real mediante **Server-Sent Events (SSE)** (`GET /api/cobros/{order_id}/stream`) con respaldo automático de sondeo (`GET /api/cobros/{order_id}/status`).
- **Frontend (HTML5 + Tailwind CSS + JavaScript):**
  - Diseño limpio estilo banca digital / pasarela de pago (montos tabulares MXN, teclado numérico táctil, modal de pasarela QR con cuenta regresiva).
  - Transición instantánea al confirmarse el pago (sin recargar la página), tono opcional de confirmación bancaria y **Comprobante Digital imprimible**.
  - **Corte de Caja y Movimientos** en vivo con métricas del día y filtros por estado.

## Estructura del Repositorio

```text
mignapay/
├── main.py                # Servidor FastAPI, endpoints POS, SSE y receptor /webhook/pey
├── config.py              # Carga de variables de entorno (.env)
├── database.py            # Motor y sesiones SQLAlchemy (SQLite / PostgreSQL)
├── models.py              # Modelos ORM: Cobro y WebhookLog
├── schemas.py             # Esquemas Pydantic v2 con validaciones de pey
├── pey_client.py          # Cliente HTTP asíncrono (httpx) para api.pey.mx
├── webhook_security.py    # Verificación criptográfica Standard Webhooks
├── realtime.py            # Broker SSE en memoria para notificaciones en vivo
├── static/
│   ├── index.html         # Interfaz POS estilo banca / pasarela de pago
│   └── app.js             # Lógica de terminal, QR CoDi, SSE, audio y comprobante
├── tests/
│   └── test_mignapay.py   # Pruebas automatizadas end-to-end
├── requirements.txt       # Dependencias exactas de Python
├── .env.example           # Plantilla de variables de entorno
├── Dockerfile             # Contenedor listo para producción
└── render.yaml            # Despliegue directo en Render
```

## 1. Instalación y Ejecución Local

```bash
# 1. Crear entorno virtual e instalar dependencias
python3 -m venv .venv
source .venv/bin/activate  # En Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Configurar variables de entorno
cp .env.example .env
# Edita .env y coloca tu PEY_API_KEY (sk_live_...) y PEY_WEBHOOK_SECRET (whsec_...)

# 3. Levantar el servidor (crea mignapay.db automáticamente al iniciar)
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Abre `http://localhost:8000` en tu navegador.

### Exponer tu servidor local a Internet para pruebas de Webhook

pey requiere una URL **HTTPS pública** para entregar webhooks:

- **Con Cloudflare Tunnel (sin cuenta requerida):**
  ```bash
  cloudflared tunnel --url http://localhost:8000
  ```
- **Con ngrok:**
  ```bash
  ngrok http 8000
  ```

Copia la URL `https://...` generada, agrégale `/webhook/pey` y regístrala en [portal.pey.mx/developer](https://portal.pey.mx/developer).

## 2. Despliegue en Producción en Render (Recomendado)

1. Sube esta carpeta a un repositorio en **GitHub** (el `.gitignore` protege tu `.env` y base local).
2. En [Render](https://render.com), crea un nuevo **Web Service** conectado a tu repositorio (o importa directamente `render.yaml`) con nombre **`mignapay`**.
3. Configura en **Environment Variables**:
   - `PEY_API_URL` = `https://api.pey.mx`
   - `PEY_API_KEY` = tu clave `sk_live_...`
   - `PEY_WEBHOOK_SECRET` = tu secreto `whsec_...`
   - `BASE_URL` = `https://mignapay.onrender.com` *(o la URL final que asigne Render)*
   - `MERCHANT_NAME` = `MignaPay`
4. En [portal.pey.mx/developer](https://portal.pey.mx/developer), registra el webhook apuntando a:
   `https://mignapay.onrender.com/webhook/pey`

## 3. Pruebas Automatizadas

```bash
pytest -v
```
