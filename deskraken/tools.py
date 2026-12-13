"""Herramientas que el agente puede usar en tu terminal."""
import fnmatch
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

MAX_OUT = 20000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache"}

# Herramientas que cambian algo: piden permiso en modo "ask"
DANGEROUS = {"bash", "write_file", "edit_file"}


def _fn(name, desc, props, required):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props, "required": required}}}


SPECS = [
    _fn("bash", "Ejecuta un comando en la terminal (bash) y devuelve stdout/stderr.",
        {"command": {"type": "string", "description": "Comando a ejecutar"},
         "timeout": {"type": "integer", "description": "Segundos máximos (por defecto 120)"}},
        ["command"]),
    _fn("read_file", "Lee un archivo de texto con números de línea.",
        {"path": {"type": "string"},
         "offset": {"type": "integer", "description": "Línea inicial (1 = primera)"},
         "limit": {"type": "integer", "description": "Máximo de líneas"}},
        ["path"]),
    _fn("write_file", "Crea o sobrescribe un archivo con el contenido dado.",
        {"path": {"type": "string"}, "content": {"type": "string"}},
        ["path", "content"]),
    _fn("edit_file", "Reemplaza un texto exacto dentro de un archivo. old_string debe ser único "
        "salvo que replace_all sea true.",
        {"path": {"type": "string"}, "old_string": {"type": "string"},
         "new_string": {"type": "string"}, "replace_all": {"type": "boolean"}},
        ["path", "old_string", "new_string"]),
    _fn("list_dir", "Lista el contenido de una carpeta.",
        {"path": {"type": "string", "description": "Carpeta (por defecto la actual)"}}, []),
    _fn("grep", "Busca una expresión regular en los archivos de una carpeta.",
        {"pattern": {"type": "string"}, "path": {"type": "string"},
         "glob": {"type": "string", "description": "Filtro de nombre, ej. *.py"}},
        ["pattern"]),
]


def _clip(text: str) -> str:
    if len(text) > MAX_OUT:
        return text[:MAX_OUT] + f"\n... [recortado, {len(text) - MAX_OUT} caracteres más]"
    return text


def describe(name: str, args: dict) -> str:
    """Encabezado corto estilo 'Bash(ls -la)'."""
    a = args or {}
    short = lambda s, n=60: (s[:n] + "…") if len(s) > n else s  # noqa: E731
    return {
        "bash": lambda: f"Bash({short(str(a.get('command', '')).replace(chr(10), ' '))})",
        "read_file": lambda: f"Read({a.get('path', '')})",
        "write_file": lambda: f"Write({a.get('path', '')})",
        "edit_file": lambda: f"Edit({a.get('path', '')})",
        "list_dir": lambda: f"List({a.get('path', '.')})",
        "grep": lambda: f"Grep(\"{short(str(a.get('pattern', '')), 30)}\" en {a.get('path', '.')})",
    }.get(name, lambda: f"{name}({short(json.dumps(a, ensure_ascii=False))})")()


def bash(command: str, timeout: int = 120) -> str:
    shell = shutil.which("bash")  # en Termux bash no está en /bin
    try:
        p = subprocess.run(command, shell=True, executable=shell, capture_output=True,
                           text=True, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired:
        return f"Error: el comando superó {timeout}s"
    out = p.stdout
    if p.stderr:
        out += ("\n" if out else "") + p.stderr
    if p.returncode != 0:
        out += f"\n[código de salida {p.returncode}]"
    return _clip(out.strip() or "(sin salida)")


def read_file(path: str, offset: int = 1, limit: int = 2000) -> str:
    p = Path(path).expanduser()
    if not p.is_file():
        return f"Error: no existe el archivo {path}"
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(1, int(offset or 1))
    chunk = lines[start - 1:start - 1 + int(limit or 2000)]
    body = "\n".join(f"{i:>5}\t{ln}" for i, ln in enumerate(chunk, start))
    return _clip(body or "(archivo vacío)")


def write_file(path: str, content: str) -> str:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Archivo escrito: {path} ({len(content.splitlines())} líneas)"


def edit_file(path: str, old_string: str, new_string: str, replace_all: bool = False) -> str:
    p = Path(path).expanduser()
    if not p.is_file():
        return f"Error: no existe el archivo {path}"
    text = p.read_text(encoding="utf-8", errors="replace")
    n = text.count(old_string)
    if n == 0:
        return "Error: old_string no se encontró en el archivo"
    if n > 1 and not replace_all:
        return f"Error: old_string aparece {n} veces; da más contexto o usa replace_all"
    p.write_text(text.replace(old_string, new_string) if replace_all
                 else text.replace(old_string, new_string, 1), encoding="utf-8")
    return f"Editado {path} ({n if replace_all else 1} reemplazo/s)"


def list_dir(path: str = ".") -> str:
    p = Path(path or ".").expanduser()
    if not p.is_dir():
        return f"Error: no existe la carpeta {path}"
    rows = []
    for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
        if e.is_dir():
            rows.append(f"{e.name}/")
        else:
            try:
                rows.append(f"{e.name}  ({e.stat().st_size} B)")
            except OSError:
                rows.append(e.name)
    return _clip("\n".join(rows) or "(carpeta vacía)")


def grep(pattern: str, path: str = ".", glob: str = None) -> str:
    try:
        rx = re.compile(pattern)
    except re.error as e:
        return f"Error: regex inválida ({e})"
    hits = []
    for root, dirs, files in os.walk(Path(path or ".").expanduser()):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if glob and not fnmatch.fnmatch(f, glob):
                continue
            fp = os.path.join(root, f)
            try:
                with open(fp, encoding="utf-8", errors="strict") as fh:
                    for i, line in enumerate(fh, 1):
                        if rx.search(line):
                            hits.append(f"{fp}:{i}: {line.rstrip()[:200]}")
                            if len(hits) >= 200:
                                return "\n".join(hits) + "\n... (límite de 200 resultados)"
            except (UnicodeDecodeError, OSError):
                continue
    return "\n".join(hits) or "Sin coincidencias"


FUNCS = {"bash": bash, "read_file": read_file, "write_file": write_file,
         "edit_file": edit_file, "list_dir": list_dir, "grep": grep}


def run(name: str, args: dict) -> str:
    fn = FUNCS.get(name)
    if not fn:
        return f"Error: herramienta desconocida '{name}'"
    try:
        return fn(**args)
    except TypeError as e:
        return f"Error: argumentos inválidos para {name} ({e})"
    except Exception as e:  # la IA debe ver el error para corregirse
        return f"Error: {type(e).__name__}: {e}"
