"""Banner, impresión de la respuesta en streaming y paneles de herramientas."""
import re

from rich.text import Text

from . import theme

LOGO = [
    "█▀▄ █▀▀ █▀ █▄▀ █▀█ ▄▀█ █▄▀ █▀▀ █▄ █   ▄▀█ █",
    "█▄▀ ██▄ ▄█ █ █ █▀▄ █▀█ █ █ ██▄ █ ▀█   █▀█ █",
]


def banner(console, version):
    width = len(LOGO[0])
    for row in LOGO:
        t = Text()
        for i, ch in enumerate(row):
            g = theme.t()["gradient"]
            t.append(ch, f"bold {g[int(i * (len(g) - 1) / (width - 1))]}")
        console.print(t)
    console.print(Text(f"🐙 IA libre · cualquier modelo · tu terminal · v{version}", "grey62"))


_INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)")


def styled_line(line: str) -> Text:
    """Markdown ligero por línea (títulos, viñetas, negrita, código)."""
    t = Text()
    m = re.match(r"^(#{1,6})\s+(.*)", line)
    if m:
        t.append(m.group(2), f"bold {theme.t()['accent2']}")
        return t
    m = re.match(r"^(\s*)[-*+]\s+(.*)", line)
    if m:
        t.append(m.group(1) + "  • ", theme.t()["accent"])
        line = m.group(2)
    for part in _INLINE.split(line):
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            t.append(part[2:-2], "bold")
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            t.append(part[1:-1], theme.t()["inline"])
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            t.append(part[1:-1], "italic")
        else:
            t.append(part)
    return t


class StreamPrinter:
    """Imprime la respuesta línea a línea por encima de la animación."""

    def __init__(self, console):
        self.console = console
        self.buffer = ""
        self.in_code = False
        self.first = True

    def _emit(self, line: str):
        prefix = Text("◆ ", f"bold {theme.t()['accent']}") if self.first else Text("  ")
        if self.first and not line.strip():
            return  # sin líneas vacías al inicio
        self.first = False
        if line.strip().startswith("```"):
            self.in_code = not self.in_code
            lang = line.strip()[3:]
            self.console.print(prefix + Text("─── " + (lang or "código") if self.in_code else "───",
                                             "grey42"))
            return
        body = Text(line, theme.t()["code"]) if self.in_code else styled_line(line)
        self.console.print(prefix + body)

    def feed(self, chunk: str):
        self.buffer += chunk
        while "\n" in self.buffer:
            line, self.buffer = self.buffer.split("\n", 1)
            self._emit(line)

    def flush(self):
        if self.buffer:
            self._emit(self.buffer)
            self.buffer = ""


def tool_header(console, title: str):
    t = Text("◆ ", f"bold {theme.t()['accent2']}")
    t.append(title, "bold")
    console.print(t)


def tool_result(console, output: str, max_lines: int = 6, error=False):
    lines = output.splitlines() or [""]
    shown = lines[:max_lines]
    for i, ln in enumerate(shown):
        t = Text("  ⎿ " if i == 0 else "    ", "grey50")
        t.append(ln[:200], theme.t()["error"] if error else "grey70")
        console.print(t)
    if len(lines) > max_lines:
        console.print(Text(f"    … +{len(lines) - max_lines} líneas", "grey42"))


def diff_preview(console, old: str, new: str, max_lines: int = 8):
    for ln in old.splitlines()[:max_lines]:
        console.print(Text(f"    - {ln[:150]}", "#ff6b6b"))
    for ln in new.splitlines()[:max_lines]:
        console.print(Text(f"    + {ln[:150]}", "#9effa0"))
