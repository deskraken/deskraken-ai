"""Clientes de modelos. Un cliente universal compatible con OpenAI + un modo demo.

Cada proveedor expone stream(messages, tools) que produce eventos:
  ("reasoning", str)     -> pensamiento interno (modelos que lo exponen)
  ("text", str)          -> trozo de la respuesta
  ("tool_progress", str) -> el modelo está preparando una herramienta
  ("end", dict)          -> {"content": str, "tool_calls": [{id, name, arguments}]}
"""
import json
import random
import re
import string
import time

import httpx

from . import config


class ProviderError(Exception):
    pass


class ToolsUnsupported(ProviderError):
    pass


def _new_id() -> str:
    # 9 caracteres alfanuméricos: formato aceptado por todos (Mistral lo exige)
    return "".join(random.choices(string.ascii_letters + string.digits, k=9))


class OpenAICompatible:
    def __init__(self, name: str, base_url: str, api_key, model: str):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.tools_ok = True

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        if self.name == "openrouter":
            h["HTTP-Referer"] = "https://github.com/deskraken/deskraken-ai"
            h["X-Title"] = "Deskraken AI"
        return h

    def stream(self, messages, tools=None):
        payload = {"model": self.model, "messages": messages, "stream": True}
        use_tools = bool(tools) and self.tools_ok
        if use_tools:
            payload["tools"] = tools
        content, calls = "", {}
        timeout = httpx.Timeout(300, connect=20)
        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", f"{self.base_url}/chat/completions",
                                   json=payload, headers=self._headers()) as r:
                    if r.status_code >= 400:
                        body = r.read().decode("utf-8", "replace")
                        if use_tools and r.status_code in (400, 404, 422) and "tool" in body.lower():
                            self.tools_ok = False
                            raise ToolsUnsupported(body[:300])
                        raise ProviderError(f"HTTP {r.status_code}: {body[:600]}")
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if chunk.get("error"):
                            raise ProviderError(str(chunk["error"])[:600])
                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        thought = delta.get("reasoning_content") or delta.get("reasoning")
                        if isinstance(thought, str) and thought:
                            yield ("reasoning", thought)
                        if delta.get("content"):
                            content += delta["content"]
                            yield ("text", delta["content"])
                        for pos, tc in enumerate(delta.get("tool_calls") or []):
                            idx = tc.get("index", pos)
                            slot = calls.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                slot["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            name = fn.get("name")
                            if name and name != slot["name"]:
                                slot["name"] = name if not slot["name"] else slot["name"] + name
                            args = fn.get("arguments")
                            if isinstance(args, dict):
                                slot["arguments"] = json.dumps(args)
                            elif args:
                                slot["arguments"] += args
                            yield ("tool_progress", slot["name"])
        except httpx.ConnectError as e:
            raise ProviderError(f"No se pudo conectar a {self.base_url} ({e})") from e
        except httpx.TimeoutException as e:
            raise ProviderError("El proveedor tardó demasiado en responder") from e
        tool_calls = []
        for i in sorted(calls):
            c = calls[i]
            if c["name"]:
                c["id"] = c["id"] or _new_id()
                tool_calls.append(c)
        yield ("end", {"content": content, "tool_calls": tool_calls})

    def list_models(self):
        with httpx.Client(timeout=30) as client:
            r = client.get(f"{self.base_url}/models", headers=self._headers())
            if r.status_code >= 400:
                raise ProviderError(f"HTTP {r.status_code}: {r.text[:300]}")
            data = r.json()
        items = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
        out = []
        for m in items:
            mid = m.get("id") or m.get("name") if isinstance(m, dict) else str(m)
            if mid:
                out.append(mid.removeprefix("models/"))
        return sorted(out)


DEMO_TEXT = """¡Hola! Soy **Deskraken AI** en modo demo 🐙

Ahora mismo no estoy conectado a ningún modelo real, así que estás viendo
una respuesta simulada para que pruebes la interfaz y la red neuronal.

Para usar una IA de verdad:
- `/provider openrouter` y luego `/key openrouter TU_CLAVE` (hay modelos gratis)
- `/provider groq` o `/provider gemini` (capa gratuita)
- `/provider ollama` para modelos locales en tu equipo

Prueba también a pedirme: *lista los archivos de esta carpeta*
"""


class DemoProvider:
    """Simula un modelo para probar la interfaz sin internet."""

    def __init__(self):
        self.name, self.model, self.tools_ok = "demo", "kraken-demo", True

    def stream(self, messages, tools=None):
        last = messages[-1]
        thoughts = ("Analizo la petición del usuario, reviso el contexto de la conversación "
                    "y decido si necesito usar alguna herramienta antes de responder.")
        time.sleep(0.8)
        for w in thoughts.split(" "):
            time.sleep(0.07)
            yield ("reasoning", w + " ")
        user_text = last.get("content") or ""
        if (last["role"] == "user" and tools
                and re.search(r"archiv|lista|carpeta|\bls\b", user_text, re.I)):
            yield ("tool_progress", "list_dir")
            time.sleep(0.5)
            yield ("end", {"content": "", "tool_calls": [
                {"id": _new_id(), "name": "list_dir", "arguments": json.dumps({"path": "."})}]})
            return
        if last["role"] == "tool":
            n = len([ln for ln in (last.get("content") or "").splitlines() if ln.strip()])
            text = (f"Listo, revisé la carpeta: tiene **{n} elementos**.\n\n"
                    "Así se ve cuando uso herramientas: primero pido permiso, luego ejecuto "
                    "y finalmente te explico el resultado.\n")
        else:
            text = DEMO_TEXT
        content = ""
        for chunk in re.findall(r"\S+\s*|\s+", text):
            time.sleep(0.035)
            content += chunk
            yield ("text", chunk)
        yield ("end", {"content": content, "tool_calls": []})

    def list_models(self):
        return ["kraken-demo"]


def build(cfg: dict, name: str):
    if name == "demo":
        return DemoProvider()
    info = config.all_providers(cfg).get(name)
    if not info:
        raise ProviderError(f"Proveedor desconocido: {name}")
    return OpenAICompatible(name, info["base_url"], config.get_key(cfg, name),
                            config.get_model(cfg, name))
