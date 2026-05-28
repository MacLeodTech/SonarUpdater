"""
SteelSeries Sonar profile manager.

Uses steelseries_sonar_py.Sonar for connection and address discovery,
then adds config/profile switching via the Sonar web server REST API
(PUT /configs/{id}/select) which is not part of the package.
"""

import requests
from steelseries_sonar_py import Sonar


class SonarManager:
    # The device channel that represents the game audio EQ config.
    GAME_DEVICE = "game"

    def __init__(self):
        self._sonar = Sonar()
        self._base_url: str = self._sonar.web_server_address
        self._configs: list[dict] | None = None

    # ------------------------------------------------------------------
    # Config list
    # ------------------------------------------------------------------

    def get_configs(self, device: str | None = None) -> list[dict]:
        """
        Return all Sonar configs, optionally filtered to a specific device
        channel (e.g. "game", "chatRender", "media").

        Results are cached for the lifetime of this instance. Call
        refresh_configs() to invalidate the cache.
        """
        if self._configs is None:
            response = requests.get(
                f"{self._base_url}/configs", timeout=5
            )
            response.raise_for_status()
            self._configs = response.json()

        if device is not None:
            return [
                c for c in self._configs
                if c.get("virtualAudioDevice") == device
            ]
        return list(self._configs)

    def refresh_configs(self) -> None:
        """Invalidate the config cache so the next call re-fetches."""
        self._configs = None

    # ------------------------------------------------------------------
    # Selected config
    # ------------------------------------------------------------------

    def get_selected_configs(self) -> list[dict]:
        """Return the currently selected config for each device channel."""
        response = requests.get(
            f"{self._base_url}/configs/selected", timeout=5
        )
        response.raise_for_status()
        return response.json()

    def get_selected_game_config(self) -> dict | None:
        """Return the currently selected game-channel config, or None."""
        for config in self.get_selected_configs():
            if config.get("virtualAudioDevice") == self.GAME_DEVICE:
                return config
        return None

    # ------------------------------------------------------------------
    # Profile switching
    # ------------------------------------------------------------------

    def set_config_by_id(self, config_id: str) -> dict:
        """
        Activate a Sonar config by its UUID.
        Returns the API response body on success.
        Raises requests.HTTPError on failure.
        """
        response = requests.put(
            f"{self._base_url}/configs/{config_id}/select", timeout=5
        )
        response.raise_for_status()
        return response.json()

    def set_config_by_name(
        self,
        name: str,
        device: str = GAME_DEVICE,
        *,
        exact: bool = False,
    ) -> dict | None:
        """
        Activate the first Sonar config whose name matches *name* for
        the given *device* channel.

        By default performs a case-insensitive substring match so that
        e.g. "Apex" matches "Apex Legends". Pass exact=True to require an
        exact (case-insensitive) match.

        Returns the API response body if a config was activated, or None
        if no matching config was found.
        """
        name_lower = name.lower()
        candidates = self.get_configs(device=device)

        match = None
        # 1. Exact match first
        for c in candidates:
            if c["name"].lower() == name_lower:
                match = c
                break

        # 2. Substring match (unless caller wants exact only)
        if match is None and not exact:
            for c in candidates:
                if name_lower in c["name"].lower() or c["name"].lower() in name_lower:
                    match = c
                    break

        if match is None:
            return None

        return self.set_config_by_id(match["id"])

    def find_config_for_game(
        self,
        game_name: str,
        device: str = GAME_DEVICE,
    ) -> dict | None:
        """
        Return the best-matching Sonar config for a Steam game name, or
        None if no suitable config exists.

        Matching priority:
          1. Exact name match (case-insensitive)
          2. Game name is a substring of config name
          3. Config name is a substring of game name
        """
        game_lower = game_name.lower()
        candidates = self.get_configs(device=device)

        for c in candidates:
            if c["name"].lower() == game_lower:
                return c

        for c in candidates:
            c_lower = c["name"].lower()
            if game_lower in c_lower or c_lower in game_lower:
                return c

        return None
