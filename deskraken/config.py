"""Configuración de Deskraken AI: proveedores, modelos y claves."""
import json
import os
from pathlib import Path

HOME = Path(os.environ.get("DESKRAKEN_HOME", Path.home() / ".deskraken"))
CONFIG_FILE = HOME / "config.json"
HISTORY_FILE = HOME / "history"

# Todos usan la API compatible con OpenAI (/chat/completions), así que un solo
# cliente sirve para cualquiera. Para añadir otro: /add-provider o editar config.json.
PROVIDERS = {
    "demo": {
        "base_url": None, "env": None, "model": "kraken-demo",
        "desc": "Modo demo sin internet, para probar la interfaz",
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1", "env": "OPENROUTER_API_KEY",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "desc": "Cientos de modelos; los terminados en :free son gratis",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1", "env": "GROQ_API_KEY",
        "model": "llama-3.3-70b-versatile",
        "desc": "Muy rápido, con capa gratuita",
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "env": "GEMINI_API_KEY", "model": "gemini-2.5-flash",
        "desc": "Google Gemini, con capa gratuita",
    },
    "mistral": {
        "base_url": "https://api.mistral.ai/v1", "env": "MISTRAL_API_KEY",
        "model": "mistral-small-latest", "desc": "Mistral, con capa gratuita",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1", "env": "DEEPSEEK_API_KEY",
        "model": "deepseek-chat", "desc": "DeepSeek, muy barato",
    },
    "nvidia": {
        "base_url": "https://integrate.api.nvidia.com/v1", "env": "NVIDIA_API_KEY",
        "model": "meta/llama-3.3-70b-instruct",
        "desc": "NVIDIA NIM: muchos modelos con capa gratuita (clave nvapi-...)",
    },
    "together": {
        "base_url": "https://api.together.xyz/v1", "env": "TOGETHER_API_KEY",
        "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "desc": "Together AI, con crédito inicial gratis",
    },
    "cerebras": {
        "base_url": "https://api.cerebras.ai/v1", "env": "CEREBRAS_API_KEY",
        "model": "llama-3.3-70b", "desc": "Cerebras, el más rápido, capa gratuita",
    },
    "xai": {
        "base_url": "https://api.x.ai/v1", "env": "XAI_API_KEY",
        "model": "grok-2-latest", "desc": "xAI Grok (de pago)",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1", "env": "OPENAI_API_KEY",
        "model": "gpt-4o-mini", "desc": "OpenAI (de pago)",
    },
    "anthropic": {
        "base_url": "https://api.anthropic.com/v1", "env": "ANTHROPIC_API_KEY",
        "model": "claude-sonnet-4-5", "desc": "Claude (de pago)",
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1", "env": None, "model": "llama3.1",
        "desc": "Modelos locales en tu equipo, sin internet ni límites",
    },
    "lmstudio": {
        "base_url": "http://localhost:1234/v1", "env": None, "model": "local-model",
        "desc": "Modelos locales con LM Studio",
    },
}

DEFAULTS = {
    "provider": "demo",
    "models": {},            # modelo elegido por proveedor
    "keys": {},              # claves guardadas con /key
    "custom_providers": {},  # proveedores añadidos por el usuario
    "viz": True,             # animación de red neuronal
    "permission_mode": "ask",  # ask | auto
    "max_steps": 30,
}


def load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if CONFIG_FILE.exists():
        try:
            cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass
    return cfg


def save(cfg: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(CONFIG_FILE, 0o600)  # contiene claves: solo tu usuario lo lee
    except OSError:
        pass


def all_providers(cfg: dict) -> dict:
    merged = dict(PROVIDERS)
    merged.update(cfg.get("custom_providers", {}))
    return merged


def get_key(cfg: dict, name: str):
    info = all_providers(cfg).get(name, {})
    env = info.get("env")
    if env and os.environ.get(env):
        return os.environ[env]
    return cfg.get("keys", {}).get(name)


def get_model(cfg: dict, name: str) -> str:
    return cfg.get("models", {}).get(name) or all_providers(cfg).get(name, {}).get("model", "")


def needs_key(cfg: dict, name: str) -> bool:
    info = all_providers(cfg).get(name, {})
    return bool(info.get("env") or info.get("needs_key"))
