"""Bucle del agente: piensa -> usa herramientas -> observa -> responde."""
import datetime
import json
import os
import platform
from pathlib import Path

from rich.live import Live
from rich.text import Text

from . import config, providers, tools
from .ui import render, theme
from .ui.neural import NeuralViz

BASE_PROMPT = """Eres Deskraken AI, un agente que trabaja en la terminal del usuario.
Respondes en el idioma del usuario, de forma clara y directa.

Herramientas disponibles: {tools}.
- Úsalas cuando necesites información real del sistema en vez de suponer.
- Las acciones que modifican algo pueden requerir aprobación del usuario; si te la niegan,
  no insistas: propone otra opción.
- Para una evaluación de seguridad completa con recon, explotación y reporte, el usuario
  puede ejecutar `dk pentest <url>` (o `/pentest <url>` dentro del REPL).

Entorno:
- Directorio actual: {cwd}
- Sistema: {system}
- Fecha: {date}
"""


def build_system_prompt(agent: dict) -> str:
    system = f"{platform.system()} {platform.machine()}"
    if "com.termux" in os.environ.get("PREFIX", ""):
        system += " (Termux en Android)"
    tool_names = ", ".join(t["function"]["name"] for t in tools.SPECS)
    prompt = BASE_PROMPT.format(cwd=os.getcwd(), system=system,
                                date=datetime.date.today().isoformat(), tools=tool_names)
    if agent and agent.get("prompt"):
        prompt += f"\n# Tu rol: {agent.get('title', '')}\n{agent['prompt']}\n"
    ctx = Path.cwd() / "DESKRAKEN.md"  # instrucciones del proyecto, como CLAUDE.md
    if ctx.is_file():
        prompt += f"\n# Instrucciones del proyecto (DESKRAKEN.md)\n{ctx.read_text(encoding='utf-8')[:20000]}\n"
    return prompt


class Agent:
    def __init__(self, cfg: dict, console, agent_def: dict):
        self.cfg = cfg
        self.console = console
        self.agent_def = agent_def
        self.provider = providers.build(cfg, cfg["provider"])
        self.always_allow = set()
        self.reset()

    # ---------- estado ----------
    def reset(self):
        self.messages = [{"role": "system", "content": build_system_prompt(self.agent_def)}]

    def set_agent(self, agent_def: dict):
        self.agent_def = agent_def
        self.reset()

    def set_provider(self, name: str):
        self.cfg["provider"] = name
        self.provider = providers.build(self.cfg, name)

    def set_model(self, model: str):
        self.cfg.setdefault("models", {})[self.cfg["provider"]] = model
        self.provider = providers.build(self.cfg, self.cfg["provider"])

    # ---------- turno ----------
    def run(self, user_text: str):
        self.messages.append({"role": "user", "content": user_text})
        for _ in range(int(self.cfg.get("max_steps", 30))):
            try:
                result = self._stream_turn()
            except providers.ProviderError as e:
                self.console.print(Text(f"✖ {e}", theme.t()["error"]))
                self.console.print(Text("  Revisa tu clave con /key o cambia de proveedor con /provider",
                                        "grey50"))
                return
            except KeyboardInterrupt:
                self.console.print(Text("  ⏹ Interrumpido", "grey50"))
                return
            if result is None:
                return
            content, calls = result["content"], result["tool_calls"]
            msg = {"role": "assistant", "content": content or None}
            if calls:
                msg["tool_calls"] = [{"id": c["id"], "type": "function",
                                      "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                                     for c in calls]
            self.messages.append(msg)
            if not calls:
                return
            for c in calls:
                out = self._execute(c)
                self.messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
        self.console.print(Text("  Se alcanzó el máximo de pasos. Escribe 'continúa' para seguir.", "grey50"))

    def _provider_events(self):
        try:
            yield from self.provider.stream(self.messages, tools.SPECS)
        except providers.ToolsUnsupported:
            self.console.print(Text("  (este modelo no soporta herramientas: modo solo chat)", "grey50"))
            yield from self.provider.stream(self.messages, None)

    def _new_viz(self):
        return NeuralViz(width=max(20, min(46, self.console.width - 4)),
                         model=self.provider.model, style=self.cfg.get("viz_style", "neural"))

    def _stream_turn(self):
        viz = self._new_viz()
        printer = render.StreamPrinter(self.console)
        final, thought_shown = None, False
        with Live(viz, console=self.console, refresh_per_second=15, transient=True):
            try:
                for kind, val in self._provider_events():
                    if kind == "reasoning":
                        viz.reasoning += val
                        viz.tokens += 1
                    elif kind == "text":
                        if viz.mode != "mini":
                            viz.mode = "mini"
                            if viz.reasoning and not thought_shown:
                                self._print_thought(viz)
                                thought_shown = True
                        viz.tokens += 1
                        printer.feed(val)
                        viz.partial = printer.buffer
                    elif kind == "tool_progress":
                        viz.phase = f"Preparando herramienta: {val}"
                    elif kind == "end":
                        final = val
            except KeyboardInterrupt:
                printer.flush()
                self.console.print(Text("  ⏹ Interrumpido", "grey50"))
                partial = printer.buffer
                if partial:
                    self.messages.append({"role": "assistant", "content": partial})
                return None
            finally:
                viz.partial = ""
                printer.flush()
        if viz.reasoning and not thought_shown:
            self._print_thought(viz)
        return final

    def _print_thought(self, viz):
        import time
        secs = time.time() - viz.start
        self.console.print(Text(f"  💭 Pensó durante {secs:.1f}s", "italic grey50"))

    # ---------- herramientas ----------
    def _execute(self, call: dict) -> str:
        name = call["name"]
        try:
            args = json.loads(call["arguments"] or "{}")
            if not isinstance(args, dict):
                raise ValueError
        except (json.JSONDecodeError, ValueError):
            render.tool_header(self.console, f"{name}(…)")
            render.tool_result(self.console, "argumentos inválidos", error=True)
            return "Error: los argumentos no son un JSON válido. Vuelve a intentarlo."
        render.tool_header(self.console, tools.describe(name, args))
        if name == "edit_file":
            render.diff_preview(self.console, args.get("old_string", ""), args.get("new_string", ""))
        elif name == "write_file":
            render.diff_preview(self.console, "", args.get("content", ""))
        if not self._allowed(name):
            render.tool_result(self.console, "Denegado por el usuario", error=True)
            return "El usuario denegó esta acción. No la repitas; propone otra alternativa o pregunta."
        viz = self._new_viz()
        viz.phase = f"Ejecutando {tools.describe(name, args)}"
        if viz.style == "neural":
            viz.style = "pulse"  # visual compacta mientras corre la herramienta
        with Live(viz, console=self.console, refresh_per_second=12, transient=True):
            out = tools.run(name, args)
        render.tool_result(self.console, out, error=out.startswith("Error"))
        return out

    def _allowed(self, name: str) -> bool:
        if name not in tools.DANGEROUS:
            return True
        if self.cfg.get("permission_mode") == "auto" or name in self.always_allow:
            return True
        if not self.console.is_terminal:
            return False
        try:
            ans = self.console.input(
                f"  [bold {theme.t()['accent']}]¿Permitir?[/] \\[s]í / \\[n]o / \\[t]odo en esta sesión: "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        if ans in ("t", "todo"):
            self.always_allow.add(name)
            return True
        return ans in ("s", "si", "sí", "y", "yes", "")
