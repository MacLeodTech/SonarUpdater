"""System-tray UI. Thin: all state comes from the Controller."""

import threading

import pystray
from PIL import Image, ImageDraw

import config
import winutil
from controller import Controller, Status

_COLORS = {
    "idle":   (100, 116, 180),  # blue-grey: no game
    "game":   (72, 199, 116),   # green: game active
    "error":  (214, 69, 65),    # red: Sonar unreachable
    "paused": (140, 140, 140),  # grey
}


def _icon_image(state: str, size: int = 64) -> Image.Image:
    """White headphones on a rounded tile coloured by state (reads on light and dark taskbars)."""
    scale = 4                      # draw at 4x, then downsample for smooth edges
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = s / 64
    d.rounded_rectangle([2 * u, 2 * u, 62 * u, 62 * u], radius=14 * u, fill=_COLORS[state])
    white = (255, 255, 255, 255)
    # headband
    d.arc([14 * u, 12 * u, 50 * u, 48 * u], start=180, end=360, fill=white, width=int(4.5 * u))
    d.line([16.25 * u, 30 * u, 16.25 * u, 38 * u], fill=white, width=int(4.5 * u))
    d.line([47.75 * u, 30 * u, 47.75 * u, 38 * u], fill=white, width=int(4.5 * u))
    # ear cups
    d.rounded_rectangle([10.75 * u, 33 * u, 21.75 * u, 51 * u], radius=4 * u, fill=white)
    d.rounded_rectangle([42.25 * u, 33 * u, 53.25 * u, 51 * u], radius=4 * u, fill=white)
    return img.resize((size, size), Image.LANCZOS)


def _state(s: Status) -> str:
    if s.paused:
        return "paused"
    if not s.sonar_ok:
        return "error"
    return "game" if s.game else "idle"


class Tray:
    def __init__(self, controller: Controller, stop: threading.Event) -> None:
        self._controller = controller
        self._stop = stop
        self._icon = pystray.Icon(
            "SonarUpdater", _icon_image("idle"), "SonarUpdater", self._menu()
        )

    def _menu(self) -> pystray.Menu:
        c = self._controller
        item = pystray.MenuItem
        return pystray.Menu(
            item(lambda _: f"Game: {c.status.game or 'none'}", None, enabled=False),
            item(lambda _: f"Profile: {c.status.profile}", None, enabled=False),
            item(lambda _: "Sonar: connected" if c.status.sonar_ok
                 else "Sonar: unavailable (retrying)", None, enabled=False),
            pystray.Menu.SEPARATOR,
            item("Map current game to current profile",
                 lambda: c.map_current_game(),
                 enabled=lambda _: c.status.game is not None and c.status.sonar_ok),
            item("Pause", lambda: c.set_paused(not c.status.paused),
                 checked=lambda _: c.status.paused),
            item("Reload config", lambda: c.reload_config()),
            item("Open config", lambda: winutil.open_path(config.CONFIG_PATH)),
            item("Open log", lambda: winutil.open_path(config.LOG_PATH)),
            item("Start with Windows", self._toggle_autostart,
                 checked=lambda _: winutil.autostart_enabled()),
            pystray.Menu.SEPARATOR,
            item("Quit", self._quit),
        )

    def _toggle_autostart(self) -> None:
        winutil.set_autostart(not winutil.autostart_enabled())

    def _quit(self) -> None:
        self._stop.set()
        self._icon.stop()

    def on_status(self, status: Status) -> None:
        """Controller callback (poll thread) – refresh icon and tooltip."""
        self._icon.icon = _icon_image(_state(status))
        self._icon.title = f"SonarUpdater – {status.game or 'no game'} → {status.profile}"
        if self._icon.visible:
            self._icon.update_menu()

    def notify(self, title: str, message: str) -> None:
        """Controller callback – tray balloon (Windows toast)."""
        if self._icon.visible:
            self._icon.notify(message, title)

    def run(self) -> None:
        self._icon.run()  # blocks until Quit
