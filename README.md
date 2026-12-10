# SonarUpdater

Automatically switches your **SteelSeries Sonar** game EQ profile to match the Steam game you're playing. Run it once in the system tray and forget it.

- Detects the running game **locally** from Steam itself – instant, offline, no API key, no public-profile requirement
- Switches the Sonar **Game** channel config, and falls back to a **default** profile when no game is running
- Auto-matches games to Sonar presets by name; you only list the exceptions
- Self-healing: starts fine before Sonar is up, reconnects after Sonar/GG restarts, retries with backoff
- Config reloads when you save it – no restart
- Tray menu: pause, reload/open config, open log, **start with Windows**

## Requirements

- Windows 10/11 with **SteelSeries GG** (Sonar enabled)
- **Python 3.11+** if running from source (not needed for the `.exe`)
- Steam (games launched through Steam; see [Limitations](#limitations))

## Quick start

### From the exe

```powershell
.\build.ps1          # produces dist\SonarUpdater.exe
```

Run `dist\SonarUpdater.exe`, right-click the tray icon and tick **Start with Windows**.

### From source

```powershell
pip install -r requirements.txt
pythonw main.py              # tray app, no console window
```

Other modes:

| Command                   | What it does                                          |
| ------------------------- | ----------------------------------------------------- |
| `python main.py`          | Tray app (default)                                    |
| `python main.py --console`| Run in the terminal, logging to stdout (Ctrl+C stops) |
| `python main.py --once`   | Apply the profile for the current game once and exit  |

## Tray icon

| Colour | Meaning                          |
| ------ | -------------------------------- |
| Green  | Game detected                    |
| Blue   | No game running                  |
| Red    | Sonar unreachable (auto-retrying)|
| Grey   | Paused                           |

Menu: current game / profile / Sonar status, **Map current game to current profile**, **Pause**, **Reload config**, **Open config**, **Open log**, **Start with Windows**, **Quit**.

"Start with Windows" writes a per-user entry under `HKCU\...\Run` (no admin, no service). A tray app is the right model here: Windows services run in a separate session with no tray icon and no access to your Sonar.

## Files

Everything lives in `%APPDATA%\SonarUpdater\` (override with the `SONARUPDATER_HOME` environment variable):

| File                | Purpose                                              |
| ------------------- | ---------------------------------------------------- |
| `game_profiles.json`| Your mappings (created from the bundled default)     |
| `sonar_updater.log` | Rotating log (512 KB × 3)                            |

## Configuring profiles

```jsonc
{
  "default": "Custom",                       // used when no game is running
  "restore_previous": false,                 // true = on exit, go back to the profile you had before the game
  "notifications": true,                     // tray toast when the profile switches
  "Hunt: Showdown 1896": "Hunt: Showdown",   // Steam name -> Sonar config name
  "1245620": "Elden Ring"                    // or Steam AppID -> Sonar config name
}
```

- **Key**: the game's Steam name (case-insensitive) or its numeric AppID (more robust – survives renames). Find the AppID in the game's store-page URL, or in `sonar_updater.log`.
- **Value**: the Sonar config name. An exact name, or a partial name that matches exactly one config.
- You only need entries where the Steam name and Sonar preset name **differ**. Everything else is matched automatically.

Resolution order for the running game:

1. AppID key in `game_profiles.json`
2. Name key in `game_profiles.json`
3. Automatic match against Sonar's config list – exact name first, then a *unique* substring match (ambiguous matches are logged and ignored)
4. Otherwise the current profile is left alone

Saving the file applies it immediately, even mid-game. If the file is invalid JSON, the previous mappings stay active and the error is logged.

Behaviour notes:

- Sonar is only contacted when the game **changes** (or a previous attempt failed), so if you pick a different profile by hand mid-game, it won't be overridden.
- When the game exits, the **default** profile is applied (or, with `"restore_previous": true`, the profile that was active before the game started).
- **Map current game to current profile** (tray menu): while a game is running, pick the Sonar profile you want in GG, then use this item. It saves `AppID → profile` to the JSON for you.

## How it works

```
 Steam client                          SteelSeries GG
      │ HKCU\...\Steam\RunningAppID           │ coreProps.json -> web server
      │ steamapps\appmanifest_<id>.acf        │
      ▼                                       ▼
  steam_local.py ──► controller.py ──► sonar_manager.py ──► PUT /configs/{id}/select
                        ▲   ▲
        config.py ──────┘   └────── tray.py (menu, icon)
   (game_profiles.json)
```

| Module              | Role                                                                    |
| ------------------- | ----------------------------------------------------------------------- |
| `steam_local.py`    | Reads the running AppID from the registry and its name from the manifest|
| `sonar_manager.py`  | Lazy, self-healing Sonar client + preset matching                       |
| `controller.py`     | `tick()`: detect → resolve → apply; backoff and status                  |
| `config.py`         | Paths and the hot-reloading mapping file                                |
| `tray.py`           | Tray icon and menu                                                      |
| `winutil.py`        | Single-instance guard, start-with-Windows, open file                    |
| `main.py`           | Wiring, logging, CLI modes                                              |

## Limitations

- **Non-Steam games** (anything not launched via Steam) aren't detected. Non-Steam shortcuts added to Steam report an AppID but no name; map them by AppID if you want them handled.
- Only the Sonar **Game** channel config is switched.

## Troubleshooting

- **Nothing switches**: open the log from the tray menu. It shows the detected game and AppID, and why a profile wasn't chosen.
- **"No Sonar config matching …"**: the preset name doesn't exist (or is ambiguous). Check the exact name in GG → Sonar → EQ and add a mapping.
- **Red icon**: GG/Sonar isn't running or isn't ready. SonarUpdater keeps retrying and recovers on its own.
- **"already running"**: only one instance is allowed; look for the tray icon.

## Development

```powershell
pip install pytest
python -m pytest
```

## License

MIT
