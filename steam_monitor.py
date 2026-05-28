"""
Steam game monitoring via the Steam Web API.
Polls GetPlayerSummaries to detect the currently running game.
"""

import requests


class SteamMonitor:
    API_URL = (
        "http://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
    )

    def __init__(self, api_key: str, steam_id: str):
        self._api_key = api_key
        self._steam_id = steam_id

    def get_current_game(self) -> dict | None:
        """
        Return a dict with 'game_name' and 'game_id' keys if a game is
        currently running, or None if the player is not in a game.

        Raises requests.RequestException on network errors.
        """
        params = {
            "key": self._api_key,
            "steamids": self._steam_id,
        }
        response = requests.get(self.API_URL, params=params, timeout=10)
        response.raise_for_status()

        players = response.json().get("response", {}).get("players", [])
        if not players:
            return None

        player = players[0]
        game_name = player.get("gameextrainfo")
        game_id = player.get("gameid")

        if game_name:
            return {"game_name": game_name, "game_id": str(game_id)}
        return None
