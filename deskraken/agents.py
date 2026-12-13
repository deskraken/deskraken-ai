"""Agentes (modos) definidos en archivos .md con un encabezado simple.

Formato:
    ---
    name: trading
    title: Analista de Trading
    icon: 📈
    theme: gold
    description: Análisis técnico, backtesting y gestión de riesgo
    ---
    (aquí va el prompt inicial del agente)

Se cargan, en este orden (los últimos reemplazan a los primeros si se llaman igual):
  1. Los incluidos en Deskraken (deskraken/agents/)
  2. Los tuyos en ~/.deskraken/agents/
  3. Los del proyecto actual en ./.deskraken/agents/
"""
from pathlib import Path

from . import config

BUILTIN_DIR = Path(__file__).parent / "agents"


def _parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
            body = parts[2].strip()
    name = meta.get("name") or path.stem
    return {
        "name": name,
        "title": meta.get("title", name.capitalize()),
        "icon": meta.get("icon", "🤖"),
        "theme": meta.get("theme"),
        "description": meta.get("description", ""),
        "prompt": body,
        "path": str(path),
    }


def load_all() -> dict:
    found = {}
    for folder in (BUILTIN_DIR, config.HOME / "agents", Path.cwd() / ".deskraken" / "agents"):
        if folder.is_dir():
            for f in sorted(folder.glob("*.md")):
                try:
                    a = _parse(f)
                    found[a["name"]] = a
                except OSError:
                    continue
    return found


TEMPLATE = """---
name: {name}
title: {title}
icon: 🤖
theme: kraken
description: Describe en una línea para qué sirve este agente
---
Eres un agente especializado en ...

## Tu misión
- ...

## Cómo trabajas
- ...

## Reglas
- ...
"""


def create_user_agent(name: str) -> Path:
    folder = config.HOME / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.md"
    if not path.exists():
        path.write_text(TEMPLATE.format(name=name, title=name.capitalize()), encoding="utf-8")
    return path
