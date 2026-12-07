"""Where Fable keeps its code and where it keeps the user's files.

The .app bundle is read-only, so models, videos and settings live in the
user's data folder. Set FABLE_HOME to move everything somewhere else.
"""

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))

# Read-only resources: source tree in development, the bundle when frozen.
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _data_dir():
    escolhido = os.environ.get("FABLE_HOME")
    if escolhido:
        return Path(escolhido).expanduser()
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/Fable").expanduser()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "Fable"
    return Path("~/.local/share/fable").expanduser()


DATA_DIR = _data_dir()
MODELS_DIR = DATA_DIR / "models"
VIDEOS_DIR = DATA_DIR / "videos"
SETTINGS = DATA_DIR / "settings.json"
LOG_FILE = DATA_DIR / "fable.log"


def preparar():
    for pasta in (DATA_DIR, MODELS_DIR, VIDEOS_DIR):
        pasta.mkdir(parents=True, exist_ok=True)


# The engine reads its fonts from <bundle>/fonts (see renderer/engine/kit.py).
FONTS_DIR = APP_DIR / "fonts"
if not FONTS_DIR.is_dir() and (APP_DIR / "renderer" / "fonts").is_dir():
    FONTS_DIR = APP_DIR / "renderer" / "fonts"
