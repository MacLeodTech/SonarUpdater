# App Context

I want to build an application that will read the state of steam for what game is currently running and based on that and some preconfigured logic, change my steelseries sonar profile.

There is a `pip install steelseries-sonar-py` package https://pypi.org/project/steelseries-sonar-py/ that can be used for it.

On the steam side I need my api key and steam_id but then google ai has provided the below snippet to try and help jumpstart the implementation with querying its web endpoint.

```py

import requests

def get_current_game(steam_id, api_key):
    # Steam Web API endpoint for player summaries
    url = "http://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"

    params = {
        'key': api_key,
        'steamids': steam_id
    }

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()

        players = data['response']['players']

        if not players:
            return "Steam ID not found or profile is private."

        player = players[0]

        # 'gameextrainfo' contains the name of the game being played
        if 'gameextrainfo' in player:
            return f"Currently playing: {player['gameextrainfo']} (App ID: {player.get('gameid', 'N/A')})"
        else:
            return "Currently online, but not playing a game."

    except Exception as e:
        return f"Error connecting to Steam API: {e}"

# Replace with your own credentials
STEAM_API_KEY = "YOUR_STEAM_API_KEY"
STEAM_ID_64 = "YOUR_STEAM_ID"

result = get_current_game(STEAM_ID_64, STEAM_API_KEY)
print(result)

```

There are 2 additional libaries that might be of more use than the code above with https://github.com/steamwebapi/steam-web-api-python and https://github.com/misiektoja/steam_monitor that can be used to better monitor the steam state.
