# OpenCode, NVIDIA y todos tus modelos

Deskraken puede usar **las mismas credenciales y el mismo catálogo de modelos que ya tienes en
OpenCode**, sin volver a pegarlas y sin copiarlas a su configuración. También añade los
proveedores NVIDIA, xAI, Google y OpenCode Zen como proveedores normales de Deskraken.

## Qué hace

- Lee las credenciales activas con `opencode auth export`.
- Detecta los proveedores: `deepseek`, `google`, `groq`, `nvidia`, `opencode` y `xai`.
- Obtiene el catálogo real con `opencode models` (63 modelos en este workspace) y lo enriquece
  con precio, contexto, soporte de herramientas y URL base desde `models.opencode.ai`.
- Guarda el catálogo en `~/.deskraken/opencode-models.json` (permisos `600`, **sin claves**).
- Usa las claves **en memoria**. Nunca se escriben en `~/.deskraken/config.json` ni se imprimen.
- Si el proveedor actual no tiene clave, elige automáticamente uno disponible de OpenCode
  (prioridad: `nvidia`, `google`, `opencode`, `deepseek`, `xai`, `groq`).

## Requisitos

```bash
opencode --version
opencode auth list          # debe mostrar tus integraciones
opencode models             # debe listar proveedor/modelo
```

Si falta alguna credencial:

```bash
opencode auth login
```

Deskraken busca el binario en `PATH`. Puedes forzar otra ruta:

```bash
export OPENCODE_BIN=/ruta/a/opencode
```

## Precedencia de claves

Para cada proveedor, Deskraken usa la primera clave que encuentre:

1. Variable de entorno del proveedor (`NVIDIA_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`,
   `GROQ_API_KEY`, `XAI_API_KEY`, `OPENCODE_API_KEY`, …).
2. Clave guardada con `/key` en `~/.deskraken/config.json`.
3. Credencial activa de OpenCode.

Puedes ver el origen con `/config` (campo **Clave**) o en la línea de estado (`key:opencode`,
`key:env:...`).

## Proveedores añadidos

| Proveedor | Base URL | Variable | Modelo por defecto |
|---|---|---|---|
| `nvidia` | `https://integrate.api.nvidia.com/v1` | `NVIDIA_API_KEY` | `nvidia/nemotron-3.5-lightning-30b-a3b` |
| `google` | `https://generativelanguage.googleapis.com/v1beta/openai` | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | `gemini-3.5-flash-lite` |
| `xai` | `https://api.x.ai/v1` | `XAI_API_KEY` | `grok-4.7` |
| `opencode` | `https://opencode.ai/inference/openai/v1` | `OPENCODE_API_KEY` | `deepseek-v4.1-flash-free` |
| `deepseek` | `https://api.deepseek.com/v1` | `DEEPSEEK_API_KEY` | `deepseek-v4-pro` |
| `groq` | `https://api.groq.com/openai/v1` | `GROQ_API_KEY` | `openai/gpt-oss-120b` |

`gemini` sigue existiendo como alias de `google`. Todos hablan el protocolo OpenAI
(`/chat/completions`), así que usan el mismo cliente de Deskraken.

## Comandos

```text
/import                 Lee claves y modelos de OpenCode y refresca el catálogo
/opencode               Estado: credenciales, modelos por proveedor y base URLs
/opencode refresh       Igual que /import
/opencode probe         Prueba GET /models de cada credencial (no muestra secretos)

/provider nvidia        Cambia de proveedor
/models free            Modelos gratuitos del proveedor actual
/models paid            Modelos de pago
/models tools           Modelos con soporte de herramientas
/models gemini          Filtra por texto
/model gemini-3.6-flash Elige un modelo
```

### Menú `/` mientras escribes

El REPL usa `prompt_toolkit` con completado en vivo:

1. Escribe `/` y aparece el menú de comandos con su descripción.
2. Sigue escribiendo (`/mo`, `/prov`, `/agent cib`, …) y la lista se filtra.
3. Muévete con las flechas y acepta con `Tab` o `Enter`.
4. En los argumentos también hay completado:
   - `/agent ` → agentes y su descripción.
   - `/provider ` → proveedores, estado de la clave y descripción.
   - `/model ` → modelos del proveedor con precio, `gratis`, `tools` y contexto.
   - `/models ` → filtros (`free`, `paid`, `tools`) y proveedores.
   - `/theme ` y `/viz ` → temas y animaciones.

## Verificación en este workspace

Estas pruebas se hicieron con las credenciales reales del entorno:

| Proveedor | `GET /models` | Uso real |
|---|---|---|
| NVIDIA | `200` (33 modelos) | `nvidia/nemotron-3.5-lightning-30b-a3b` respondió correctamente |
| Google | `200` (70 modelos) | clave válida; usa los modelos vigentes (`gemini-3.5-flash-lite`, `gemini-3.6-flash`) |
| OpenCode | `200` (94 modelos) | la cuota gratuita estaba agotada (`429 FreeUsageLimitError`) |
| DeepSeek | `200` (2 modelos) | sin saldo (`402 Insufficient Balance`) |
| xAI | `403` | la cuenta no tiene créditos/licencias |
| Groq | `401` | la clave exportada no es válida |

`HTTP 200` en `/models` sólo significa que la clave se acepta. El saldo, la cuota gratuita o los
permisos se comprueban al enviar una petición de chat; Deskraken muestra el error real del
proveedor. Cambia de proveedor con `/provider` o de modelo con `/model`.

## Seguridad

- `opencode auth export` devuelve secretos: Deskraken lo ejecuta con `subprocess` y **no imprime
  ni registra la salida**.
- El catálogo cacheado contiene sólo metadatos de modelos (nombre, precio, contexto, URL base).
- `~/.deskraken/opencode-models.json` se escribe con permisos `600`.
- Las credenciales externas no se copian a `config.json`; si quieres una clave propia, usa
  `/key <proveedor> <clave>` (se guarda en `config.json`, también con `600`).
- `/opencode probe` muestra el cuerpo de error del proveedor truncado; no incluye la clave.

## Solución de problemas

| Síntoma | Causa / solución |
|---|---|
| `No encuentro el binario de OpenCode` | Añade `opencode` al `PATH` o define `OPENCODE_BIN`. |
| `OpenCode no tiene credenciales activas` | `opencode auth login` y luego `/import`. |
| `401 Invalid API Key` | La credencial exportada no es válida para ese proveedor; vuelve a iniciar sesión. |
| `402 Insufficient Balance` | La cuenta no tiene saldo; usa otro proveedor u otro modelo. |
| `403 permission-denied` | La cuenta no tiene créditos o licencias. |
| `429 FreeUsageLimitError` | Cuota gratuita agotada; espera o usa un modelo de pago. |
| El modelo no aparece | `/import` para refrescar el catálogo y `/models <filtro>`. |
| El menú `/` no aparece | Actualiza `prompt_toolkit` (`pip install -U prompt_toolkit`); el completado necesita un terminal interactivo. |

## Variables de entorno

| Variable | Para qué |
|---|---|
| `OPENCODE_BIN` | Ruta al binario de OpenCode. |
| `DESKRAKEN_HOME` | Cambia `~/.deskraken` (config, caché, historial, workspaces). |
| `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `DEEPSEEK_API_KEY`, `GROQ_API_KEY`, `XAI_API_KEY`, `OPENCODE_API_KEY` | Claves propias; tienen prioridad sobre OpenCode. |
