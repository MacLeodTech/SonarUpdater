"""Regenerate assets/icon.ico from the tray headphones drawing:  python assets/make_icon.py"""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from tray import _icon_image  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]
# Draw once at the largest size; Pillow downsamples to each icon size
_icon_image("game", 256).save(root / "assets" / "icon.ico", sizes=[(s, s) for s in SIZES])
