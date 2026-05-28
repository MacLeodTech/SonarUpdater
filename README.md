# SonarUpdater

Automatically switches your **SteelSeries Sonar** audio EQ profile whenever you launch a new game on Steam. Set it up once, run it in the background, and your headset audio is always optimised for whatever you're playing.

---

## Features

- Polls the Steam Web API to detect the currently running game
- Switches the Sonar **Game** channel EQ config to match
- Falls back to a configurable **default** profile when no game is running
- Ships with mappings for **47 popular titles** out of the box (fully editable)
- Auto-matches unmapped games against Sonar's built-in preset names
- Four run modes: **console loop**, **system tray**, **silent background .exe**, or a **one-shot update**
- Logs all activity to `sonar_updater.log` alongside the executable

---

## Prerequisites

| Requirement                           | Notes                                                                                      |
| ------------------------------------- | ------------------------------------------------------------------------------------------ |
| **Windows 10/11**                     | SteelSeries Sonar is Windows-only                                                          |
| **SteelSeries GG** with Sonar enabled | Must be running before SonarUpdater starts                                                 |
| **Python 3.11+**                      | 3.12 or 3.14 recommended; download from [python.org](https://www.python.org)               |
| **Steam account**                     | Your profile visibility must be set to **Public**                                          |
| **Steam Web API key**                 | Free, obtained from [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey) |

---

## Installation

### 1. Clone or download

```
git clone https://github.com/yourname/SonarUpdater.git
cd SonarUpdater
```

Or simply download and extract the ZIP.

### 2. Install Python dependencies

```powershell
pip install -r requirements.txt
```

### 3. Create your `.env` file

Copy the example below and save it as `.env` in the project root:

```dotenv
STEAM_WEB_API_KEY=YOUR_API_KEY_HERE
STEAM_USER_ID=YOUR_STEAM_64_ID_HERE

# Optional: how often to poll Steam (default: 30 seconds)
# POLL_INTERVAL_SECONDS=30
```

**Finding your Steam 64-bit ID:**

1. Open Steam → your profile page
2. Right-click anywhere → _Copy Page URL_
3. The number at the end of the URL is your 64-bit ID (e.g. `76561198036869882`)
4. Or use a lookup tool like [steamidfinder.com](https://www.steamidfinder.com)

> **Security note:** Never share or commit your `.env` file. It contains your API key.

### 4. (Optional) Review `game_profiles.json`

The file already contains 47 game → Sonar profile mappings. Edit it to add your own or adjust existing ones. See [Customising game profiles](#customising-game-profiles) for full details.

---

## Running

### Console mode _(default)_

Runs a polling loop in the terminal. All log output is printed to both the console and `sonar_updater.log`. Press **Ctrl+C** to stop.

```powershell
python main.py
```

### Tray mode _(background process with a visible icon)_

Runs silently in the Windows system tray. Right-click the icon to see the current game and active profile, or to quit.

```powershell
python main.py --tray
```

### Pythonw mode _(true background, no console window)_

Identical to `--tray` but launches with no terminal window at all. Logs are written only to `sonar_updater.log`.

```powershell
pythonw main.py
```

### One-shot mode

Detects the currently running Steam game, switches the Sonar profile once, then exits immediately. Useful for running from a task scheduler, a hotkey, or a shell alias when you want a single update without keeping a background process alive.

```powershell
python main.py --once
```

Exit code is always `0`. All output goes to both the terminal (if present) and `sonar_updater.log`.

---

## Shell shortcuts

The snippets below create a short command (`sonar-update`) that runs the one-shot mode from anywhere in your shell.

### PowerShell

Add the following function to your PowerShell profile. Open the profile file with:

```powershell
notepad $PROFILE
```

Then append (adjusting the path to wherever you cloned the repo):

```powershell
function Invoke-SonarUpdate {
    <#
    .SYNOPSIS
        Detect the current Steam game and switch the Sonar audio profile once.
    #>
    & python "$env:USERPROFILE\source\SonarUpdater\main.py" --once
}
Set-Alias -Name sonar-update -Value Invoke-SonarUpdate
```

Reload the profile without restarting the terminal:

```powershell
. $PROFILE
```

Usage:

```powershell
sonar-update
```

### Bash (`.bashrc`) / Zsh (`.zshrc`)

Append to `~/.bashrc` (or `~/.zshrc` for Zsh), adjusting the path:

```bash
# Switch SteelSeries Sonar profile to match the current Steam game
alias sonar-update='python "/mnt/d/Development/SonarUpdater/main.py" --once'
```

Apply immediately:

```bash
source ~/.bashrc   # or source ~/.zshrc
```

Usage:

```bash
sonar-update
```

> **Tip — Task Scheduler / cron:** You can also point a scheduled task (Windows) or cron job (WSL/Linux) at `python main.py --once` to auto-update the profile at login or on a timed interval without keeping a background process running.

---

## Building a standalone `.exe`

Use the included build script to produce self-contained executables that can be distributed or run without a Python installation.

```powershell
.\build.ps1
```

This produces two files in `dist\`:

| File                      | Description                                                 |
| ------------------------- | ----------------------------------------------------------- |
| `SonarUpdater.exe`        | **Double-click to run** – no console window, tray icon only |
| `SonarUpdaterConsole.exe` | Console window – useful for debugging or one-off runs       |

The script also copies `game_profiles.json` and `.env` into `dist\` so the executables find them automatically. Keep those files editable — they are **not** bundled inside the `.exe`.

> **Requirements:** PyInstaller is installed automatically by the build script. The first build may take a minute or two.

---

## Customising game profiles

`game_profiles.json` controls which Sonar config is activated for each game. Open it in any text editor.

```jsonc
{
  "default": "Custom", // used when no game is running
  "VALORANT": "Valorant Pro Preset",
  "Elden Ring": "Elden Ring",
  "ELDEN RING NIGHTREIGN": "Elden Ring Nightreign",
}
```

### Key rules

- **The key** is the Steam game name exactly as Steam reports it (see the `game_name` value in `sonar_updater.log` after launching a game). Steam sometimes reports names in ALL CAPS (e.g. `VALORANT`, `ELDEN RING NIGHTREIGN`).
- **The value** is the name of the Sonar config to activate. It can be a partial name — SonarUpdater does a case-insensitive substring match as a fallback.
- `"default"` is the profile used when no game is detected. Typically your general-purpose desktop EQ.

### Profile resolution order

For each detected game name, SonarUpdater tries the following in order:

1. **Exact match** in `game_profiles.json`
2. **Case-insensitive match** in `game_profiles.json`
3. **Automatic match** against the live Sonar config name list (substring, case-insensitive)
4. If nothing matches, the current profile is left unchanged

### Finding the exact Sonar config name

1. Open SteelSeries GG → Sonar → EQ tab
2. The name shown under each preset is the config name to use as the value

### Finding the exact Steam game name

Launch the game, wait a few seconds, then check `sonar_updater.log`:

```
INFO  Game detected: Elden Ring
```

That is the exact string to use as the key in `game_profiles.json`.

---

## Configuration reference

### `.env` variables

| Variable                | Required | Default | Description                                   |
| ----------------------- | -------- | ------- | --------------------------------------------- |
| `STEAM_WEB_API_KEY`     | Yes      | —       | Your Steam Web API key                        |
| `STEAM_USER_ID`         | Yes      | —       | Your Steam 64-bit user ID                     |
| `POLL_INTERVAL_SECONDS` | No       | `30`    | How often (in seconds) to check the Steam API |

### `game_profiles.json` special keys

| Key        | Description                                 |
| ---------- | ------------------------------------------- |
| `default`  | Profile to activate when no game is running |
| `_comment` | Documentation block – ignored at runtime    |

---

## How it works

```
Steam Web API          SteelSeries GG
     │                      │
     │  GetPlayerSummaries  │  coreProps.json (server port)
     ▼                      ▼
 SteamMonitor          SonarManager ──► PUT /configs/{id}/select
     │                      ▲
     └──── game_name ───────┘
               │
         resolve_profile()
         (game_profiles.json + auto-match)
```

1. **SteamMonitor** polls `GetPlayerSummaries` every `POLL_INTERVAL_SECONDS` seconds. It returns the current game name and ID, or `None` when idle.
2. **SonarManager** reads `C:\ProgramData\SteelSeries\SteelSeries Engine 3\coreProps.json` via `steelseries_sonar_py` to discover the Sonar local web server port. All config operations are performed through that HTTP server.
3. When the game changes, **`resolve_profile()`** looks up the target Sonar config name and calls `SonarManager.set_config_by_name()`.
4. In **tray mode**, a daemon thread runs the polling loop while the main thread drives the `pystray` icon.
5. In **console mode**, the polling loop runs directly on the main thread.

---

## File structure

```
SonarUpdater/
├── main.py               # Entry point; console, tray, and one-shot modes
├── steam_monitor.py      # Steam Web API polling (SteamMonitor class)
├── sonar_manager.py      # Sonar config discovery and switching (SonarManager class)
├── game_profiles.json    # User-editable game → Sonar profile mappings
├── .env                  # API credentials (not committed to source control)
├── requirements.txt      # Python dependencies
├── build.ps1             # PyInstaller build script → produces dist\*.exe
└── sonar_updater.log     # Runtime log (created on first run)
```

---

## Troubleshooting

### "Missing STEAM_WEB_API_KEY or STEAM_USER_ID"

Your `.env` file is missing or in the wrong location. For the script it must be in the same folder as `main.py`. For the built `.exe` it must be in the same folder as the `.exe`.

### Profile does not switch

1. Check `sonar_updater.log` for the exact game name being detected.
2. Ensure the key in `game_profiles.json` matches it (case matters for step 1 of resolution).
3. Verify the Sonar config name value is correct — open SteelSeries GG to confirm the exact preset name.
4. Make sure SteelSeries GG is running _before_ SonarUpdater starts.

### "No Sonar config found matching '...'"

The automatic match failed. Add an explicit entry to `game_profiles.json`:

```json
"Game Name From Log": "Exact Sonar Preset Name"
```

### Tray icon does not appear

Ensure `pystray` and `Pillow` are installed:

```powershell
pip install pystray Pillow
```

### Steam profile shows no game even though one is running

Your Steam profile visibility may be set to **Friends Only** or **Private**. Change it to **Public** in Steam → your profile → Edit Profile → Privacy Settings.

### `.exe` crashes immediately

Run `SonarUpdaterConsole.exe` from a terminal first — it shows the full error output. Common causes:

- `.env` file missing from the same folder as the `.exe`
- `game_profiles.json` missing from the same folder as the `.exe`
- SteelSeries GG is not running

---

## Adding new games

1. Launch the game in Steam.
2. Wait up to `POLL_INTERVAL_SECONDS` seconds for the log to show:
   ```
   INFO  Game detected: My New Game
   ```
3. Open `game_profiles.json` and add a line:
   ```json
   "My New Game": "Sonar Preset Name"
   ```
4. Save. Changes are picked up on the **next poll** — no restart required.

---

## Dependencies

| Package                                                                  | Purpose                                      |
| ------------------------------------------------------------------------ | -------------------------------------------- |
| [`steelseries-sonar-py`](https://github.com/ntpyHD/steelseries-sonar-py) | Discovers the Sonar local web server address |
| [`requests`](https://requests.readthedocs.io)                            | HTTP calls to Steam API and Sonar REST API   |
| [`python-dotenv`](https://github.com/theskumar/python-dotenv)            | Loads credentials from `.env`                |
| [`pystray`](https://github.com/moses-palmer/pystray)                     | Windows system tray icon                     |
| [`Pillow`](https://pillow.readthedocs.io)                                | Draws the tray icon image                    |

---

## License

MIT
