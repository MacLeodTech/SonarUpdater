"""
Locations and the user-editable game -> Sonar profile mapping.

User data lives in %APPDATA%\\SonarUpdater (override with SONARUPDATER_HOME):
  game_profiles.json   mappings (created from the bundled default on first run)
  sonar_updater.log    rotating log
"""

import json
import logging
import os
import shutil
import sys
from pathlib import Path

log = logging.getLogger(__name__)

FROZEN = getattr(sys, "frozen", False)

# Where bundled read-only resources live (PyInstaller temp dir, or the source tree)
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))

DATA_DIR = Path(
    os.environ.get("SONARUPDATER_HOME")
    or Path(os.environ.get("APPDATA", Path.home())) / "SonarUpdater"
)
CONFIG_PATH = DATA_DIR / "game_profiles.json"
LOG_PATH = DATA_DIR / "sonar_updater.log"

DEFAULT_PROFILE = "Custom"


def ensure_config_file() -> None:
    """Create the data dir and seed game_profiles.json if it doesn't exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        return
    candidates = []
    if FROZEN:  # pick up a hand-edited file left next to a pre-1.0 exe
        candidates.append(Path(sys.executable).parent / "game_profiles.json")
    candidates.append(RESOURCE_DIR / "game_profiles.json")
    for src in candidates:
        if src.exists():
            shutil.copyfile(src, CONFIG_PATH)
            log.info("Created %s from %s", CONFIG_PATH, src)
            return


def parse_mappings(data: dict) -> tuple[str, dict[str, str]]:
    """Split raw JSON into (default_profile, {key: profile}); drops '_' keys."""
    items = {k: v for k, v in data.items()
             if not k.startswith("_") and isinstance(v, str)}
    default = items.pop("default", DEFAULT_PROFILE)
    return default, items


def parse_settings(data: dict) -> tuple[bool, bool]:
    """(restore_previous, notifications) from raw JSON; non-bool values are ignored."""
    restore = data.get("restore_previous")
    notify = data.get("notifications")
    return (restore if isinstance(restore, bool) else False,
            notify if isinstance(notify, bool) else True)


class GameProfiles:
    """
    The mapping file, hot-reloaded: call reload_if_changed() whenever
    convenient (e.g. every poll) and edits apply without a restart.

    Keys may be a Steam AppID ("1245620") or a game name (case-insensitive).
    """

    def __init__(self, path: Path = CONFIG_PATH) -> None:
        self._path = path
        self._mtime: float | None = None
        self.default = DEFAULT_PROFILE
        self.restore_previous = False  # on game exit, go back to the pre-game profile
        self.notifications = True      # tray balloon on each switch
        self._by_id: dict[int, str] = {}
        self._by_name: dict[str, str] = {}
        self.reload_if_changed()

    @property
    def count(self) -> int:
        return len(self._by_id) + len(self._by_name)

    def reload_if_changed(self, force: bool = False) -> bool:
        """Re-read the file if it changed. Returns True if it was reloaded.
        A missing or invalid file keeps the previous mappings."""
        try:
            mtime = self._path.stat().st_mtime
        except OSError:
            return False
        if not force and mtime == self._mtime:
            return False
        self._mtime = mtime  # don't retry a broken file until it changes again
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            default, items = parse_mappings(data)
        except (OSError, ValueError, AttributeError) as exc:
            log.error("Could not load %s (%s) – keeping previous mappings",
                      self._path.name, exc)
            return False
        self.default = default
        self.restore_previous, self.notifications = parse_settings(data)
        self._by_id = {int(k): v for k, v in items.items() if k.isdigit()}
        self._by_name = {k.lower(): v for k, v in items.items() if not k.isdigit()}
        log.info("Loaded %d game mappings (default: '%s')", self.count, default)
        return True

    def add_mapping(self, app_id: int, profile: str) -> None:
        """Persist AppID -> profile in the file (atomic write; other keys kept)."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {}
        data[str(app_id)] = profile
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, self._path)
        self.reload_if_changed(force=True)

    def lookup(self, app_id: int, name: str | None) -> str | None:
        """Explicit mapping for a game, by AppID then by name; None if absent."""
        if app_id in self._by_id:
            return self._by_id[app_id]
        if name:
            return self._by_name.get(name.lower())
        return None
