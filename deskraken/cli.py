"""Interfaz de consola de Deskraken AI."""
import argparse
import os
import sys

from rich.console import Console
from rich.text import Text

from . import __version__, agents, config, integrations, providers
from .agent import Agent
from .ui import render, theme
from .ui.neural import STYLES
from .ui.slash import COMMANDS, CompleteStyle, SlashCompleter, menu_style

HELP = [(f"/{name} {usage}".rstrip(), desc) for name, usage, desc in COMMANDS]


class App:
    def __init__(self, args):
        self.console = Console(highlight=False)
        self.cfg = config.load()
        self.startup_note = None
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
        if not args.provider:
            self._auto_provider()
        theme.set_theme(self.cfg.get("theme", "kraken"))
        self.all_agents = agents.load_all()
        name = args.agent or self.cfg.get("agent") or "general"
        self.agent = Agent(self.cfg, self.console, self.all_agents.get(name) or self.all_agents["general"])

    def _auto_provider(self):
        """Si el proveedor actual no tiene clave, usa una credencial de OpenCode.

        La elección es sólo en memoria: no se guarda en config.json. Así el
        usuario puede probar Deskraken al instante con las claves que ya tiene
        en OpenCode, y sigue pudiendo fijar su favorito con /provider.
        """
        current = self.cfg.get("provider", "demo")
        if config.get_key(self.cfg, current):
            return
        for name in ("nvidia", "google", "opencode", "deepseek", "xai", "groq"):
            if not config.get_key(self.cfg, name):
                continue
            self.cfg["provider"] = name
            if not self.cfg.get("models", {}).get(name):
                self.cfg.setdefault("models", {})[name] = (
                    integrations.default_model(name) or config.get_model(self.cfg, name))
            self.startup_note = (f"OpenCode detectado: usando {name} · "
                                 f"{config.get_model(self.cfg, name)}. "
                                 "Cámbialo con /provider o /model.")
            return

    # ---------- modelos ----------
    def current_models(self):
        """Modelos del proveedor actual (catálogo OpenCode, sin red)."""
        return integrations.models_for(self.cfg["provider"])

    def model_tag(self, provider=None, model=None):
        info = integrations.model_info(provider or self.cfg["provider"],
                                       model or config.get_model(self.cfg, provider or self.cfg["provider"]))
        if not info:
            return ""
        tags = []
        if info.get("free") is True:
            tags.append("gratis")
        elif info.get("free") is False and info.get("input_price") is not None:
            tags.append(f"${info['input_price']:g}/${info['output_price']:g}")
        if info.get("tools"):
            tags.append("tools")
        return " · ".join(tags)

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
        model = config.get_model(self.cfg, prov)
        t = Text("  ")
        t.append(f"{a['icon']} {a['title']}", f"bold {self.accent()}")
        t.append(f"  ·  {prov} · {model}", "grey62")
        tag = self.model_tag(prov, model)
        if tag:
            t.append(f"  ·  {tag}", "green" if "gratis" in tag else "grey50")
        source = config.key_source(self.cfg, prov)
        if config.needs_key(self.cfg, prov) and not config.get_key(self.cfg, prov):
            t.append("  ·  sin API key", theme.t()["error"])
        elif source:
            t.append(f"  ·  key:{source}", "grey42")
        if self.cfg.get("permission_mode") == "auto":
            t.append("  ·  YOLO", "bold yellow")
        self.console.print(t)

    def header(self):
        render.banner(self.console, __version__)
        self.status_line()
        self.say(f"  {os.getcwd()}", "grey42")
        self.say("  /help comandos · escribe / para el menú · /exit salir\n", "grey50")
        if self.startup_note:
            self.say(f"  ⚡ {self.startup_note}", "yellow")
            self.startup_note = None

    # ---------- comandos ----------
    def cmd_pentest(self, arg):
        if not arg:
            return self.say("Uso: /pentest <url> [--repo ./codigo] [--llm] [--yes] … "
                            "(o `dk pentest <url>` desde la terminal)", "grey70")
        import shlex
        from .pentest.cli import main as pentest_main
        try:
            argv = shlex.split(arg)
        except ValueError as e:
            return self.say(f"Argumentos inválidos: {e}", theme.t()["error"])
        try:
            code = pentest_main(argv)
        except SystemExit as e:  # argparse
            code = int(e.code or 0)
        if code == 0:
            self.say("  Evaluación finalizada. El informe está en el workspace indicado.", "grey54")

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
        if not self.cfg.get("models", {}).get(name):
            self.agent.set_model(integrations.default_model(name)
                                 or config.get_model(self.cfg, name))
        self.save()
        self.status_line()
        env = provs[name].get("env")
        if config.needs_key(self.cfg, name) and not config.get_key(self.cfg, name):
            env_hint = ""
            if isinstance(env, str):
                env_hint = f"  (o export {env}=...)"
            elif isinstance(env, list) and env:
                env_hint = f"  (o export {env[0]}=...)"
            self.say(f"  Falta la clave: /key {name} TU_CLAVE{env_hint}", "yellow")

    def _fetch_models(self, filt=""):
        """Modelos del proveedor actual como dicts {id, free, tools, ...}.

        Primero usa el catálogo cacheado de OpenCode (sin red). Si el proveedor
        no está en OpenCode, consulta su endpoint /models como antes.
        """
        filt = (filt or "").strip()
        refresh = filt.lower() in ("--refresh", "refresh")
        integrations.catalog(refresh=refresh)
        items = integrations.models_for(self.cfg["provider"])
        if not items:
            with self.console.status("Consultando modelos…"):
                names = self.agent.provider.list_models()
            items = [{"id": n, "name": n, "free": None, "tools": None, "context": None}
                     for n in names]
        if filt and not refresh:
            low = filt.lower()
            if low == "free":
                items = [m for m in items if m.get("free") is True]
            elif low in ("paid", "pago"):
                items = [m for m in items if m.get("free") is False]
            elif low == "tools":
                items = [m for m in items if m.get("tools")]
            elif low not in ("all", "todos"):
                items = [m for m in items
                         if low in (m.get("id") or "").lower()
                         or low in (m.get("name") or "").lower()]
        return items

    def _model_tags(self, m):
        tags = []
        if m.get("free") is True:
            tags.append("gratis")
        elif m.get("free") is False:
            if m.get("input_price") is not None:
                tags.append(f"${m['input_price']:g}/${m['output_price']:g}")
            else:
                tags.append("de pago")
        if m.get("tools"):
            tags.append("tools")
        if m.get("context"):
            tags.append(f"{m['context'] // 1000}k ctx")
        if m.get("status") == "deprecated":
            tags.append("deprecado")
        return " · ".join(tags)

    def cmd_models(self, arg):
        try:
            models = self._fetch_models(arg.strip())
        except Exception as e:  # noqa: BLE001
            return self.say(f"No se pudo listar: {e}", theme.t()["error"])
        if not models:
            return self.say("No hay modelos para este filtro. Prueba /models all o /import.",
                            "grey50")
        prov = self.cfg["provider"]
        for m in models[:120]:
            ident = m.get("id") or m.get("name") or ""
            t = Text(f"  {ident:<44} ")
            tags = self._model_tags(m)
            t.append(tags or m.get("name") or "", "green" if "gratis" in tags else "grey50")
            self.console.print(t)
        if len(models) > 120:
            self.say(f"  … y {len(models) - 120} más (usa un filtro: /models free)", "grey50")
        updated = integrations.catalog_updated()
        extra = f" · catálogo {updated}" if updated and integrations.models_for(prov) else ""
        self.say(f"  {len(models)} modelos de {prov}{extra}. Elige con /model <nombre>", "grey50")

    def cmd_model(self, arg):
        arg = (arg or "").strip()
        if not arg:
            try:
                models = self.current_models() or self._fetch_models()
            except Exception as e:  # noqa: BLE001
                return self.say(f"No se pudo listar ({e}). Usa /model <nombre>", theme.t()["error"])
            if not models:
                return self.say("No hay catálogo todavía. Usa /import o /model <nombre>.")
            opts = [(m.get("id") or m.get("name"),
                     f"{m.get('id') or m.get('name')}  {self._model_tags(m)}")
                    for m in models[:60]]
            arg = self.pick("Elige modelo:", opts)
            if not arg:
                return
        prov = self.cfg["provider"]
        ids = {m.get("id") for m in integrations.models_for(prov)}
        if arg.startswith(prov + "/"):
            candidate = arg[len(prov) + 1:]
            # nvidia y otros usan IDs con el prefijo del fabricante
            # ("nvidia/nemotron…"): sólo quita el prefijo del proveedor si el
            # resto es el ID real del catálogo, no si el ID ya lo incluye.
            if candidate and arg not in ids and (candidate in ids or not ids):
                arg = candidate
        self.agent.set_model(arg)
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

    def _import_opencode(self):
        if not integrations.available():
            return self.say("No encuentro el binario de OpenCode. Instálalo o define OPENCODE_BIN.",
                            theme.t()["error"])
        integrations.clear_cache()
        with self.console.status("Leyendo credenciales y catálogo de OpenCode…"):
            creds = integrations.credentials(refresh=True)
            result = integrations.refresh_models()
        if not creds:
            return self.say("OpenCode no tiene credenciales activas. Usa `opencode auth login`.",
                            theme.t()["error"])
        names = ", ".join(f"{p} ({c.get('kind')})" for p, c in sorted(creds.items()))
        self.say(f"  ✓ Credenciales de OpenCode: {len(creds)} · {names}", "green")
        if result.get("ok"):
            counts = integrations.provider_count()
            free = sum(1 for m in result["models"] if m.get("free") is True)
            detail = " · ".join(f"{p}:{n}" for p, n in sorted(counts.items()))
            self.say(f"  ✓ Catálogo: {result['count']} modelos ({free} gratis) · {detail}", "green")
            self.say(f"  ✓ Cache: {integrations.CACHE_FILE}", "grey50")
        else:
            self.say(f"  ✖ No se pudo leer `opencode models`: {result.get('error')}",
                     theme.t()["error"])

    def cmd_import(self, _):
        self._import_opencode()
        self.status_line()

    def cmd_sync(self, _):
        self.cmd_import("")

    def cmd_opencode(self, arg):
        action = (arg or "").strip().lower()
        if action in ("refresh", "sync", "import", "--refresh"):
            return self.cmd_import("")
        if action in ("probe", "test", "probar"):
            rows = integrations.probe()
            if not rows:
                return self.say("No hay credenciales de OpenCode para probar.", "yellow")
            for row in rows:
                if row.get("ok"):
                    extra = f"{row.get('models')} modelos" if row.get("models") else "OK"
                    self.say(f"  ✓ {row['provider']:<9} HTTP {row.get('status')} · {extra}", "green")
                else:
                    err = (row.get("error") or "sin detalle")[:120]
                    self.say(f"  ✖ {row['provider']:<9} {err}", "red")
            self.say("  HTTP 200 = clave aceptada; el saldo o límite se comprueba al usar el modelo.",
                     "grey50")
            return
        summary = integrations.summary()
        self.say("  OpenCode", f"bold {self.accent()}")
        if not summary["available"]:
            self.say("  ✖ binario no encontrado (OPENCODE_BIN)", "red")
        else:
            self.say(f"  binario: {summary['binary']}", "grey50")
        creds = summary["credentials"]
        if not creds:
            self.say("  sin credenciales. Ejecuta `opencode auth login` y luego /import.", "yellow")
        for row in creds:
            state = "expirada" if row.get("expired") else "activa"
            self.say(f"    {row['provider']:<9} {row['kind']:<5} {state:<9} {row['label']}", "grey70")
        self.say(f"  catálogo: {summary['count']} modelos · {summary['updated'] or 'sin datos'}",
                 "grey70")
        for name in integrations.PROVIDER_NAMES:
            info = summary["providers"].get(name, {})
            key = "✓" if info.get("credential") else "·"
            self.say(f"    {key} {name:<9} {info.get('models', 0):>2} modelos · "
                     f"{info.get('base_url')}", "grey54")
        self.say("  /import refresca · /opencode probe prueba cada clave", "grey50")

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
                ("Modelo", config.get_model(self.cfg, p)),
                ("Clave", config.key_source(self.cfg, p) or "sin clave"),
                ("OpenCode", f"{len(integrations.models())} modelos · "
                             f"{len(integrations.credentials())} credenciales"),
                ("Tema", theme.name()),
                ("Animación", self.cfg.get("viz_style", "neural")),
                ("Permisos", self.cfg.get("permission_mode", "ask")),
                ("Archivo", str(config.CONFIG_FILE))]
        for k, v in rows:
            t = Text(f"  {k:<10} ", "grey50")
            t.append(str(v))
            self.console.print(t)

    def cmd_help(self, _):
        for c, d in HELP:
            t = Text(f"  {c:<32}", f"bold {self.accent()}")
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
        session = PromptSession(
            history=FileHistory(str(config.HISTORY_FILE)),
            completer=SlashCompleter(self),
            complete_while_typing=True,
            complete_style=CompleteStyle.COLUMN,
            reserve_space_for_menu=10,
            style=menu_style(self.accent()),
        )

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
    if sys.argv[1:2] == ["pentest"]:
        from .pentest.cli import main as pentest_main
        raise SystemExit(pentest_main(sys.argv[2:]))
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
