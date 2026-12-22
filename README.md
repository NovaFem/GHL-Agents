# Backend de agentes (GHL)

FastAPI + LangGraph. Sirve los agentes de **una empresa** por contenedor (`family_aims` o `babynova`): recibe los mensajes por webhook de GoHighLevel o por `/chat`, ejecuta el flujo del agente y llama a sus herramientas.

## Estructura

```
src/agent_backend/     aplicación, canal GHL, herramientas genéricas, proveedores de modelo
src/agent_runtime/     motor que ejecuta el grafo (código compartido, no se edita aquí)
companies/<empresa>/
├── env.example        plantilla de variables, comentada (copiar a .env)
├── docker-compose.yml
└── bundles/
    ├── <agente>/      graph.json, assets.json, knowledge.md (generados) y agent.yaml (a mano)
    └── _tools/        herramientas de la empresa
scripts/               pruebas manuales
tests/
```

## Levantar en local

Con Docker (Family Aims usa el puerto 8011 y BabyNova el 8012):

```bash
cd companies/babynova
cp env.example .env              # completar las variables
docker compose up -d --build
curl http://localhost:8012/health
```

`/health` lista los agentes montados. Si cambia el `.env`, usar `docker compose up -d --force-recreate` (`restart` no lo relee).

## Configuración

Cada variable está explicada en `companies/<empresa>/env.example`. Lo mínimo:

- **Modelo:** `LLM_PROVIDERS` y, para cada proveedor listado, su `*_API_KEY` y `*_MODEL`. Sin esto el servicio no arranca.
- **Seguridad:** `ADMIN_TOKEN` (reset y reload), `API_TOKEN` (chat y herramientas), `WEBHOOK_TOKEN` (webhooks). Sin valor, quedan abiertos.
- **GHL:** `GHL_TOKEN` y `GHL_LOCATION_ID`.
- **Persistencia:** `DATABASE_URL`. Sin ella se usa un `sessions.db` local, que en Render se pierde en cada despliegue.
- **Lista blanca de teléfonos:** con `*_DEV_ENFORCE_PHONE_WHITELIST=true` y la lista vacía, el agente ignora a todos.
- **Calendarios:** `<BN|FA>_<VARIABLE>_<CLAVE>` (por ejemplo `BN_GHL_CALENDAR_ID_FT`). En BabyNova toda llamada de agenda exige `calendar_type`.

## Rutas

| Ruta | Uso |
|---|---|
| `GET /health` | Estado y agentes montados |
| `POST /agents/<empresa>/<path>` | Webhook de GHL (`path` está en `agent.yaml`), con `X-Webhook-Token` |
| `POST /agents/<empresa>/tools/<herramienta>` | Herramientas de la empresa, con `X-API-Key` |
| `POST /builtin-tools/...` | Herramientas genéricas, con `X-API-Key` |
| `POST /agents/<agente>/chat` | Conversación directa (voz y pruebas) |
| `POST /agents/<agente>/reset` · `/admin/reload` | Reiniciar sesión · recargar el flujo, con `Authorization: Bearer` |
| `GET /docs` | OpenAPI |

## Probar

```powershell
.venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
.venv/Scripts/python.exe scripts/playground.py --company babynova --open
```

El playground (y su versión de terminal, `scripts/agent_chat_tui.py`) usa **servicios reales** según el `.env`: etiqueta contactos y agenda o cancela citas de verdad. Sin `contact_id` las llamadas que lo necesitan se omiten (salen como `HTTP - SKIP`); las que fallan salen como `HTTP - FAIL`.

Otros: `scripts/send_request.py` (llamar una herramienta) y `scripts/dev_tunnel.py` (exponer el backend a GHL con ngrok).

## Desplegar (Render)

`render.yaml` define un servicio por empresa. `autoDeploy` está apagado: después del push a `main` hay que hacer **Manual Deploy**. Pasos de alta: `DEPLOY_BABYNOVA_RENDER.md` y `DEPLOY_FAMILY_AIMS_RENDER.md`.

Una sola instancia por servicio: el agrupado de mensajes vive en memoria.

## Cambios frecuentes

| Cambio | Qué hacer |
|---|---|
| Flujo o textos de un agente | Actualizar `graph.json`, `assets.json` (y `knowledge.md`), probar y desplegar |
| Seguimientos, cierre, webhook | `agent.yaml` del agente |
| Herramienta nueva | Endpoint en `bundles/_tools/<plugin>/api/v1/endpoints/`, registrarlo en `api/v1/router.py`, con su prueba |
| Agente nuevo | Carpeta en `bundles/`, `ghl.path` en su `agent.yaml`, reiniciar y apuntar el webhook en GHL |
| Empresa nueva | Copiar `companies/_template` y añadir el servicio en `render.yaml` |
| Idioma nuevo | `python scripts/add_language.py <código> <Nombre> --env-file companies/<empresa>/.env` |

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| El servicio no arranca | Falta `LLM_PROVIDERS`, o la llave o el modelo de un proveedor |
| Falta un agente en `/health` | Faltan sus artefactos o su `agent.yaml` es inválido; revisar el log |
| El webhook responde y el agente no contesta | Lista blanca, payload sin `contact_id`/`location_id`, o contacto con tag `no ia` |
| 401 en webhook o herramientas | Falta `X-Webhook-Token` o `X-API-Key` |
| No salen seguimientos ni cierres | No hay Postgres, o la conversación ya terminó |

Más: `TESTING.md` (estándares de prueba), `CLAUDE.md` (políticas de desarrollo), `SPEC.md` (especificación).
