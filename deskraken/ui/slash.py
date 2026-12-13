"""Autocompletado de comandos ``/`` al estilo de OpenCode.

El menú aparece mientras se escribe (``complete_while_typing``), filtra por
prefijo y, si no hay coincidencias por prefijo, por subcadena. Los argumentos
de cada comando tienen su propio completado: agentes, proveedores, modelos del
proveedor actual, temas, estilos de animación, etc.
"""
from __future__ import annotations

from prompt_toolkit.completion import Completer, Completion

try:  # prompt_toolkit 3.0.x lo exporta desde shortcuts
    from prompt_toolkit.shortcuts import CompleteStyle
except ImportError:  # pragma: no cover - versiones antiguas
    from prompt_toolkit.shortcuts.prompt import CompleteStyle  # type: ignore

from prompt_toolkit.styles import Style


# (nombre sin '/', argumentos, descripción)
COMMANDS = [
    ("pentest", "<url> [opciones]", "Pentesting autónomo: recon, exploit e informe"),
    ("agent", "[nombre]", "Elegir agente (ciberseguridad, marketing, trading…)"),
    ("agents", "", "Ver todos los agentes disponibles"),
    ("new-agent", "<nombre>", "Crear un agente propio (.md)"),
    ("provider", "[nombre]", "Elegir proveedor de IA (incluye los de OpenCode)"),
    ("model", "[nombre]", "Elegir modelo del proveedor actual"),
    ("models", "[free|paid|tools|filtro]", "Listar modelos con precio y contexto"),
    ("key", "<proveedor> <clave>", "Guardar la API key de un proveedor"),
    ("add-provider", "<nombre> <url> [modelo]", "Añadir un proveedor compatible con OpenAI"),
    ("import", "", "Importar claves y modelos de OpenCode"),
    ("opencode", "[refresh]", "Estado de la integración con OpenCode"),
    ("theme", "[nombre]", "Cambiar colores de la consola"),
    ("viz", "[estilo]", "Cambiar la animación (neural, matrix, pulse, minimal)"),
    ("yolo", "", "Activar/desactivar aprobación automática de acciones"),
    ("clear", "", "Nueva conversación"),
    ("config", "", "Ver la configuración actual"),
    ("help", "", "Ver esta ayuda"),
    ("exit", "", "Salir"),
]

COMMAND_MAP = {name: (usage, desc) for name, usage, desc in COMMANDS}


def _model_tags(m: dict) -> str:
    tags = []
    free = m.get("free")
    if free is True:
        tags.append("gratis")
    elif free is False:
        ip, op = m.get("input_price"), m.get("output_price")
        if ip is not None and op is not None:
            tags.append(f"${ip:g}/${op:g} por M")
        else:
            tags.append("de pago")
    if m.get("tools"):
        tags.append("tools")
    ctx = m.get("context")
    if ctx:
        tags.append(f"{ctx // 1000}k ctx")
    if m.get("status") == "deprecated":
        tags.append("deprecado")
    return " · ".join(tags)


def _matches(text: str, query: str) -> bool:
    if not query:
        return True
    q = query.lower()
    return text.lower().startswith(q) or q in text.lower()


def _rank(text: str, query: str) -> int:
    if not query:
        return 0
    t, q = text.lower(), query.lower()
    if t.startswith(q):
        return 0
    if any(part.startswith(q) for part in t.replace("/", " ").replace("-", " ").split()):
        return 1
    return 2


class SlashCompleter(Completer):
    def __init__(self, app):
        self.app = app

    # -- candidatos por comando ------------------------------------------------
    def _candidates(self, cmd: str, word: str):
        app = self.app
        if cmd == "agent":
            for name, a in app.all_agents.items():
                yield name, f"{a.get('icon', '')} {a.get('title', '')} — {a.get('description', '')}"
        elif cmd == "provider":
            from .. import config
            for name, info in config.all_providers(app.cfg).items():
                source = config.key_source(app.cfg, name)
                state = f"clave: {source}" if source else "sin clave"
                if not config.needs_key(app.cfg, name):
                    state = "local"
                yield name, f"{state} · {info.get('desc', '')}"
        elif cmd == "model":
            for m in app.current_models():
                yield m.get("id") or m.get("full"), _model_tags(m) or m.get("name", "")
        elif cmd == "models":
            filters = ["free", "paid", "tools"]
            from .. import config
            filters += list(config.all_providers(app.cfg))
            for value in filters:
                if _matches(value, word):
                    yield value, "filtrar modelos"
        elif cmd == "theme":
            from ..ui import theme
            for name, pal in theme.THEMES.items():
                yield name, " · ".join(pal.get("gradient", [])[:4])
        elif cmd == "viz":
            from ..ui.neural import STYLES
            for name, desc in STYLES.items():
                yield name, desc
        elif cmd == "key":
            from .. import config
            for name in config.all_providers(app.cfg):
                yield name, "guardar API key"
        elif cmd in ("opencode", "import", "sync"):
            yield "--refresh", "volver a leer claves y modelos de OpenCode"
            if cmd == "opencode":
                yield "probe", "probar cada credencial contra su endpoint /models"

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if not text.startswith("/"):
            return

        body = text[1:]
        if " " not in body:
            word = body
            matches = [(i, name, usage, desc) for i, (name, usage, desc) in enumerate(COMMANDS)
                       if not word or name.startswith(word.lower())]
            if word and not matches:
                matches = [(i, name, usage, desc) for i, (name, usage, desc) in enumerate(COMMANDS)
                           if word.lower() in name.lower()]
            matches.sort(key=lambda row: (_rank(row[1], word), row[0]))
            for _, name, usage, desc in matches:
                insert = name + (" " if usage else "")
                yield Completion(insert, start_position=-len(word),
                                 display="/" + name, display_meta=desc)
            return

        cmd, _, rest = body.partition(" ")
        cmd = cmd.lower()
        if cmd not in COMMAND_MAP:
            return
        word = rest.rsplit(" ", 1)[-1] if rest and not rest.endswith(" ") else ""
        candidates = list(self._candidates(cmd, word))
        candidates.sort(key=lambda item: (_rank(item[0], word), item[0].lower()))
        seen = set()
        for value, meta in candidates:
            if not value or value in seen or not _matches(value, word):
                continue
            seen.add(value)
            yield Completion(value, start_position=-len(word), display=value, display_meta=meta)


def menu_style(accent: str = "#38bdf8") -> Style:
    """Estilo oscuro para el menú desplegable, con el acento del tema."""
    return Style.from_dict({
        "completion-menu.completion": "bg:#161b22 #d7dae0",
        "completion-menu.completion.current": f"bg:{accent} #0b0f14 bold",
        "completion-menu.meta.completion": "bg:#161b22 #8b949e",
        "completion-menu.meta.completion.current": f"bg:{accent} #0b0f14",
        "scrollbar.background": "bg:#161b22",
        "scrollbar.button": f"bg:{accent}",
    })


__all__ = ["COMMANDS", "COMMAND_MAP", "SlashCompleter", "CompleteStyle", "menu_style"]
