"""
SonarUpdater – automatically switches SteelSeries Sonar audio profiles
based on the Steam game currently being played.

Modes:
  python main.py          Console loop – logs to terminal (Ctrl+C to exit)
  python main.py --tray   System-tray background process
  pythonw main.py         System-tray background process (no console window)
  python main.py --once   Detect current game, update Sonar profile, then exit

Configuration:
  .env              STEAM_WEB_API_KEY, STEAM_USER_ID, POLL_INTERVAL_SECONDS
  game_profiles.json  Steam game name -> Sonar config name overrides
"""

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

import pystray
import requests
from PIL import Image, ImageDraw
from dotenv import load_dotenv

from sonar_manager import SonarManager
from steam_monitor import SteamMonitor

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

# Resolve the app directory correctly whether running as a script or a frozen .exe
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent

load_dotenv(BASE_DIR / ".env")

# Tray mode: explicit flag, or stdout is absent (pythonw / --noconsole exe)
USE_TRAY = "--tray" in sys.argv or sys.stdout is None
USE_ONCE = "--once" in sys.argv

LOG_PATH = BASE_DIR / "sonar_updater.log"
_handlers: list[logging.Handler] = [
    logging.FileHandler(LOG_PATH, encoding="utf-8"),
]
if sys.stdout is not None:
    _handlers.append(logging.StreamHandler())

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
    handlers=_handlers,
)
log = logging.getLogger(__name__)

GAME_PROFILES_PATH = BASE_DIR / "game_profiles.json"
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL_SECONDS", "30"))

# ---------------------------------------------------------------------------
# Shared tray state
# ---------------------------------------------------------------------------

_stop_event = threading.Event()
_state_lock = threading.Lock()
_current_game: str | None = None
_current_profile: str = "—"
_tray: pystray.Icon | None = None


def _make_icon(active: bool = False) -> Image.Image:
    """64x64 circle – green when a game is active, blue-grey otherwise."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fill = (72, 199, 116) if active else (100, 116, 180)
    draw.ellipse([4, 4, size - 4, size - 4], fill=fill)
    return img


def _build_menu() -> pystray.Menu:
    return pystray.Menu(
        pystray.MenuItem(
            lambda _: f"Game: {_current_game or 'none'}",
            None,
            enabled=False,
        ),
        pystray.MenuItem(
            lambda _: f"Profile: {_current_profile}",
            None,
            enabled=False,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", _on_quit),
    )


def _on_quit(icon: pystray.Icon, _item) -> None:
    _stop_event.set()
    icon.stop()


def _update_tray(game_active: bool) -> None:
    if not USE_TRAY or _tray is None:
        return
    _tray.icon = _make_icon(game_active)
    with _state_lock:
        game = _current_game or "No game"
        profile = _current_profile
    _tray.title = f"SonarUpdater  {game} → {profile}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_game_profiles() -> dict[str, str]:
    with open(GAME_PROFILES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    # Strip the comment key used for documentation
    return {k: v for k, v in data.items() if not k.startswith("_")}


def resolve_profile(
    game_name: str,
    game_profiles: dict[str, str],
    sonar: SonarManager,
) -> str | None:
    """
    Return the Sonar config name to use for *game_name*, or None.

    Resolution order:
      1. Exact key in game_profiles.json
      2. Case-insensitive key in game_profiles.json
      3. Automatic name match against Sonar's built-in config list
    """
    # 1. Exact match
    if game_name in game_profiles:
        return game_profiles[game_name]

    # 2. Case-insensitive match in the JSON mapping
    game_lower = game_name.lower()
    for key, value in game_profiles.items():
        if key.lower() == game_lower:
            return value

    # 3. Fuzzy match against the live Sonar config list
    matched = sonar.find_config_for_game(game_name)
    if matched:
        return matched["name"]

    return None


def switch_profile(
    sonar: SonarManager,
    profile_name: str,
    current_config_name: str,
) -> bool:
    """
    Switch the Sonar game-channel config to *profile_name* if it is not
    already active.  Returns True if a switch was made.
    """
    if current_config_name == profile_name:
        return False

    result = sonar.set_config_by_name(profile_name)
    if result:
        log.info("Switched Sonar profile: '%s' → '%s'",
                 current_config_name, profile_name)
        return True

    log.warning("No Sonar config found matching '%s'", profile_name)
    return False


# ---------------------------------------------------------------------------
# One-shot run
# ---------------------------------------------------------------------------

def run_once(
    steam: SteamMonitor,
    sonar: SonarManager,
    game_profiles: dict[str, str],
    default_profile: str,
) -> None:
    """Detect the current game, switch the Sonar profile once, then return."""
    current = steam.get_current_game()
    game_name = current["game_name"] if current else None

    selected = sonar.get_selected_game_config()
    current_config_name = selected["name"] if selected else ""

    if game_name:
        log.info("Game detected: %s", game_name)
        target_profile = resolve_profile(game_name, game_profiles, sonar)
        if target_profile:
            switch_profile(sonar, target_profile, current_config_name)
        else:
            log.info(
                "No Sonar profile mapping for '%s', keeping '%s'",
                game_name,
                current_config_name,
            )
    else:
        log.info("No game running, switching to default profile")
        switch_profile(sonar, default_profile, current_config_name)


# ---------------------------------------------------------------------------
# Poll loop  (runs on a background daemon thread)
# ---------------------------------------------------------------------------

def _poll_loop(
    steam: SteamMonitor,
    sonar: SonarManager,
    game_profiles: dict[str, str],
    default_profile: str,
) -> None:
    global _current_game, _current_profile

    last_game_name: str | None = ""  # sentinel so first poll always runs

    while not _stop_event.is_set():
        try:
            current = steam.get_current_game()
            game_name = current["game_name"] if current else None

            if game_name != last_game_name:
                selected = sonar.get_selected_game_config()
                current_config_name = selected["name"] if selected else ""

                if game_name:
                    log.info("Game detected: %s", game_name)
                    target_profile = resolve_profile(
                        game_name, game_profiles, sonar
                    )
                    if target_profile:
                        switch_profile(sonar, target_profile,
                                       current_config_name)
                        with _state_lock:
                            _current_game = game_name
                            _current_profile = target_profile
                    else:
                        log.info(
                            "No Sonar profile mapping for '%s', keeping '%s'",
                            game_name,
                            current_config_name,
                        )
                        with _state_lock:
                            _current_game = game_name
                            _current_profile = current_config_name
                else:
                    log.info("No game running, switching to default profile")
                    switch_profile(sonar, default_profile, current_config_name)
                    with _state_lock:
                        _current_game = None
                        _current_profile = default_profile

                _update_tray(game_active=bool(game_name))
                last_game_name = game_name

        except requests.RequestException as exc:
            log.error("Request error: %s", exc)

        _stop_event.wait(POLL_INTERVAL)  # interruptible sleep


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    global _tray

    api_key = os.getenv("STEAM_WEB_API_KEY")
    steam_id = os.getenv("STEAM_USER_ID")

    if not api_key or not steam_id:
        raise SystemExit(
            "Missing STEAM_WEB_API_KEY or STEAM_USER_ID in environment / .env"
        )

    log.info("Starting SonarUpdater (poll interval: %ds)", POLL_INTERVAL)

    steam = SteamMonitor(api_key=api_key, steam_id=steam_id)
    sonar = SonarManager()
    game_profiles = load_game_profiles()
    default_profile = game_profiles.get("default", "Custom")

    log.info("Default Sonar profile: '%s'", default_profile)
    log.info(
        "Loaded %d game profile mappings",
        len(game_profiles) - (1 if "default" in game_profiles else 0),
    )

    if USE_ONCE:
        log.info("Running in one-shot mode")
        run_once(steam, sonar, game_profiles, default_profile)
        log.info("Done")
    elif USE_TRAY:
        poll_thread = threading.Thread(
            target=_poll_loop,
            args=(steam, sonar, game_profiles, default_profile),
            daemon=True,
            name="sonar-poll",
        )
        poll_thread.start()

        _tray = pystray.Icon(
            name="SonarUpdater",
            icon=_make_icon(active=False),
            title="SonarUpdater",
            menu=_build_menu(),
        )
        _tray.run()  # blocks until _on_quit calls icon.stop()
    else:
        log.info("Running in console mode  (Ctrl+C to stop)")
        try:
            _poll_loop(steam, sonar, game_profiles, default_profile)
        except KeyboardInterrupt:
            _stop_event.set()
            log.info("Shutting down")


if __name__ == "__main__":
    main()
