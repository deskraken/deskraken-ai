```
█▀▄ █▀▀ █▀ █▄▀ █▀█ ▄▀█ █▄▀ █▀▀ █▄ █   ▄▀█ █
█▄▀ ██▄ ▄█ █ █ █▀▄ █▀█ █ █ ██▄ █ ▀█   █▀█ █
```

# Deskraken AI 🐙

**Un agente de IA libre para tu terminal.** Usa cualquier modelo (gratis, de pago o local), elige un agente especializado y mira cómo "piensa" con una red neuronal animada.

Funciona en **Termux (Android)**, **Kali Linux / NetHunter**, Debian, Ubuntu y cualquier Linux con Python 3.9+.

```
◉··········◉∙·········○···········○··········○
 ·∙········ ·•········ ··········· ··········
   •··· ···○··········○···········○··· ····
○··········○·········   ··········○· ····
   ··∙• ···○··········○···········○··· ····
◉··········○··········○···········○··········○
 ⠦ Conectando ideas  1.4s · 32 tokens · llama-3.3-70b
 💭 El usuario quiere revisar la carpeta, primero listo…
```

## ✨ Qué hace

- **Agente real**: lee y edita archivos, ejecuta comandos en bash, busca en tu código, y pide permiso antes de cambiar algo.
- **Pentesting autónomo**: recon, autenticación, explotación controlada y informe con evidencia al estilo Shannon. Un hallazgo sólo entra si está probado; el resto queda como observación.
- **Cualquier modelo**: OpenRouter (con modelos gratis), Groq, Gemini, Mistral, DeepSeek, NVIDIA NIM, Together, Cerebras, xAI (Grok), OpenCode Zen, OpenAI, Anthropic y modelos **locales** con Ollama o LM Studio. Cualquier API compatible con OpenAI se añade con un comando.
- **Reutiliza OpenCode**: importa automáticamente las claves y modelos que ya tienes en OpenCode (incluidos los gratis y de pago) sin volver a configurarlos.
- **Agentes por especialidad**: cada agente es un archivo `.md` con su prompt inicial. Vienen incluidos:

  | Agente | Para qué |
  |---|---|
  | 🐙 `general` | Programar, usar la terminal, tareas generales |
  | 🔐 `ciberseguridad` | Pentesting autónomo, auditoría y hardening de tus propios equipos |
  | 📣 `marketing` | Contenido para redes, campañas, copywriting |
  | 💰 `finanzas` | Presupuestos, costos, márgenes, flujo de caja |
  | 📈 `trading` | Pine Script, MQL5, backtesting, gestión de riesgo |
  | 🧭 `vida` | Metas, hábitos, rutinas, agenda |
  | 🧱 `proyectos` | Llevar una idea a un proyecto funcionando |
  | 🤖 `creador-agentes` | Diseñar agentes nuevos y automatizaciones |

- **Visuales animadas** mientras piensa: `neural` (red neuronal), `matrix`, `pulse` y `minimal`.
- **Temas de color**: `kraken`, `matrix`, `redteam`, `ocean`, `sunset`, `gold`, `mono`.
- **Muestra el razonamiento** (💭) de los modelos que lo exponen (DeepSeek R1, Qwen, etc.).

## 🚀 Instalación

```bash
git clone https://github.com/deskraken/deskraken-ai.git
cd deskraken-ai
bash install.sh
deskraken-ai
```

Escribe simplemente `deskraken-ai` para abrir la interfaz. Si ya tienes OpenCode configurado,
Deskraken detecta tus claves y modelos al arrancar y elige un proveedor disponible. También
puedes conectarlo a mano:

```
/provider openrouter
/key openrouter sk-or-...
/models free
/model meta-llama/llama-3.3-70b-instruct:free
```

### Dónde conseguir claves gratis
| Proveedor | Web |
|---|---|
| OpenRouter | openrouter.ai/keys (modelos `:free`) |
| Groq | console.groq.com |
| Gemini | aistudio.google.com |
| Mistral | console.mistral.ai |

También puedes usar variables de entorno: `export GROQ_API_KEY=...`

### Modelos locales (sin internet)
Instala [Ollama](https://ollama.com), descarga un modelo (`ollama pull llama3.1`) y usa `/provider ollama`. Tus datos no salen de tu equipo.

## 🔌 OpenCode, NVIDIA y todos tus modelos

Deskraken lee las credenciales activas de OpenCode con `opencode auth export` y su catálogo con
`opencode models`. No copia las claves a su configuración: las usa en memoria. Añade NVIDIA,
Google, xAI, DeepSeek, Groq y OpenCode Zen como proveedores normales.

```text
# Dentro del REPL: ver qué credenciales y modelos detectó
/import
/opencode
/opencode probe          # prueba GET /models de cada clave (sin mostrar secretos)

# Usar proveedores y modelos
/provider nvidia
/models free             # gratis, de pago, tools, contexto y precio
/model nvidia/nemotron-3.5-lightning-30b-a3b
```

Si el proveedor actual no tiene clave, Deskraken elige automáticamente uno disponible de
OpenCode. El catálogo se cachea en `~/.deskraken/opencode-models.json` (permisos `600`, sin
claves). Detalles y solución de problemas: [`docs/OPENCODE.md`](docs/OPENCODE.md).

### Menú `/` mientras escribes

Dentro del REPL, escribe `/` y aparece un menú con los comandos y su descripción. Sigue
escribiendo para filtrar (`/mo`, `/prov`, `/agent cib`, `/model gem`), muévete con las flechas y
acepta con `Tab` o `Enter`. Los argumentos también se completan: agentes, proveedores, modelos
(con precio/contexto), temas y animaciones.

## ⌨️ Comandos

| Comando | Acción |
|---|---|
| `/pentest <url> [opciones]` | Pentesting autónomo con recon, explotación e informe |
| `/agent [nombre]` | Elegir agente (sin nombre muestra un menú) |
| `/agents` | Ver agentes disponibles |
| `/new-agent <nombre>` | Crear tu propio agente |
| `/provider [nombre]` | Elegir proveedor (incluye los de OpenCode) |
| `/model [nombre]` · `/models [filtro]` | Elegir / listar modelos con precio y contexto |
| `/key <proveedor> <clave>` | Guardar API key |
| `/add-provider <nombre> <url> [modelo]` | Añadir API compatible con OpenAI |
| `/import` · `/opencode [refresh\|probe]` | Importar claves/modelos de OpenCode y ver su estado |
| `/theme [nombre]` | Cambiar colores |
| `/viz [estilo]` | Cambiar animación |
| `/yolo` | Ejecutar acciones sin pedir permiso |
| `/clear` · `/config` · `/help` · `/exit` | |

Desde la línea de comandos:

```bash
deskraken-ai -a trading -p groq "explícame el profit factor"
deskraken-ai --theme matrix --viz matrix
cat error.log | deskraken-ai -a ciberseguridad
```

## 🛡️ Pentesting autónomo

El modo `ciberseguridad` incluye un motor de pentesting inspirado en [Shannon](https://github.com/KeygraphHQ/shannon): reconocimiento, análisis de la superficie, explotación controlada y un informe completo. La regla es **sin prueba de impacto, no hay hallazgo**.

```bash
# Entorno autorizado
dk pentest https://staging.example.com --yes

# Con código fuente, login y fase LLM
dk pentest https://staging.example.com --yes \
  --repo ./src --llm --login-url /login \
  --auth-user auditor --auth-pass '***'

# Laboratorio local incluido en el repo
python3 tests/vuln_app.py 8765
dk pentest http://127.0.0.1:8765 --yes --rate 20
```

Genera un workspace en `~/.deskraken/workspaces/` con:

- `Security-Assessment-Report.md` — resumen ejecutivo, hallazgos con petición/respuesta, impacto, remediación, OWASP/CWE y observaciones separadas.
- `report/report.json` — datos estructurados para integraciones.
- `report/report.sarif` — SARIF 2.1.0 para GitHub Code Scanning.
- Evidencia cruda, endpoints, pruebas y logs de cada petición.

También puedes gestionar las evaluaciones:

```bash
dk pentest list
dk pentest show <workspace>
dk pentest report <workspace>
```

Las pruebas son activas pero no destructivas (sin DoS, fuerza bruta masiva ni borrado). La configuración YAML permite credenciales, cabeceras, rutas excluidas, rate limit, escáneres opcionales (`nuclei`, `nmap`, `whatweb`) y una fase LLM que **verifica que la evidencia coincida con respuestas HTTP reales**.

### Máquinas guardadas, CVE y playbooks

El mismo motor retoma máquinas ya trabajadas, comprueba su estado real y propone playbooks de explotación:

```bash
dk pentest machines --verify          # inventario real + DNS/TCP/HTTP
dk pentest status Connected           # guardado vs. en vivo
dk pentest machine Connected --yes --exploit --checks safe
dk pentest machine LocalLab --adhoc --target http://127.0.0.1:8765 --yes
dk pentest cve freepbx --version 16.0.40.7
dk pentest websearch "FreePBX 16 Endpoint Manager exploit"
dk pentest playbooks --id freepbx-cve-2025-57819
```

El inventario cruza `STATUS_LIVE.txt`, `HANDOVER_*`, `LOG.md`, notas, `_KB/MACHINES_INDEX.md` y workspaces. La inteligencia usa NVD, CIRCL, Exploit-DB, GitHub Advisories/PoCs y búsqueda web; los CVE y las hipótesis de zero-day quedan como contexto, **nunca como hallazgos sin prueba**. Las comprobaciones `safe` se ejecutan con allowlist y los pasos intrusivos requieren `--playbook` o `--auto-exploit`.

Documentación completa: [`docs/PENTEST.md`](docs/PENTEST.md) · Ejemplos: [`examples/pentest-config.yaml`](examples/pentest-config.yaml) y [`examples/playbooks-custom.yaml`](examples/playbooks-custom.yaml).

## 🧩 Crea tus propios agentes

Crea un archivo en `~/.deskraken/agents/mi-agente.md` (o en `./.deskraken/agents/` dentro de un proyecto):

```markdown
---
name: chef
title: Chef de Cocina
icon: 👨‍🍳
theme: sunset
description: Recetas, costeo de platos y fichas técnicas
---
Eres un chef ejecutivo que ayuda a crear recetas y costear platos...
```

Y actívalo con `/agent chef`. Si pones un archivo `DESKRAKEN.md` en la carpeta de tu proyecto, el agente lo lee como instrucciones del proyecto.

## 🗺️ Roadmap

- [x] v0.1 — Agente con herramientas, multi-proveedor, agentes `.md`, temas y visuales
- [x] v0.2 — Pentesting autónomo: recon, explotación con evidencia, informes MD/JSON/SARIF
- [ ] Interfaz de pantalla completa (TUI) con paneles
- [ ] Sub-agentes y modo "equipo" (varios agentes colaborando)
- [ ] Soporte MCP (conectar herramientas externas)
- [ ] Memoria entre sesiones
- [ ] Más visuales (grafo de ideas, árbol de decisiones)
- [ ] Interfaz web

## 🛠️ Estructura

```
deskraken/
├── cli.py          # consola, comandos y menús
├── agent.py        # bucle del agente (pensar → herramienta → responder)
├── providers.py    # cliente universal compatible con OpenAI + modo demo
├── tools.py        # bash, archivos, HTTP, crawling, DNS y escaneo
├── agents.py       # carga de agentes .md
├── agents/*.md     # agentes incluidos
├── pentest/        # motor autónomo: recon, sondas, auth, LLM y reporte
└── ui/             # animaciones, temas y render
```

Las pruebas sin API real usan `tests/fake_server.py`.

## 📄 Licencia

MIT — úsalo, modifícalo y compártelo libremente.
