"""Herramientas que el agente puede usar en tu terminal."""
import concurrent.futures
import fnmatch
import json
import os
import re
import shutil
import socket
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

MAX_OUT = 20000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache"}

# Herramientas que cambian algo o lanzan tráfico activo: piden permiso en modo "ask"
DANGEROUS = {"bash", "write_file", "edit_file", "port_scan", "nmap_scan", "nuclei_scan",
             "machine_inventory", "machine_status"}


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
    _fn("http_request", "Hace una petición HTTP(S) y devuelve estado, cabeceras y cuerpo. "
        "Útil para APIs, pruebas de seguridad y comprobar servicios.",
        {"method": {"type": "string", "description": "GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS"},
         "url": {"type": "string"},
         "headers": {"type": "object", "description": "Cabeceras HTTP adicionales"},
         "body": {"type": "string", "description": "Cuerpo de la petición"},
         "json_body": {"type": "object", "description": "Cuerpo JSON (alternativa a body)"},
         "timeout": {"type": "integer", "description": "Segundos (por defecto 20)"},
         "follow_redirects": {"type": "boolean"}},
        ["url"]),
    _fn("crawl_site", "Rastrea un sitio y devuelve URLs, formularios y enlaces del mismo host.",
        {"url": {"type": "string"}, "max_pages": {"type": "integer"},
         "same_host": {"type": "boolean"}},
        ["url"]),
    _fn("port_scan", "Escanea puertos TCP de un host (connect scan, sin privilegios).",
        {"host": {"type": "string", "description": "Host o URL"},
         "ports": {"type": "string", "description": "Ej: 22,80,443,8000-8100"},
         "timeout": {"type": "number", "description": "Timeout por puerto en segundos"}},
        ["host"]),
    _fn("dns_lookup", "Resuelve A/AAAA y consulta MX/TXT/NS si `dig` está disponible.",
        {"host": {"type": "string"}}, ["host"]),
    _fn("nmap_scan", "Ejecuta nmap (connect scan) sobre un host. Requiere nmap instalado.",
        {"target": {"type": "string"}, "ports": {"type": "string"},
         "top_ports": {"type": "integer"}, "timeout": {"type": "integer"}},
        ["target"]),
    _fn("nuclei_scan", "Ejecuta nuclei y devuelve coincidencias (no verificadas). "
        "Requiere nuclei y plantillas instaladas.",
        {"target": {"type": "string"}, "severity": {"type": "string"},
         "timeout": {"type": "integer"}},
        ["target"]),
    _fn("machine_inventory", "Inventario real de máquinas ya trabajadas: estado guardado, "
        "flags, puertos, CVEs y rutas de notas. No inventa objetivos.",
        {"verify": {"type": "boolean", "description": "Comprobar DNS/TCP/HTTP (tráfico activo)"},
         "status": {"type": "string", "description": "Filtrar por resolved/partial/in_progress/blocked"},
         "limit": {"type": "integer"}},
        []),
    _fn("machine_status", "Comprueba si una máquina guardada sigue viva y muestra su estado "
        "guardado frente al estado real.",
        {"query": {"type": "string", "description": "Nombre, IP o hostname"},
         "verify": {"type": "boolean", "description": "Comprobar alcanzabilidad (por defecto true)"}},
        ["query"]),
    _fn("cve_lookup", "Busca CVE, exploits de Exploit-DB, advisories/PoCs de GitHub y resultados "
        "web para un producto y versión. Devuelve contexto, no hallazgos verificados.",
        {"product": {"type": "string"}, "version": {"type": "string"},
         "web": {"type": "boolean"}, "limit": {"type": "integer"}},
        ["product"]),
    _fn("web_search", "Busca en la web (DuckDuckGo vía Jina Reader) información sobre "
        "vulnerabilidades, CVEs, exploits o zero-days.",
        {"query": {"type": "string"}, "limit": {"type": "integer"}},
        ["query"]),
    _fn("playbook_lookup", "Busca playbooks de explotación por texto, servicio, tecnología, "
        "CVE o puerto. Con `id` devuelve los pasos completos.",
        {"query": {"type": "string"}, "id": {"type": "string"},
         "services": {"type": "string"}, "tech": {"type": "string"},
         "cve": {"type": "string"}, "ports": {"type": "string"},
         "steps": {"type": "boolean"}},
        []),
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
        "http_request": lambda: f"HTTP({a.get('method', 'GET')} {short(str(a.get('url', '')), 80)})",
        "crawl_site": lambda: f"Crawl({short(str(a.get('url', '')), 70)})",
        "port_scan": lambda: f"PortScan({a.get('host', '')} {a.get('ports', 'top')})",
        "dns_lookup": lambda: f"DNS({a.get('host', '')})",
        "nmap_scan": lambda: f"Nmap({a.get('target', '')})",
        "nuclei_scan": lambda: f"Nuclei({short(str(a.get('target', '')), 70)})",
        "machine_inventory": lambda: f"Machines(verify={a.get('verify', False)})",
        "machine_status": lambda: f"MachineStatus({short(str(a.get('query', '')), 60)})",
        "cve_lookup": lambda: f"CVE({short(str(a.get('product', '')), 40)} {a.get('version', '')})",
        "web_search": lambda: f"WebSearch({short(str(a.get('query', '')), 60)})",
        "playbook_lookup": lambda: f"Playbooks({short(str(a.get('id') or a.get('query', '')), 60)})",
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


def http_request(url: str, method: str = "GET", headers=None, body: str = None,
                 json_body=None, timeout: int = 20, follow_redirects: bool = False) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return "Error: la URL debe empezar por http:// o https://"
    if isinstance(headers, str):
        try:
            headers = json.loads(headers)
        except ValueError:
            headers = {}
    if isinstance(json_body, str):
        try:
            json_body = json.loads(json_body)
        except ValueError:
            pass
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=10), verify=True,
                          follow_redirects=bool(follow_redirects), trust_env=False) as client:
            r = client.request(method.upper(), url, headers=headers or {},
                               content=body.encode() if isinstance(body, str) and json_body is None else None,
                               json=json_body if json_body is not None else None)
            out = [f"HTTP {r.status_code} {r.url} ({r.elapsed.total_seconds():.2f}s)"]
            for k, v in r.headers.items():
                out.append(f"{k}: {v}")
            text = r.text
            out.append("")
            out.append(text[:50000])
            if len(text) > 50000:
                out.append(f"... [recortado, {len(text) - 50000} caracteres más]")
            return _clip("\n".join(out))
    except httpx.TimeoutException:
        return f"Error: timeout tras {timeout}s"
    except httpx.HTTPError as e:
        return f"Error: {type(e).__name__}: {e}"
    except Exception as e:  # noqa: BLE001
        return f"Error: {type(e).__name__}: {e}"


class _MiniParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self._title, self.links, self.forms = "", False, [], []
        self._form = None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title":
            self._title = True
        elif tag in ("a", "link", "script", "img", "iframe"):
            v = a.get("href") or a.get("src")
            if v:
                self.links.append(v)
        elif tag == "form":
            self._form = {"action": a.get("action", ""), "method": (a.get("method") or "GET").upper(),
                          "inputs": []}
            self.forms.append(self._form)
        elif tag in ("input", "textarea", "select") and self._form is not None:
            self._form["inputs"].append({"name": a.get("name", ""),
                                         "type": (a.get("type") or tag).lower()})

    def handle_endtag(self, tag):
        if tag == "title":
            self._title = False
        elif tag == "form":
            self._form = None

    def handle_data(self, data):
        if self._title:
            self.title += data


def crawl_site(url: str, max_pages: int = 20, same_host: bool = True) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https"):
        return "Error: la URL debe empezar por http:// o https://"
    host = p.hostname or ""
    queue, seen, pages, forms = [url], set(), [], []
    try:
        with httpx.Client(timeout=15, verify=True, follow_redirects=True, trust_env=False) as client:
            while queue and len(pages) < max(1, min(60, int(max_pages or 20))):
                current = queue.pop(0)
                if current in seen:
                    continue
                seen.add(current)
                try:
                    r = client.get(current)
                except httpx.HTTPError:
                    continue
                ctype = r.headers.get("content-type", "")
                if "html" not in ctype and not r.text.lstrip().lower().startswith(("<!doctype", "<html")):
                    pages.append(f"{current} -> HTTP {r.status_code} ({ctype.split(';')[0]})")
                    continue
                parser = _MiniParser()
                try:
                    parser.feed(r.text or "")
                except Exception:  # noqa: BLE001
                    pass
                pages.append(f"{current} -> HTTP {r.status_code} · {parser.title.strip()[:80]}")
                for f in parser.forms:
                    action = urljoin(current, f.get("action") or current)
                    fields = ", ".join(i["name"] for i in f["inputs"] if i.get("name"))
                    forms.append(f"{f['method']} {action} [{fields}]")
                for raw in parser.links:
                    nxt = urljoin(current, raw).split("#", 1)[0]
                    q = urlparse(nxt)
                    if q.scheme not in ("http", "https"):
                        continue
                    if same_host and (q.hostname or "").lower() != host.lower():
                        continue
                    if re.search(r"\.(png|jpe?g|gif|svg|css|woff2?|ico|mp4|pdf)$", q.path, re.I):
                        continue
                    if nxt not in seen:
                        queue.append(nxt)
    except Exception as e:  # noqa: BLE001
        return f"Error: {type(e).__name__}: {e}"
    out = [f"Páginas rastreadas: {len(pages)}"]
    out.extend(f"- {x}" for x in pages)
    out.append("\nFormularios:")
    out.extend(f"- {x}" for x in forms) if forms else out.append("- (ninguno)")
    return _clip("\n".join(out))


def _parse_ports(spec: str):
    ports = set()
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            try:
                a, b = part.split("-", 1)
                ports.update(range(int(a), min(int(b), int(a) + 5000) + 1))
            except ValueError:
                continue
        elif part.isdigit():
            ports.add(int(part))
    return sorted(p for p in ports if 0 < p < 65536)


def port_scan(host: str, ports: str = "22,80,443,3000,5000,8000,8080,8443", timeout: float = 1.0) -> str:
    if "://" in host:
        host = urlparse(host).hostname or host
    plist = _parse_ports(ports)[:2000]
    if not plist:
        return "Error: lista de puertos vacía"
    open_ports = []

    def probe(port):
        try:
            with socket.create_connection((host, port), timeout=max(0.2, float(timeout))):
                return port
        except OSError:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(64, len(plist))) as ex:
        for p in ex.map(probe, plist):
            if p:
                open_ports.append(p)
    if not open_ports:
        return f"Sin puertos abiertos en {host} ({len(plist)} probados)"
    rows = []
    for p in sorted(open_ports):
        try:
            svc = socket.getservbyport(p, "tcp")
        except OSError:
            svc = "?"
        rows.append(f"{p}/tcp open {svc}")
    return f"Puertos abiertos en {host}:\n" + "\n".join(rows)


def dns_lookup(host: str) -> str:
    if "://" in host:
        host = urlparse(host).hostname or host
    out = [f"DNS para {host}"]
    try:
        infos = socket.getaddrinfo(host, None)
        addrs = sorted({x[4][0] for x in infos})
        out.append("A/AAAA: " + ", ".join(addrs))
    except OSError as e:
        out.append(f"A/AAAA: error ({e})")
    if shutil.which("dig"):
        for rtype in ("MX", "TXT", "NS", "CNAME"):
            try:
                p = subprocess.run(["dig", "+short", host, rtype], capture_output=True,
                                   text=True, timeout=10, errors="replace")
                val = (p.stdout or "").strip()
                if val:
                    out.append(f"{rtype}:\n{val[:2000]}")
            except (OSError, subprocess.TimeoutExpired):
                continue
    return "\n".join(out)


def nmap_scan(target: str, ports: str = "", top_ports: int = 100, timeout: int = 180) -> str:
    exe = shutil.which("nmap")
    if not exe:
        return "Error: nmap no está instalado"
    if "://" in target:
        target = urlparse(target).hostname or target
    cmd = [exe, "-sT", "-Pn", "-T4", "--open", "-oG", "-"]
    if ports:
        cmd += ["-p", ports]
    else:
        cmd += ["--top-ports", str(max(1, min(1000, int(top_ports or 100))))]
    cmd.append(target)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
        return _clip((p.stdout or "") + ("\n" + p.stderr if p.stderr else ""))
    except subprocess.TimeoutExpired:
        return f"Error: nmap superó {timeout}s"
    except OSError as e:
        return f"Error: {e}"


def nuclei_scan(target: str, severity: str = "critical,high,medium", timeout: int = 300) -> str:
    exe = shutil.which("nuclei")
    if not exe:
        return "Error: nuclei no está instalado"
    # Sin plantillas locales, nuclei puede quedarse intentando actualizarse.
    try:
        check = subprocess.run([exe, "-tl"], capture_output=True, text=True,
                               timeout=30, errors="replace")
        if not (check.stdout or "").strip():
            return ("nuclei no tiene plantillas instaladas. "
                    "Ejecuta `nuclei -update-templates` y vuelve a intentarlo.")
    except (OSError, subprocess.TimeoutExpired):
        return "Error: no se pudo comprobar el catálogo de plantillas de nuclei"
    cmd = [exe, "-u", target, "-jsonl", "-silent", "-no-color",
           "-severity", severity, "-rate-limit", "20", "-timeout", "10", "-retries", "1"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired:
        return f"Error: nuclei superó {timeout}s"
    except OSError as e:
        return f"Error: {e}"
    rows = []
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        info = item.get("info", {}) or {}
        rows.append(f"[{info.get('severity', '?')}] {info.get('name') or item.get('template-id')} "
                    f"-> {item.get('matched-at') or item.get('host')} (no verificado)")
        if len(rows) >= 100:
            break
    if not rows:
        return "nuclei no devolvió coincidencias.\n" + (p.stderr or "")[:1000]
    return "\n".join(rows)


def machine_inventory(verify: bool = False, status: str = "", limit: int = 40) -> str:
    from .pentest import machines as mm
    rows = mm.discover_machines()
    if status:
        rows = [m for m in rows if m.status == status]
    if verify:
        mm.verify_machines(rows, timeout=1.5, workers=8)
    if not rows:
        return "No hay máquinas guardadas en el inventario."
    lines = [f"Máquinas: {len(rows)}"]
    for m in rows[:max(1, min(80, int(limit or 40)))]:
        flags = ("U" if m.has_user_flag else "-") + ("R" if m.has_root_flag else "-")
        live = m.live_verdict() if m.reachability else "sin comprobar"
        lines.append(
            f"- {m.name} | {m.ip or m.target or '—'} | guardado={m.saved_verdict()} "
            f"| flags={flags} | vivo={live} | fase={m.phase or '—'}"
            + (f" | CVE={','.join(m.cves[:4])}" if m.cves else ""))
    return _clip("\n".join(lines))


def machine_status(query: str, verify: bool = True) -> str:
    from .pentest import machines as mm
    inventory = mm.discover_machines()
    m = mm.find_machine(inventory, query)
    if not m:
        names = ", ".join(x.name for x in inventory[:15])
        return f"No se encontró '{query}'. Ejemplos: {names or '(inventario vacío)'}"
    if verify:
        mm.check_reachability(m, timeout=1.5)
    r = m.reachability or {}
    lines = [
        f"Máquina: {m.name}",
        f"Objetivo: {m.target or m.ip or '—'}",
        f"Estado guardado: {m.saved_verdict()}",
        f"Estado en vivo: {m.live_verdict()}",
        f"Fase: {m.phase or '—'} · actualizado: {m.updated_at or '—'}",
        f"Flags: user={m.has_user_flag} root={m.has_root_flag}",
        f"Hostnames: {', '.join(m.hostnames[:8]) or '—'}",
        f"Puertos guardados: {', '.join(map(str, m.open_ports[:20])) or '—'}",
        f"Puertos vivos: {', '.join(map(str, (r.get('open_ports') or [])[:20])) or '—'}",
        f"CVEs en notas: {', '.join(m.cves) or '—'}",
        f"Rutas: {', '.join(m.paths[:4]) or '—'}",
    ]
    if m.blocked:
        lines.append(f"Bloqueo: {m.blocked}")
    if m.next_step:
        lines.append(f"Siguiente paso: {m.next_step}")
    if r.get("error"):
        lines.append(f"Incidencia: {r['error']}")
    return _clip("\n".join(lines))


def cve_lookup(product: str, version: str = "", web: bool = True, limit: int = 10) -> str:
    from .pentest import intel
    data = intel.lookup_product(product, version, web=bool(web),
                                limit=max(1, min(30, int(limit or 10))))
    return _clip(intel.intel_markdown(data))


def web_search(query: str, limit: int = 6) -> str:
    from .pentest import intel
    rows = intel.web_search(query, limit=max(1, min(15, int(limit or 6))))
    if not rows:
        return "Sin resultados (buscador bloqueado o consulta vacía)."
    lines = []
    for r in rows:
        lines.append(f"- {r.get('title', '')}\n  {r.get('url', '')}\n  {r.get('snippet', '')[:240]}")
    return _clip("\n".join(lines))


def playbook_lookup(query: str = "", id: str = "", services: str = "",
                    tech: str = "", cve: str = "", ports: str = "",
                    steps: bool = False) -> str:
    from .pentest import playbooks
    all_pbs = playbooks.load_playbooks()
    if id:
        pb = playbooks.get(all_pbs, id)
        if not pb:
            return f"No existe el playbook '{id}'."
        lines = [f"{pb.id} — {pb.title}", f"Severidad: {pb.severity}",
                 f"Prerrequisitos: {pb.prerequisites or '—'}"]
        for label, items in (("Detección", pb.detection), ("Explotación", pb.exploitation)):
            if items:
                lines.append(f"\n{label}:")
                for i, step in enumerate(items, 1):
                    lines.append(f"{i}. [{step.get('risk', 'safe')}] {step.get('title', '')}")
                    if steps:
                        lines.append(step.get("command", "")[:2500])
        if pb.verification:
            lines.append(f"\nVerificación: {pb.verification}")
        if pb.cleanup:
            lines.append(f"Limpieza: {pb.cleanup}")
        return _clip("\n".join(lines))
    svc = [x.strip() for x in (services or "").split(",") if x.strip()]
    tc = [x.strip() for x in (tech or "").split(",") if x.strip()]
    cv = [x.strip() for x in (cve or "").split(",") if x.strip()]
    pl = [int(x) for x in (ports or "").split(",") if x.strip().isdigit()]
    if any((svc, tc, cv, pl)):
        rows = playbooks.match_playbooks(all_pbs,
                                         services=[{"name": x, "service": x} for x in svc],
                                         techs=tc, cves=cv, ports=pl)
    else:
        rows = [{"playbook": pb, "score": 0, "reasons": []} for pb in all_pbs]
    q = (query or "").strip().lower()
    if q:
        rows = [r for r in rows if q in r["playbook"].id.lower() or q in r["playbook"].title.lower()
                or any(q in t.lower() for t in r["playbook"].tags)]
    lines = [f"Playbooks encontrados: {len(rows)}"]
    for r in rows[:20]:
        pb = r["playbook"]
        lines.append(f"- {pb.id} | {pb.title} | {pb.severity} | {', '.join(pb.cves) or '—'}")
    if steps and len(rows) == 1:
        lines.append("\n" + playbook_lookup(id=rows[0]["playbook"].id, steps=True))
    return _clip("\n".join(lines))


FUNCS = {"bash": bash, "read_file": read_file, "write_file": write_file,
         "edit_file": edit_file, "list_dir": list_dir, "grep": grep,
         "http_request": http_request, "crawl_site": crawl_site, "port_scan": port_scan,
         "dns_lookup": dns_lookup, "nmap_scan": nmap_scan, "nuclei_scan": nuclei_scan,
         "machine_inventory": machine_inventory, "machine_status": machine_status,
         "cve_lookup": cve_lookup, "web_search": web_search,
         "playbook_lookup": playbook_lookup}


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
