"""Visuales animadas que muestran a la IA 'pensando'.

Estilos (cambia con /viz <estilo>):
  neural  - red neuronal de varias capas; las señales viajan entre neuronas
  matrix  - lluvia de caracteres que se acelera con la actividad
  pulse   - onda de energía compacta (ideal para pantallas pequeñas)
  minimal - solo spinner y estado
"""
import math
import random
import time

from rich.console import Group
from rich.text import Text

from . import theme

STYLES = {
    "neural": "Red neuronal de capas con señales viajando",
    "matrix": "Lluvia de caracteres estilo Matrix",
    "pulse": "Onda de energía compacta",
    "minimal": "Solo spinner y estado",
}
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
PHASES = ["Leyendo tu mensaje", "Activando neuronas", "Conectando ideas",
          "Evaluando caminos", "Construyendo respuesta"]
WAVE = " ▁▂▃▄▅▆▇█"
MATRIX_CHARS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄ0123456789<>{}[]#$%&*+=/\\|"


def _line(x0, y0, x1, y1):
    """Puntos intermedios entre dos neuronas (algoritmo de Bresenham)."""
    pts, dx, dy = [], abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err, x, y = dx + dy, x0, y0
    while True:
        pts.append((x, y))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
    return pts[1:-1]


def _grid_to_text(grid):
    text = Text()
    for row in grid:
        run, style = "", row[0][1]
        for ch, st in row:
            if st != style:
                text.append(run, style)
                run, style = "", st
            run += ch
        text.append(run, style)
        text.append("\n")
    return text


class NeuralViz:
    def __init__(self, width=46, height=9, layers=(3, 5, 6, 5, 2), model="", style="neural"):
        self.W, self.H, self.layers = width, height, layers
        self.style, self.model = style, model
        n_layers = len(layers)
        self.nodes = []
        for i, n in enumerate(layers):
            x = round(i * (width - 1) / (n_layers - 1))
            self.nodes.append([(x, (height - 1) // 2 if n == 1 else round(j * (height - 1) / (n - 1)))
                               for j in range(n)])
        self.edges = {}
        for i in range(n_layers - 1):
            for a, (x0, y0) in enumerate(self.nodes[i]):
                for b, (x1, y1) in enumerate(self.nodes[i + 1]):
                    self.edges[(i, a, b)] = _line(x0, y0, x1, y1)
        self.mesh = {p for pts in self.edges.values() for p in pts}
        self.pulses = []   # [capa, origen, destino, progreso, velocidad]
        self.fired = {}    # (capa, neurona) -> instante en que se encendió
        self.drops = [[random.uniform(-height, 0), random.uniform(4, 10)] for _ in range(width)]
        self.start = self.last = time.time()
        # estado que actualiza el agente
        self.mode = "full"     # full (esperando / usando herramientas) | mini (escribiendo)
        self.phase = None
        self.tokens = 0
        self.reasoning = ""
        self.partial = ""

    @property
    def activity(self):
        return 1.0 + min(2.0, self.tokens / 150)

    # ---------- red neuronal ----------
    def _fire(self, layer, node, now):
        self.fired[(layer, node)] = now
        if layer < len(self.layers) - 1:
            for _ in range(random.choice((1, 1, 2))):
                b = random.randrange(self.layers[layer + 1])
                self.pulses.append([layer, node, b, 0.0, random.uniform(1.3, 2.4)])

    def _step(self, now, dt):
        if random.random() < 3.2 * self.activity * dt and len(self.pulses) < 45:
            self._fire(0, random.randrange(self.layers[0]), now)
        alive = []
        for p in self.pulses:
            p[3] += dt * p[4]
            if p[3] >= 1.0:
                if len(self.pulses) < 45:
                    self._fire(p[0] + 1, p[2], now)
                else:
                    self.fired[(p[0] + 1, p[2])] = now
            else:
                alive.append(p)
        self.pulses = alive

    def _neural(self, now):
        pal = theme.t()
        grad = pal["gradient"]
        grid = [[(" ", None)] * self.W for _ in range(self.H)]
        for x, y in self.mesh:
            grid[y][x] = ("·", pal["mesh"])
        for layer, a, b, prog, _ in self.pulses:
            pts = self.edges[(layer, a, b)]
            if not pts:
                continue
            k = min(len(pts) - 1, int(prog * len(pts)))
            if k > 0:
                x, y = pts[k - 1]
                grid[y][x] = ("∙", pal["accent2"])
            x, y = pts[k]
            grid[y][x] = ("•", f"bold {pal['pulse']}")
        for i, col in enumerate(self.nodes):
            color = grad[round(i * (len(grad) - 1) / (len(self.nodes) - 1))]
            for j, (x, y) in enumerate(col):
                age = now - self.fired.get((i, j), -99)
                if age < 0.25:
                    grid[y][x] = ("◉", f"bold {pal['pulse']}")
                elif age < 0.7:
                    grid[y][x] = ("●", f"bold {color}")
                else:
                    grid[y][x] = ("○", color)
        return _grid_to_text(grid)

    # ---------- matrix ----------
    def _matrix(self, now, dt):
        grad = theme.t()["gradient"]
        grid = [[(" ", None)] * self.W for _ in range(self.H)]
        for x, d in enumerate(self.drops):
            d[0] += d[1] * dt * self.activity
            if d[0] - 6 > self.H:
                d[0], d[1] = random.uniform(-4, 0), random.uniform(4, 10)
            head = int(d[0])
            for k in range(6):
                y = head - k
                if 0 <= y < self.H:
                    style = f"bold {grad[-1]}" if k == 0 else grad[max(0, len(grad) - 2 - k)]
                    grid[y][x] = (random.choice(MATRIX_CHARS) if k == 0 or random.random() < 0.1
                                  else MATRIX_CHARS[(x * 7 + y * 3) % len(MATRIX_CHARS)], style)
        return _grid_to_text(grid)

    # ---------- onda ----------
    def _wave(self, now, width=14):
        grad = theme.t()["gradient"]
        t = now - self.start
        text = Text(" ", no_wrap=True, overflow="ellipsis")
        for k in range(width):
            v = (math.sin(t * 6 + k * 0.5) + math.sin(t * 3.7 - k * 0.9) + 2) / 4
            v *= 0.55 + 0.45 * random.random()
            text.append(WAVE[min(len(WAVE) - 1, int(v * len(WAVE)))],
                        grad[(k + int(t * 8)) % len(grad)])
        return text

    def _status(self, now):
        pal = theme.t()
        el = now - self.start
        line = Text(no_wrap=True, overflow="ellipsis")
        line.append(f" {SPIN[int(el * 12) % len(SPIN)]} ", f"bold {pal['accent']}")
        if self.mode == "full":
            line.append(self.phase or PHASES[int(el / 1.8) % len(PHASES)], "bold")
        else:
            line.append("Respondiendo", "bold")
        line.append(f"  {el:.1f}s", "grey58")
        if self.tokens:
            line.append(f" · {self.tokens} tokens", "grey58")
        if self.model and self.W >= 40:
            line.append(f" · {self.model[:24]}", "grey42")
        return line

    def _thought(self):
        tail = " ".join(self.reasoning.split())[-(self.W + 8):]
        return Text(f" 💭 {tail}", "italic grey50", no_wrap=True, overflow="ellipsis")

    def __rich__(self):
        now = time.time()
        dt = min(0.2, now - self.last)
        self.last = now
        partial = [Text("  " + self.partial)] if self.mode == "mini" and self.partial else []
        if self.style == "minimal":
            return Group(*partial, self._status(now))
        if self.mode == "mini" or self.style == "pulse":
            if self.style == "neural":
                self._step(now, dt)  # mantiene viva la simulación
            wave = self._wave(now)
            wave.append_text(self._status(now))
            parts = [*partial, wave]
            if self.mode == "full" and self.reasoning:
                parts.append(self._thought())
            return Group(*parts)
        if self.style == "matrix":
            canvas = self._matrix(now, dt)
        else:
            self._step(now, dt)
            canvas = self._neural(now)
        parts = [canvas, self._status(now)]
        if self.reasoning:
            parts.append(self._thought())
        return Group(*parts)
