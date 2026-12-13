"""Temas de color. Cambia con /theme <nombre>."""

THEMES = {
    "kraken": {  # magenta → cian (por defecto)
        "gradient": ["#ff4fd8", "#d65cff", "#a66bff", "#7a7cff", "#4f9dff", "#2ec5ff", "#29f0e0"],
        "accent": "#ff4fd8", "accent2": "#2ec5ff", "pulse": "#9ffcff", "mesh": "grey27",
        "code": "#9effa0", "inline": "#ffd166", "error": "#ff6b6b",
    },
    "matrix": {
        "gradient": ["#003b00", "#008f11", "#00b31a", "#00d61f", "#00ff41", "#7dff9b", "#c8ffd4"],
        "accent": "#00ff41", "accent2": "#7dff9b", "pulse": "#e0ffe8", "mesh": "#0f3d1a",
        "code": "#7dff9b", "inline": "#c8ffd4", "error": "#ff5555",
    },
    "redteam": {
        "gradient": ["#5c0000", "#8b0000", "#c1121f", "#e63946", "#ff6b6b", "#ff9e9e", "#ffd6d6"],
        "accent": "#e63946", "accent2": "#ff9e9e", "pulse": "#ffffff", "mesh": "#3a1010",
        "code": "#ffb4a2", "inline": "#ffd166", "error": "#ff3333",
    },
    "ocean": {
        "gradient": ["#023e8a", "#0077b6", "#0096c7", "#00b4d8", "#48cae4", "#90e0ef", "#caf0f8"],
        "accent": "#00b4d8", "accent2": "#90e0ef", "pulse": "#ffffff", "mesh": "#12304a",
        "code": "#90e0ef", "inline": "#ffd166", "error": "#ff6b6b",
    },
    "sunset": {
        "gradient": ["#7b2cbf", "#c77dff", "#ff6d00", "#ff8500", "#ff9e00", "#ffb700", "#ffd000"],
        "accent": "#ff8500", "accent2": "#ffb700", "pulse": "#fff3b0", "mesh": "#3d2a1a",
        "code": "#ffd000", "inline": "#c77dff", "error": "#ff4d4d",
    },
    "gold": {  # trading / finanzas
        "gradient": ["#5a4a00", "#8a7000", "#b8960c", "#d4af37", "#e6c35c", "#f2d98d", "#fff1c1"],
        "accent": "#d4af37", "accent2": "#f2d98d", "pulse": "#ffffff", "mesh": "#3a3214",
        "code": "#f2d98d", "inline": "#9effa0", "error": "#ff6b6b",
    },
    "mono": {
        "gradient": ["grey35", "grey46", "grey58", "grey70", "grey82", "grey89", "white"],
        "accent": "white", "accent2": "grey82", "pulse": "white", "mesh": "grey23",
        "code": "grey85", "inline": "white", "error": "red",
    },
}

_current = {"name": "kraken"}


def set_theme(name: str) -> bool:
    if name in THEMES:
        _current["name"] = name
        return True
    return False


def name() -> str:
    return _current["name"]


def t() -> dict:
    """Paleta activa."""
    return THEMES[_current["name"]]
