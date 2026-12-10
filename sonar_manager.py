"""
SteelSeries Sonar profile manager.

Uses steelseries_sonar_py.Sonar for connection and address discovery, then
adds config switching via the Sonar web server REST API
(PUT /configs/{id}/select), which is not part of the package.

The connection is lazy and self-healing: nothing is contacted until first
use, and after any failure the next call re-discovers the web server
address (it changes whenever GG/Sonar restarts).
"""

import logging
import time

import requests
from steelseries_sonar_py import Sonar

log = logging.getLogger(__name__)

# Substring matching is only trusted for names at least this long, so that
# short names like "Rust" can't match "Trust Fall" style presets by accident.
MIN_SUBSTRING_LEN = 4


# Cached preset list is considered stale after this long (new/removed/renamed presets)
CONFIGS_TTL_SECONDS = 300


class SonarUnavailable(Exception):
    """Sonar/GG is not running, not ready, or stopped responding."""


def find_match(name: str, configs: list[dict]) -> dict | None:
    """
    Pick the config best matching *name* (case-insensitive).

      1. Exact name match
      2. Substring match in either direction (names >= MIN_SUBSTRING_LEN)
         – only if exactly one config qualifies; ambiguity returns None.
    """
    target = name.lower().strip()
    for c in configs:
        if c["name"].lower() == target:
            return c

    if len(target) < MIN_SUBSTRING_LEN:
        return None

    hits = [
        c for c in configs
        if len(c["name"]) >= MIN_SUBSTRING_LEN
        and (target in c["name"].lower() or c["name"].lower() in target)
    ]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        log.warning(
            "'%s' is ambiguous, matches: %s",
            name, ", ".join(c["name"] for c in hits),
        )
    return None


class SonarManager:
    # The device channel that represents the game audio EQ config.
    GAME_DEVICE = "game"

    def __init__(self) -> None:
        self._base_url: str | None = None
        self._configs: list[dict] | None = None
        self._configs_at = 0.0
        self._http = requests.Session()
        # Never route localhost traffic through HTTP(S)_PROXY from the environment
        self._http.trust_env = False

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def _connect(self) -> str:
        if self._base_url is None:
            try:
                self._base_url = Sonar().web_server_address
            except Exception as exc:  # package raises a mix of its own + requests errors
                raise SonarUnavailable(str(exc) or type(exc).__name__) from exc
            self._configs = None
            log.info("Connected to Sonar at %s", self._base_url)
        return self._base_url

    def _request(self, method: str, path: str) -> requests.Response:
        url = self._connect() + path
        try:
            response = self._http.request(method, url, timeout=5)
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            # Force re-discovery next time (port changes when Sonar restarts)
            self._base_url = None
            raise SonarUnavailable(type(exc).__name__) from exc

    def _get_list(self, path: str) -> list[dict]:
        """GET a JSON list of objects; anything else means Sonar's API isn't what we expect."""
        try:
            data = self._request("GET", path).json()
        except ValueError as exc:
            self._base_url = None
            raise SonarUnavailable("invalid JSON from Sonar") from exc
        if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
            self._base_url = None
            raise SonarUnavailable(f"unexpected response shape from {path}")
        return data

    # ------------------------------------------------------------------
    # Config list
    # ------------------------------------------------------------------

    def get_configs(self, device: str | None = GAME_DEVICE) -> list[dict]:
        """All Sonar configs (cached), optionally filtered to one channel."""
        if self._configs is None or time.monotonic() - self._configs_at > CONFIGS_TTL_SECONDS:
            self._configs = [c for c in self._get_list("/configs")
                             if "id" in c and isinstance(c.get("name"), str)]
            self._configs_at = time.monotonic()
        if device is None:
            return list(self._configs)
        return [c for c in self._configs if c.get("virtualAudioDevice") == device]

    def refresh_configs(self) -> None:
        """Invalidate the config cache so the next call re-fetches."""
        self._configs = None

    def configs_changed(self) -> bool:
        """Re-fetch the preset list; True if presets were added, removed or renamed
        since the last fetch (changes are logged). Raises SonarUnavailable."""
        old = {c["id"]: c["name"] for c in self._configs} if self._configs is not None else None
        self.refresh_configs()
        new = {c["id"]: c["name"] for c in self.get_configs(None)}
        if old is None or old == new:
            return old is None
        added = sorted(n for i, n in new.items() if i not in old)
        removed = sorted(n for i, n in old.items() if i not in new)
        if added:
            log.info("New Sonar profiles: %s", ", ".join(added))
        if removed:
            log.info("Sonar profiles removed: %s", ", ".join(removed))
        return True

    def get_selected_game_config(self) -> dict | None:
        """The currently selected game-channel config, or None."""
        for config in self._get_list("/configs/selected"):
            if config.get("virtualAudioDevice") == self.GAME_DEVICE:
                return config
        return None

    # ------------------------------------------------------------------
    # Switching
    # ------------------------------------------------------------------

    def find_config(self, name: str) -> dict | None:
        """Best game-channel config for *name*; refreshes the cache once on a miss."""
        match = find_match(name, self.get_configs())
        if match is None:
            # The user may have added/imported a preset since we cached the list
            self.refresh_configs()
            match = find_match(name, self.get_configs())
        return match

    def select_config(self, name: str) -> dict | None:
        """
        Activate the config matching *name* on the game channel.
        Returns the activated config, or None if nothing matched.
        """
        match = self.find_config(name)
        if match is None:
            return None
        self._request("PUT", f"/configs/{match['id']}/select")
        return match
