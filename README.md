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
- **Cualquier modelo**: OpenRouter (con modelos gratis), Groq, Gemini, Mistral, DeepSeek, **NVIDIA NIM**, Together, Cerebras, xAI (Grok), OpenAI, Anthropic, y modelos **locales** con Ollama o LM Studio. Cualquier otra API compatible con OpenAI (la mayoría hoy en día) se añade con un comando: `/add-provider`.
- **Agentes por especialidad**: cada agente es un archivo `.md` con su prompt inicial. Vienen incluidos:

  | Agente | Para qué |
  |---|---|
  | 🐙 `general` | Programar, usar la terminal, tareas generales |
  | 🔐 `ciberseguridad` | Auditoría y hardening de tus propios equipos, análisis de logs |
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
deskraken
```

Arranca en **modo demo** (sin internet) para que veas la interfaz. Luego conecta una IA:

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

## ⌨️ Comandos

| Comando | Acción |
|---|---|
| `/agent [nombre]` | Elegir agente (sin nombre muestra un menú) |
| `/agents` | Ver agentes disponibles |
| `/new-agent <nombre>` | Crear tu propio agente |
| `/provider [nombre]` | Elegir proveedor |
| `/model [nombre]` · `/models [filtro]` | Elegir / listar modelos |
| `/key <proveedor> <clave>` | Guardar API key |
| `/add-provider <nombre> <url> [modelo]` | Añadir API compatible con OpenAI |
| `/theme [nombre]` | Cambiar colores |
| `/viz [estilo]` | Cambiar animación |
| `/yolo` | Ejecutar acciones sin pedir permiso |
| `/clear` · `/config` · `/help` · `/exit` | |

Desde la línea de comandos:

```bash
deskraken -a trading -p groq "explícame el profit factor"
dk --theme matrix --viz matrix
cat error.log | dk -a ciberseguridad
```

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
├── tools.py        # bash, leer/escribir/editar archivos, listar, buscar
├── agents.py       # carga de agentes .md
├── agents/*.md     # agentes incluidos
└── ui/             # animaciones, temas y render
```

Las pruebas sin API real usan `tests/fake_server.py`.

## 📄 Licencia

MIT — úsalo, modifícalo y compártelo libremente.
