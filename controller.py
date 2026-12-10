"""
The decision logic: detect the running game, pick a profile, apply it.

tick() is the single unit of work, used by the background loop and by
--once alike. It only talks to Sonar when the game changes (or a previous
attempt failed), so manual profile changes mid-game are left alone.
"""

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable

from config import GameProfiles
from sonar_manager import SonarManager, SonarUnavailable
from steam_local import RunningGame, SteamLocal

log = logging.getLogger(__name__)

RETRY_MIN_SECONDS = 5
RETRY_MAX_SECONDS = 30
RECHECK_SECONDS = 30   # while a game has no profile, look for newly added Sonar presets this often


@dataclass(frozen=True)
class Status:
    game: str | None = None
    profile: str = "—"
    sonar_ok: bool = True
    paused: bool = False


class Controller:
    def __init__(
        self,
        steam: SteamLocal,
        sonar: SonarManager,
        profiles: GameProfiles,
        on_change: Callable[[Status], None] | None = None,
        on_notify: Callable[[str, str], None] | None = None,
    ) -> None:
        self._steam = steam
        self._sonar = sonar
        self._profiles = profiles
        self.on_change = on_change
        self.on_notify = on_notify  # (title, message) – shown by the tray
        self._game: RunningGame | None = None
        self._unresolved_since_check = False  # running game has no usable profile yet
        self._recheck_at = 0.0
        self._before_game: str | None = None   # profile active before we first switched
        self._lock = threading.Lock()
        self._status = Status()
        self._applied_key: int | None = None   # app id (0 = none) last applied OK
        self._logged_key: int | None = None    # app id last announced in the log
        self._retry_at = 0.0
        self._retry_delay = RETRY_MIN_SECONDS

    # -- status -----------------------------------------------------------

    @property
    def status(self) -> Status:
        with self._lock:
            return self._status

    def _set_status(self, **changes) -> None:
        with self._lock:
            new = Status(**{**self._status.__dict__, **changes})
            changed = new != self._status
            self._status = new
        if changed and self.on_change:
            self.on_change(new)

    # -- controls ---------------------------------------------------------

    def set_paused(self, paused: bool) -> None:
        self._applied_key = None  # re-evaluate on resume
        self._set_status(paused=paused)
        log.info("Paused" if paused else "Resumed")

    def reload_config(self) -> None:
        self._profiles.reload_if_changed(force=True)
        self._sonar.refresh_configs()  # also pick up new Sonar presets
        self._applied_key = None

    def map_current_game(self) -> str:
        """Save 'running game's AppID -> currently selected Sonar profile'. Returns a message."""
        game = self._game
        if game is None:
            return "No game is running"
        try:
            selected = self._sonar.get_selected_game_config()
        except SonarUnavailable:
            return "Sonar is unavailable"
        if not selected:
            return "No Sonar profile is selected"
        name = selected["name"]
        self._profiles.add_mapping(game.app_id, name)
        log.info("Mapped %s (AppID %d) → '%s'", game.label, game.app_id, name)
        self._notify("Game mapped", f"{game.label} → {name}")
        return f"{game.label} → {name}"

    def _notify(self, title: str, message: str) -> None:
        if self.on_notify and self._profiles.notifications:
            try:
                self.on_notify(title, message)
            except Exception:
                log.debug("Notification failed", exc_info=True)

    # -- main step --------------------------------------------------------

    def tick(self) -> None:
        if self.status.paused:
            return
        if self._profiles.reload_if_changed():
            self._applied_key = None  # mappings changed: re-evaluate current game

        game = self._steam.get_running_game()
        self._game = game
        key = game.app_id if game else 0
        if key == self._applied_key:
            self._recheck_for_new_profiles(key)
            return

        if key != self._logged_key:
            self._log_game_change(game)
            self._set_status(game=game.label if game else None)
        if time.monotonic() < self._retry_at:
            return

        try:
            profile = self._apply(game)
        except SonarUnavailable as exc:
            self._retry_at = time.monotonic() + self._retry_delay
            self._retry_delay = min(self._retry_delay * 2, RETRY_MAX_SECONDS)
            if self.status.sonar_ok:
                log.warning("Sonar unavailable (%s) – will keep retrying", exc)
            self._set_status(sonar_ok=False)
            return

        if not self.status.sonar_ok:
            log.info("Sonar is back")
        self._retry_delay = RETRY_MIN_SECONDS
        if game is None:
            self._before_game = None
        self._applied_key = key
        self._set_status(sonar_ok=True, profile=profile)

    def _recheck_for_new_profiles(self, key: int) -> None:
        """A game is running but had no matching profile: has Sonar gained one since?"""
        if not (self._unresolved and key and time.monotonic() >= self._recheck_at):
            return
        self._recheck_at = time.monotonic() + RECHECK_SECONDS
        try:
            if self._sonar.configs_changed():
                self._applied_key = None  # re-evaluate with the new list
        except SonarUnavailable:
            pass  # reported by the normal path on the next apply

    def _log_game_change(self, game: RunningGame | None) -> None:
        self._logged_key = game.app_id if game else 0
        if game is None:
            log.info("No game running")
        elif game.name is None:
            log.warning("Game detected: unknown AppID %d (no appmanifest – "
                        "non-Steam shortcut?). Map it by AppID to use a profile.",
                        game.app_id)
        else:
            log.info("Game detected: %s (AppID %d)", game.name, game.app_id)

    def _apply(self, game: RunningGame | None) -> str:
        """Switch Sonar for *game*; returns the profile now active."""
        self._unresolved = False
        if game is None:
            target = self._profiles.default
            if self._profiles.restore_previous and self._before_game:
                target = self._before_game
        else:
            target = self._profiles.lookup(game.app_id, game.name)
            if target is None and game.name:
                match = self._sonar.find_config(game.name)
                target = match["name"] if match else None

        selected = self._sonar.get_selected_game_config()
        current = selected["name"] if selected else ""

        if target is None:
            self._unresolved = True
            self._recheck_at = time.monotonic() + RECHECK_SECONDS
            log.info("No Sonar profile for '%s', keeping '%s' (watching for new profiles)",
                     game.label if game else "?", current)
            return current
        if current.lower() == target.lower():
            return current

        chosen = self._sonar.select_config(target)
        if chosen is None:
            self._unresolved = True
            self._recheck_at = time.monotonic() + RECHECK_SECONDS
            log.warning("No Sonar config matching '%s', keeping '%s'", target, current)
            return current
        log.info("Switched Sonar profile: '%s' → '%s'", current, chosen["name"])
        if game is not None and self._before_game is None:
            self._before_game = current  # remembered for restore_previous
        self._notify(game.label if game else "Game closed", f"Sonar profile: {chosen['name']}")
        return chosen["name"]


def run_forever(controller: Controller, stop: threading.Event, interval: float) -> None:
    """Tick until *stop* is set. Never dies on an unexpected error."""
    failures = 0
    while not stop.is_set():
        try:
            controller.tick()
            failures = 0
        except Exception:
            failures += 1
            # Log the first and then every 10th repeat so a persistent fault can't flood the log
            if failures == 1 or failures % 10 == 0:
                log.exception("Unexpected error (x%d)", failures)
        stop.wait(interval if failures == 0 else min(interval * failures, 30))
