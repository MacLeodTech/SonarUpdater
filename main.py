"""
SonarUpdater – switches the SteelSeries Sonar game EQ profile to match the
Steam game currently running.

  python main.py            System-tray background app (default)
  pythonw main.py           Same, with no console window
  python main.py --console  Run in the terminal, logging to stdout (Ctrl+C to stop)
  python main.py --once     Apply the profile for the current game once, then exit

Config and log live in %APPDATA%\\SonarUpdater (see config.py).
"""

import logging
import logging.handlers
import sys
import threading

import config
import winutil
from config import GameProfiles
from controller import Controller, run_forever
from sonar_manager import SonarManager
from steam_local import SteamLocal

POLL_INTERVAL = 2.0  # seconds; reading the registry is free, Sonar is only hit on change

log = logging.getLogger("sonarupdater")


def _setup_logging() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(
            config.LOG_PATH, maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
    ]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
    )


def main() -> int:
    once = "--once" in sys.argv
    console = "--console" in sys.argv

    _setup_logging()
    if not once and not winutil.acquire_single_instance():
        log.warning("SonarUpdater is already running – exiting")
        return 1

    config.ensure_config_file()
    controller = Controller(SteamLocal(), SonarManager(), GameProfiles())
    stop = threading.Event()

    if once:
        controller.tick()
        return 0

    if console:
        log.info("Console mode (Ctrl+C to stop)")
        try:
            run_forever(controller, stop, POLL_INTERVAL)
        except KeyboardInterrupt:
            stop.set()
        return 0

    from tray import Tray  # imported late: --once/--console don't need a GUI

    tray = Tray(controller, stop)
    controller.on_change = tray.on_status
    controller.on_notify = tray.notify
    threading.Thread(
        target=run_forever, args=(controller, stop, POLL_INTERVAL),
        daemon=True, name="sonar-poll",
    ).start()
    log.info("Started (tray mode)")
    tray.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
