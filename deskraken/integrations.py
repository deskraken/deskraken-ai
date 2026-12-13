"""Integración con OpenCode: credenciales, proveedores y catálogo de modelos.

OpenCode guarda sus credenciales en su propio almacén. Deskraken las lee con
``opencode auth export`` y las usa **en memoria**, sin copiarlas nunca a
``~/.deskraken/config.json``. El catálogo de modelos se obtiene de
``opencode models`` y se enriquece con los metadatos públicos de
``models.opencode.ai`` (precio, contexto, soporte de herramientas).

Nada de este módulo imprime claves. Las funciones que devuelven resúmenes
omiten siempre el valor de la credencial.
"""
from __future__ import annotations

import datetime
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from . import config

OPENCODE_BIN = os.environ.get("OPENCODE_BIN", "opencode")
CACHE_FILE = config.HOME / "opencode-models.json"
CATALOG_URL = "https://models.opencode.ai/experimental/v2.0/api.json"

# Proveedores de OpenCode que Deskraken sabe consumir. La clave es el
# integrationID de ``opencode auth list`` y también el nombre del proveedor
# en ``opencode models``.
PROVIDER_NAMES = ("deepseek", "google", "groq", "nvidia", "opencode", "xai")

PROVIDER_FALLBACK = {
    "deepseek": {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "env": ["DEEPSEEK_API_KEY"]},
    "google": {"name": "Google", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENERATIVE_AI_API_KEY"]},
    "groq": {"name": "Groq", "base_url": "https://api.groq.com/openai/v1", "env": ["GROQ_API_KEY"]},
    "nvidia": {"name": "Nvidia", "base_url": "https://integrate.api.nvidia.com/v1", "env": ["NVIDIA_API_KEY"]},
    "opencode": {"name": "OpenCode", "base_url": "https://opencode.ai/inference/openai/v1",
                 "env": ["OPENCODE_API_KEY"]},
    "xai": {"name": "xAI", "base_url": "https://api.x.ai/v1", "env": ["XAI_API_KEY"]},
}

PROVIDER_ALIASES = {"gemini": "google"}

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "deepseek": "deepseek-v4-pro",
    "google": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-120b",
    "nvidia": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "opencode": "deepseek-v4.1-flash-free",
    "xai": "grok-4.7",
}

_lock = threading.Lock()
_creds_cache = {"at": 0.0, "data": {}}
_models_cache = {"at": 0.0, "data": None}
_CREDS_TTL = 120.0
_MODELS_TTL = 300.0


# --------------------------------------------------------------------------
# OpenCode CLI
# --------------------------------------------------------------------------
def binary() -> str | None:
    return shutil.which(OPENCODE_BIN)


def available() -> bool:
    return binary() is not None


def _run(args, timeout=25):
    exe = binary()
    if not exe:
        return None
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True,
                              timeout=timeout, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def clear_cache() -> None:
    with _lock:
        _creds_cache.update(at=0.0, data={})
        _models_cache.update(at=0.0, data=None)


# --------------------------------------------------------------------------
# Credenciales
# --------------------------------------------------------------------------
def _parse_credentials(raw: str) -> dict:
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        # Algunos comandos añaden avisos antes/después del JSON.
        start = raw.find("[")
        end = raw.rfind("]")
        if start == -1 or end <= start:
            return {}
        try:
            data = json.loads(raw[start:end + 1])
        except (TypeError, ValueError):
            return {}
    if isinstance(data, dict):  # formatos antiguos: {proveedor: {...}}
        data = [{"integrationID": k, "value": v} for k, v in data.items()]
    if not isinstance(data, list):
        return {}

    out = {}
    for item in data:
        if not isinstance(item, dict) or item.get("active") is False:
            continue
        provider = str(item.get("integrationID") or "").strip().lower()
        if not provider:
            continue
        value = item.get("value")
        if isinstance(value, str):
            key, kind = value, "key"
        elif isinstance(value, dict):
            kind = str(value.get("type") or "key")
            key = value.get("key") or value.get("access")
            if not key and value.get("token"):
                key = value.get("token")
            if not key and isinstance(value.get("metadata"), dict):
                key = value["metadata"].get("access_token") or value["metadata"].get("api_key")
        else:
            continue
        if not isinstance(key, str) or not key.strip():
            continue
        expires = None
        if isinstance(value, dict):
            expires = value.get("expires") or value.get("expires_at")
        out[provider] = {
            "key": key.strip(),
            "kind": kind,
            "label": str(item.get("label") or provider),
            "expires": expires,
        }
    return out


def credentials(refresh=False) -> dict:
    """Credenciales activas de OpenCode, indexadas por proveedor.

    Devuelve ``{proveedor: {key, kind, label, expires}}``. No se persiste nada.
    """
    with _lock:
        if not refresh and _creds_cache["data"] and time.time() - _creds_cache["at"] < _CREDS_TTL:
            return dict(_creds_cache["data"])
    proc = _run(["auth", "export"], timeout=25)
    data = {}
    if proc and proc.returncode == 0 and proc.stdout.strip():
        data = _parse_credentials(proc.stdout)
    with _lock:
        _creds_cache.update(at=time.time(), data=data)
    return dict(data)


def key_for(provider: str) -> str | None:
    """Clave de OpenCode para un proveedor (sólo en memoria)."""
    provider = PROVIDER_ALIASES.get(provider, provider)
    cred = credentials().get(provider)
    return cred.get("key") if cred else None


def _expired(expires) -> bool:
    if not expires:
        return False
    try:
        if isinstance(expires, str):
            dt = datetime.datetime.fromisoformat(expires.replace("Z", "+00:00"))
            return dt < datetime.datetime.now(datetime.timezone.utc)
        stamp = float(expires)
        if stamp > 1e12:
            stamp /= 1000.0
        return stamp < time.time()
    except (TypeError, ValueError, OverflowError):
        return False


def credentials_summary() -> list:
    out = []
    for provider, cred in sorted(credentials().items()):
        out.append({
            "provider": provider,
            "label": cred.get("label") or provider,
            "kind": cred.get("kind") or "key",
            "expires": cred.get("expires"),
            "expired": _expired(cred.get("expires")),
        })
    return out


def credential_providers() -> list:
    return [row["provider"] for row in credentials_summary()]


# --------------------------------------------------------------------------
# Catálogo de modelos
# --------------------------------------------------------------------------
def _parse_models_output(raw: str) -> list:
    out = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "/" not in line:
            continue
        provider, model = line.split("/", 1)
        if not provider or not model:
            continue
        out.append({"provider": provider, "id": model, "full": line})
    return out


def _number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _model_metadata(meta: dict) -> dict:
    if not isinstance(meta, dict):
        return {}
    limit = meta.get("limit") or {}
    cost = meta.get("cost") or {}
    text = cost.get("text") or {}
    inp = _number((text.get("input") or {}).get("price"))
    out = _number((text.get("output") or {}).get("price"))
    caps = meta.get("capabilities") or {}
    tools = bool((caps.get("tools") or {}).get("supported"))
    base_url = None
    api = meta.get("api") or {}
    for kind in ("chat-completions", "responses", "generate-content"):
        block = api.get(kind) or {}
        if block.get("base_url"):
            base_url = block["base_url"]
            break
    return {
        "name": meta.get("name") or meta.get("id"),
        "type": meta.get("type") or "chat",
        "free": inp == 0 and out == 0,
        "context": limit.get("context"),
        "output_tokens": limit.get("output"),
        "input_price": inp,
        "output_price": out,
        "tools": tools,
        "base_url": base_url,
        "status": meta.get("status"),
        "description": (meta.get("description") or "")[:240],
    }


def _fetch_catalog(timeout=35) -> dict:
    try:
        r = httpx.get(CATALOG_URL, timeout=timeout, follow_redirects=True)
        if r.status_code != 200:
            return {}
        data = r.json()
        return data if isinstance(data, dict) else {}
    except (httpx.HTTPError, ValueError):
        return {}


def _write_cache(payload: dict) -> None:
    try:
        config.HOME.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, CACHE_FILE)
        try:
            os.chmod(CACHE_FILE, 0o600)
        except OSError:
            pass
    except OSError:
        pass


def refresh_models(fetch_meta=True) -> dict:
    """Regenera el catálogo desde ``opencode models`` (+ metadatos)."""
    proc = _run(["models"], timeout=30)
    rows = _parse_models_output(proc.stdout) if proc and proc.returncode == 0 else []
    if not rows:
        cached = load_cached_models()
        return {"ok": False, "models": cached.get("models", []), "count": len(cached.get("models", [])),
                "error": "no se pudo ejecutar `opencode models`", "updated": cached.get("updated")}

    catalog = _fetch_catalog() if fetch_meta else {}
    providers_meta = {}
    for provider, block in (catalog.items() if isinstance(catalog, dict) else []):
        if not isinstance(block, dict):
            continue
        providers_meta[provider] = {
            "name": block.get("name") or provider,
            "env": block.get("env") or [],
            "doc": block.get("doc"),
        }

    models = []
    for row in rows:
        meta = ((catalog.get(row["provider"]) or {}).get("models") or {}).get(row["id"], {})
        info = {
            "provider": row["provider"],
            "id": row["id"],
            "full": row["full"],
            "name": row["id"],
            "type": "chat",
            "free": None,
            "context": None,
            "output_tokens": None,
            "input_price": None,
            "output_price": None,
            "tools": None,
            "base_url": None,
            "status": None,
            "description": "",
        }
        info.update(_model_metadata(meta))
        info["name"] = info.get("name") or row["id"]
        models.append(info)

    payload = {
        "version": 1,
        "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "updated_ts": time.time(),
        "providers": providers_meta,
        "models": models,
    }
    _write_cache(payload)
    with _lock:
        _models_cache.update(at=time.time(), data=payload)
    return {"ok": True, "models": models, "count": len(models),
            "updated": payload["updated"], "providers": providers_meta}


def load_cached_models() -> dict:
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("models"), list):
            return data
    except (OSError, ValueError):
        pass
    return {}


def catalog(refresh=False) -> dict:
    """Catálogo en caché; lo regenera si falta o si ``refresh`` es True."""
    with _lock:
        if not refresh and _models_cache["data"] and time.time() - _models_cache["at"] < _MODELS_TTL:
            return _models_cache["data"]
    if refresh:
        result = refresh_models()
        if result.get("ok"):
            return load_cached_models()
    data = load_cached_models()
    if not data.get("models"):
        result = refresh_models()
        if result.get("ok"):
            data = load_cached_models()
    with _lock:
        _models_cache.update(at=time.time(), data=data)
    return data


def models(refresh=False) -> list:
    return catalog(refresh=refresh).get("models", [])


def models_for(provider: str) -> list:
    provider = PROVIDER_ALIASES.get(provider, provider)
    return [m for m in models() if m.get("provider") == provider]


def model_info(provider: str, model_id: str) -> dict | None:
    provider = PROVIDER_ALIASES.get(provider, provider)
    for m in models_for(provider):
        if m.get("id") == model_id or m.get("full") == model_id:
            return m
    return None


def catalog_age() -> float | None:
    data = load_cached_models()
    ts = data.get("updated_ts")
    return time.time() - float(ts) if ts else None


def catalog_updated() -> str | None:
    return load_cached_models().get("updated")


def provider_count() -> dict:
    counts = {}
    for m in models():
        counts[m["provider"]] = counts.get(m["provider"], 0) + 1
    return counts


# --------------------------------------------------------------------------
# Proveedores, modelos por defecto y sondeo
# --------------------------------------------------------------------------
def provider_base_url(provider: str, model: str | None = None) -> str | None:
    provider = PROVIDER_ALIASES.get(provider, provider)
    if model:
        info = model_info(provider, model)
        if info and info.get("base_url"):
            base = info["base_url"].rstrip("/")
            if provider == "deepseek" and base == "https://api.deepseek.com":
                base += "/v1"
            return base
    info = PROVIDER_FALLBACK.get(provider) or {}
    if info.get("base_url"):
        return info["base_url"]
    return (config.PROVIDERS.get(provider) or {}).get("base_url")


def default_model(provider: str) -> str:
    preferred = DEFAULT_MODELS.get(provider)
    items = models_for(provider)
    if preferred and (not items or any(m["id"] == preferred for m in items)):
        return preferred
    chat = [m for m in items if m.get("type") == "chat"]
    if not chat:
        return preferred or ""
    usable = [m for m in chat if m.get("tools") and m.get("free")]
    if not usable:
        usable = [m for m in chat if m.get("tools")]
    if not usable:
        usable = chat
    usable.sort(key=lambda m: (m.get("status") == "deprecated", -(m.get("context") or 0)))
    return usable[0]["id"]


def provider_info(provider: str) -> dict:
    fallback = dict(PROVIDER_FALLBACK.get(provider) or {})
    meta = (catalog().get("providers") or {}).get(provider) or {}
    fallback.setdefault("name", provider)
    if meta.get("name"):
        fallback["name"] = meta["name"]
    if meta.get("env") and not fallback.get("env"):
        fallback["env"] = meta["env"]
    fallback["models"] = len(models_for(provider))
    fallback["base_url"] = provider_base_url(provider)
    fallback["default_model"] = default_model(provider)
    fallback["credential"] = provider in credentials()
    return fallback


def _probe_one(provider: str, timeout=10) -> dict:
    key = key_for(provider)
    if not key:
        return {"provider": provider, "ok": False, "status": None, "error": "sin credencial"}
    base = provider_base_url(provider)
    if not base:
        return {"provider": provider, "ok": False, "status": None, "error": "sin base_url"}
    try:
        r = httpx.get(base.rstrip("/") + "/models",
                      headers={"Authorization": f"Bearer {key}"}, timeout=timeout)
        if r.status_code == 200:
            try:
                data = r.json()
                items = data.get("data") if isinstance(data, dict) else data
                count = len(items) if isinstance(items, list) else None
            except ValueError:
                count = None
            return {"provider": provider, "ok": True, "status": 200, "models": count, "error": None}
        short = r.text.replace("\n", " ")[:160]
        return {"provider": provider, "ok": False, "status": r.status_code, "error": short}
    except httpx.HTTPError as e:
        return {"provider": provider, "ok": False, "status": None, "error": type(e).__name__}


def probe(refresh=False) -> list:
    """Comprueba ``GET /models`` de cada proveedor con credencial de OpenCode."""
    providers = [p for p in credentials() if p in PROVIDER_NAMES]
    if not providers:
        return []
    with ThreadPoolExecutor(max_workers=min(6, len(providers))) as pool:
        return list(pool.map(_probe_one, providers))


def summary() -> dict:
    data = catalog()
    return {
        "available": available(),
        "binary": binary(),
        "credentials": credentials_summary(),
        "providers": {p: provider_info(p) for p in PROVIDER_NAMES},
        "count": len(data.get("models", [])),
        "updated": data.get("updated"),
        "age": catalog_age(),
        "cache": str(CACHE_FILE),
    }
