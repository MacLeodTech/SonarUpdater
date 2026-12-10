"""
Local Steam game detection – no API key, no network.

Steam writes the AppID of the running game to
HKCU\\Software\\Valve\\Steam\\RunningAppID (0 when nothing is running).
The game's name comes from the matching steamapps\\appmanifest_<id>.acf
in any of the user's Steam library folders.
"""

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path

try:
    import winreg
except ImportError:  # non-Windows (tests / tooling)
    winreg = None  # type: ignore[assignment]

log = logging.getLogger(__name__)

_STEAM_KEY = r"Software\Valve\Steam"
_LIBRARY_PATH_RE = re.compile(r'^\s*"path"\s+"(.+?)"\s*$', re.MULTILINE)
MISS_TTL_SECONDS = 60  # re-check a missing manifest this often
_NAME_RE = re.compile(r'^\s*"name"\s+"(.*?)"\s*$', re.MULTILINE)


@dataclass(frozen=True)
class RunningGame:
    app_id: int
    name: str | None  # None if no appmanifest was found (e.g. non-Steam shortcut)

    @property
    def label(self) -> str:
        return self.name or f"App {self.app_id}"


def parse_library_paths(vdf_text: str) -> list[Path]:
    """Extract library folder paths from libraryfolders.vdf text."""
    return [Path(p.replace("\\\\", "\\")) for p in _LIBRARY_PATH_RE.findall(vdf_text)]


def parse_manifest_name(acf_text: str) -> str | None:
    """Extract the game name from appmanifest_*.acf text."""
    m = _NAME_RE.search(acf_text)  # top-level "name" precedes nested blocks
    return m.group(1) if m else None


class SteamLocal:
    def __init__(self) -> None:
        self._names: dict[int, str] = {}
        self._miss_until: dict[int, float] = {}

    # -- registry ---------------------------------------------------------

    @staticmethod
    def _read_reg(value: str):
        if winreg is None:
            return None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY) as key:
                return winreg.QueryValueEx(key, value)[0]
        except OSError:
            return None

    def _steam_path(self) -> Path | None:
        p = self._read_reg("SteamPath")
        return Path(p) if p else None

    # -- name lookup ------------------------------------------------------

    def _library_dirs(self) -> list[Path]:
        root = self._steam_path()
        if root is None:
            return []
        libs = [root]
        vdf = root / "steamapps" / "libraryfolders.vdf"
        try:
            libs += parse_library_paths(vdf.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            pass
        return libs

    def _lookup_name(self, app_id: int) -> str | None:
        if app_id in self._names:
            return self._names[app_id]
        if time.monotonic() < self._miss_until.get(app_id, 0.0):
            return None  # recently looked, nothing there: don't hit the disk every poll
        for lib in self._library_dirs():
            manifest = lib / "steamapps" / f"appmanifest_{app_id}.acf"
            try:
                name = parse_manifest_name(
                    manifest.read_text(encoding="utf-8", errors="replace")
                )
            except OSError:
                continue
            if name:
                self._names[app_id] = name
                return name
        self._miss_until[app_id] = time.monotonic() + MISS_TTL_SECONDS
        return None

    # -- public -----------------------------------------------------------

    def get_running_game(self) -> RunningGame | None:
        """Return the running Steam game, or None if nothing is running."""
        app_id = self._read_reg("RunningAppID")
        if not app_id:
            return None
        return RunningGame(int(app_id), self._lookup_name(int(app_id)))
