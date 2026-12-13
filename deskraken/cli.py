"""Interfaz de consola de Deskraken AI."""
import argparse
import os
import sys

from rich.console import Console
from rich.text import Text

from . import __version__, agents, config, providers
from .agent import Agent
from .ui import render, theme
from .ui.neural import STYLES

HELP = [
    ("/agent [nombre]", "Elegir el agente (ciberseguridad, marketing, trading…)"),
    ("/agents", "Ver todos los agentes disponibles"),
    ("/new-agent <nombre>", "Crear tu propio agente (.md)"),
    ("/provider [nombre]", "Elegir proveedor de IA"),
    ("/model [nombre]", "Elegir modelo del proveedor actual"),
    ("/models [filtro]", "Listar modelos del proveedor (ej: /models free)"),
    ("/key <proveedor> <clave>", "Guardar la API key de un proveedor"),
    ("/add-provider <n> <url>", "Añadir un proveedor compatible con OpenAI"),
    ("/theme [nombre]", "Cambiar colores de la consola"),
    ("/viz [estilo]", "Cambiar la animación (neural, matrix, pulse, minimal)"),
    ("/yolo", "Activar/desactivar aprobación automática de acciones"),
    ("/clear", "Nueva conversación"),
    ("/config", "Ver la configuración actual"),
    ("/exit", "Salir"),
]


class App:
    def __init__(self, args):
        self.console = Console(highlight=False)
        self.cfg = config.load()
        if args.provider:
            self.cfg["provider"] = args.provider
        if args.model:
            self.cfg.setdefault("models", {})[self.cfg["provider"]] = args.model
        if args.yolo:
            self.cfg["permission_mode"] = "auto"
        if args.viz:
            self.cfg["viz_style"] = args.viz
        if args.theme:
            self.cfg["theme"] = args.theme
        theme.set_theme(self.cfg.get("theme", "kraken"))
        self.all_agents = agents.load_all()
        name = args.agent or self.cfg.get("agent") or "general"
        self.agent = Agent(self.cfg, self.console, self.all_agents.get(name) or self.all_agents["general"])

    # ---------- utilidades ----------
    def say(self, msg, style="grey62"):
        self.console.print(Text(msg, style))

    def accent(self):
        return theme.t()["accent"]

    def pick(self, title, options):
        """options: lista de (clave, etiqueta). Devuelve la clave elegida o None."""
        self.console.print(Text(title, f"bold {theme.t()['accent2']}"))
        for i, (_, label) in enumerate(options, 1):
            t = Text(f"  {i:>2}. ", self.accent())
            t.append(label)
            self.console.print(t)
        try:
            ans = self.console.input("  Número (Enter para cancelar): ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if ans.isdigit() and 1 <= int(ans) <= len(options):
            return options[int(ans) - 1][0]
        keys = [k for k, _ in options]
        return ans if ans in keys else None

    def save(self):
        config.save(self.cfg)

    def status_line(self):
        a = self.agent.agent_def
        prov = self.cfg["provider"]
        t = Text("  ")
        t.append(f"{a['icon']} {a['title']}", f"bold {self.accent()}")
        t.append(f"  ·  {prov}/{config.get_model(self.cfg, prov)}", "grey62")
        if config.needs_key(self.cfg, prov) and not config.get_key(self.cfg, prov):
            t.append("  ·  sin API key", theme.t()["error"])
        if self.cfg.get("permission_mode") == "auto":
            t.append("  ·  YOLO", "bold yellow")
        self.console.print(t)

    def header(self):
        render.banner(self.console, __version__)
        self.status_line()
        self.say(f"  {os.getcwd()}", "grey42")
        self.say("  /help comandos · /agent agentes · /exit salir\n", "grey50")

    # ---------- comandos ----------
    def cmd_agent(self, arg):
        name = arg
        if not name:
            opts = [(k, f"{a['icon']} {a['title']} — {a['description']}") for k, a in self.all_agents.items()]
            name = self.pick("Elige un agente:", opts)
        if not name:
            return
        if name not in self.all_agents:
            return self.say(f"No existe el agente '{name}'. Usa /agents", theme.t()["error"])
        a = self.all_agents[name]
        self.agent.set_agent(a)
        self.cfg["agent"] = name
        if a.get("theme") and self.cfg.get("theme_follow_agent", True):
            theme.set_theme(a["theme"])
            self.cfg["theme"] = theme.name()
        self.save()
        self.say(f"{a['icon']} Agente activo: {a['title']} (conversación nueva)", f"bold {self.accent()}")

    def cmd_agents(self, _):
        for k, a in self.all_agents.items():
            t = Text(f"  {a['icon']} ")
            t.append(k, f"bold {self.accent()}")
            t.append(f"  {a['description']}", "grey62")
            self.console.print(t)
        self.say(f"  Tus agentes van en {config.HOME / 'agents'}", "grey42")

    def cmd_new_agent(self, arg):
        if not arg:
            return self.say("Uso: /new-agent <nombre>")
        path = agents.create_user_agent(arg.strip().lower().replace(" ", "-"))
        self.all_agents = agents.load_all()
        self.say(f"Plantilla creada en {path}")
        self.say("Edítala (nano, vim…) o pídele al agente 'creador-agentes' que la escriba.", "grey50")

    def cmd_provider(self, arg):
        provs = config.all_providers(self.cfg)
        name = arg
        if not name:
            opts = []
            for k, p in provs.items():
                key_ok = "✓" if (not config.needs_key(self.cfg, k) or config.get_key(self.cfg, k)) else "✗ key"
                opts.append((k, f"{k:<11} {key_ok:<6} {p.get('desc', '')}"))
            name = self.pick("Elige proveedor:", opts)
        if not name:
            return
        if name not in provs:
            return self.say(f"Proveedor desconocido: {name}", theme.t()["error"])
        self.agent.set_provider(name)
        self.save()
        self.status_line()
        env = provs[name].get("env")
        if config.needs_key(self.cfg, name) and not config.get_key(self.cfg, name):
            self.say(f"  Falta la clave: /key {name} TU_CLAVE" + (f"  (o export {env}=...)" if env else ""),
                     "yellow")

    def _fetch_models(self, filt=""):
        with self.console.status("Consultando modelos…"):
            models = self.agent.provider.list_models()
        if filt == "free":
            models = [m for m in models if m.endswith(":free")]
        elif filt:
            models = [m for m in models if filt.lower() in m.lower()]
        return models

    def cmd_models(self, arg):
        try:
            models = self._fetch_models(arg.strip())
        except (providers.ProviderError, Exception) as e:  # noqa: BLE001
            return self.say(f"No se pudo listar: {e}", theme.t()["error"])
        for m in models[:80]:
            self.say(f"  {m}", "grey70")
        if len(models) > 80:
            self.say(f"  … y {len(models) - 80} más (usa un filtro: /models llama)", "grey50")
        self.say(f"  {len(models)} modelos. Elige con /model <nombre>", "grey50")

    def cmd_model(self, arg):
        if not arg:
            try:
                models = self._fetch_models()
            except Exception as e:  # noqa: BLE001
                return self.say(f"No se pudo listar ({e}). Usa /model <nombre>", theme.t()["error"])
            if len(models) > 30:
                return self.say("Hay muchos modelos: usa /models <filtro> y luego /model <nombre>")
            arg = self.pick("Elige modelo:", [(m, m) for m in models])
            if not arg:
                return
        self.agent.set_model(arg.strip())
        self.save()
        self.status_line()

    def cmd_key(self, arg):
        parts = arg.split()
        if len(parts) != 2:
            return self.say("Uso: /key <proveedor> <clave>")
        prov, key = parts
        self.cfg.setdefault("keys", {})[prov] = key
        self.save()
        if prov == self.cfg["provider"]:
            self.agent.set_provider(prov)
        self.say(f"Clave guardada para {prov} en {config.CONFIG_FILE} (solo tu usuario puede leerla)")

    def cmd_add_provider(self, arg):
        parts = arg.split()
        if len(parts) < 2:
            return self.say("Uso: /add-provider <nombre> <base_url> [modelo]")
        name, url = parts[0], parts[1]
        model = parts[2] if len(parts) > 2 else ""
        self.cfg.setdefault("custom_providers", {})[name] = {
            "base_url": url, "env": None, "model": model, "needs_key": False,
            "desc": "Proveedor personalizado"}
        self.save()
        self.say(f"Proveedor '{name}' añadido. Actívalo con /provider {name}")

    def cmd_theme(self, arg):
        name = arg
        if not name:
            opts = []
            for k, pal in theme.THEMES.items():
                g = pal["gradient"]
                opts.append((k, k))
            self.console.print(Text("Temas:", f"bold {theme.t()['accent2']}"))
            for i, (k, _) in enumerate(opts, 1):
                t = Text(f"  {i:>2}. {k:<9} ")
                for c in theme.THEMES[k]["gradient"]:
                    t.append("██", c)
                self.console.print(t)
            try:
                ans = self.console.input("  Número (Enter para cancelar): ").strip()
            except (EOFError, KeyboardInterrupt):
                return
            if ans.isdigit() and 1 <= int(ans) <= len(opts):
                name = opts[int(ans) - 1][0]
            else:
                name = ans or None
        if not name:
            return
        if not theme.set_theme(name):
            return self.say(f"Tema desconocido: {name}", theme.t()["error"])
        self.cfg["theme"] = name
        self.save()
        render.banner(self.console, __version__)

    def cmd_viz(self, arg):
        name = arg or self.pick("Estilo de animación:", [(k, f"{k:<8} {d}") for k, d in STYLES.items()])
        if not name:
            return
        if name not in STYLES:
            return self.say(f"Estilo desconocido: {name}", theme.t()["error"])
        self.cfg["viz_style"] = name
        self.save()
        self.say(f"Animación: {name}")

    def cmd_yolo(self, _):
        auto = self.cfg.get("permission_mode") != "auto"
        self.cfg["permission_mode"] = "auto" if auto else "ask"
        self.save()
        self.say("YOLO activado: las acciones se ejecutan sin preguntar" if auto
                 else "Modo seguro: pediré permiso antes de ejecutar o escribir",
                 "bold yellow" if auto else "green")

    def cmd_config(self, _):
        p = self.cfg["provider"]
        rows = [("Agente", self.agent.agent_def["name"]), ("Proveedor", p),
                ("Modelo", config.get_model(self.cfg, p)), ("Tema", theme.name()),
                ("Animación", self.cfg.get("viz_style", "neural")),
                ("Permisos", self.cfg.get("permission_mode", "ask")),
                ("Archivo", str(config.CONFIG_FILE))]
        for k, v in rows:
            t = Text(f"  {k:<10} ", "grey50")
            t.append(v)
            self.console.print(t)

    def cmd_help(self, _):
        for c, d in HELP:
            t = Text(f"  {c:<26}", f"bold {self.accent()}")
            t.append(d, "grey70")
            self.console.print(t)

    def cmd_clear(self, _):
        self.agent.reset()
        self.console.clear()
        self.header()

    def handle(self, line: str) -> bool:
        """Devuelve False para salir."""
        cmd, _, arg = line[1:].partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if cmd in ("exit", "quit", "salir", "q"):
            return False
        fn = getattr(self, "cmd_" + cmd.replace("-", "_"), None)
        if fn:
            fn(arg)
        else:
            self.say(f"Comando desconocido: /{cmd}. Usa /help", theme.t()["error"])
        return True

    # ---------- bucle principal ----------
    def make_prompt(self):
        try:
            from prompt_toolkit import PromptSession
            from prompt_toolkit.formatted_text import ANSI
            from prompt_toolkit.history import FileHistory
        except ImportError:
            return lambda: input("❯ ")
        config.HOME.mkdir(parents=True, exist_ok=True)
        session = PromptSession(history=FileHistory(str(config.HISTORY_FILE)))

        def ask():
            hexc = self.accent().lstrip("#")
            if len(hexc) == 6:
                r, g, b = (int(hexc[i:i + 2], 16) for i in (0, 2, 4))
                return session.prompt(ANSI(f"\x1b[1;38;2;{r};{g};{b}m❯\x1b[0m "))
            return session.prompt("❯ ")
        return ask

    def repl(self):
        self.header()
        ask = self.make_prompt()
        while True:
            try:
                line = ask().strip()
            except KeyboardInterrupt:
                continue
            except EOFError:
                break
            if not line:
                continue
            if line.startswith("/"):
                if not self.handle(line):
                    break
                continue
            self.agent.run(line)
            self.console.print()
        self.say("¡Hasta pronto! 🐙")


def main():
    ap = argparse.ArgumentParser(prog="deskraken", description="Deskraken AI — agente de IA para tu terminal")
    ap.add_argument("prompt", nargs="*", help="Pregunta directa (sin entrar al modo interactivo)")
    ap.add_argument("-a", "--agent", help="Agente a usar (general, ciberseguridad, trading…)")
    ap.add_argument("-p", "--provider", help="Proveedor (openrouter, groq, gemini, ollama…)")
    ap.add_argument("-m", "--model", help="Modelo")
    ap.add_argument("-t", "--theme", help="Tema de colores")
    ap.add_argument("--viz", choices=list(STYLES), help="Estilo de animación")
    ap.add_argument("--yolo", action="store_true", help="No pedir permiso para acciones")
    ap.add_argument("-v", "--version", action="version", version=f"Deskraken AI {__version__}")
    args = ap.parse_args()
    app = App(args)
    if args.prompt:
        app.agent.run(" ".join(args.prompt))
        return
    if not sys.stdin.isatty():
        piped = sys.stdin.read().strip()
        if piped:
            app.agent.run(piped)
        return
    app.repl()


if __name__ == "__main__":
    main()
