import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from config import GameProfiles, parse_mappings
from controller import Controller
from sonar_manager import SonarUnavailable, find_match
from steam_local import RunningGame, parse_library_paths, parse_manifest_name

CONFIGS = [{"id": str(i), "name": n} for i, n in enumerate(
    ["Custom", "Apex Legends", "Path of Exile", "Path of Exile 2",
     "Hunt: Showdown", "Valorant Pro Preset", "Custom EQ 2"])]


def names(c):
    return c["name"] if c else None


# -- matching ---------------------------------------------------------------

def test_exact_beats_substring():
    assert names(find_match("custom", CONFIGS)) == "Custom"
    assert names(find_match("Path of Exile", CONFIGS)) == "Path of Exile"


def test_unique_substring_either_direction():
    assert names(find_match("Valorant", CONFIGS)) == "Valorant Pro Preset"
    assert names(find_match("Hunt: Showdown 1896", CONFIGS)) == "Hunt: Showdown"


def test_ambiguous_returns_none():
    assert find_match("Path of", CONFIGS) is None


def test_short_names_never_substring_match():
    assert find_match("EQ", CONFIGS) is None


def test_no_match():
    assert find_match("Tetris", CONFIGS) is None


# -- steam parsing ----------------------------------------------------------

def test_parse_library_paths():
    vdf = '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"E:\\\\Steam"\n\t}\n' \
          '\t"1"\n\t{\n\t\t"path"\t\t"D:\\\\Games\\\\SteamLib"\n\t}\n}'
    assert parse_library_paths(vdf) == [Path(r"E:\Steam"), Path(r"D:\Games\SteamLib")]


def test_parse_manifest_name_takes_top_level():
    acf = '"AppState"\n{\n\t"appid"\t\t"1"\n\t"name"\t\t"Elden Ring"\n' \
          '\t"UserConfig"\n\t{\n\t\t"name"\t\t"Other"\n\t}\n}'
    assert parse_manifest_name(acf) == "Elden Ring"


# -- config -----------------------------------------------------------------

def test_parse_mappings_strips_comments_and_default():
    default, items = parse_mappings({"_comment": ["x"], "default": "Mine", "A": "B"})
    assert default == "Mine" and items == {"A": "B"}


def test_lookup_by_id_then_name_case_insensitive(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"1245620": "By Id", "ELDEN RING": "By Name"}))
    p = GameProfiles(f)
    assert p.lookup(1245620, "Elden Ring") == "By Id"
    assert p.lookup(1, "elden ring") == "By Name"
    assert p.lookup(2, "Nope") is None


def test_invalid_reload_keeps_previous(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"default": "X", "A": "B"}))
    p = GameProfiles(f)
    f.write_text("{ not json")
    p.reload_if_changed(force=True)
    assert p.default == "X" and p.lookup(0, "a") == "B"


# -- controller -------------------------------------------------------------

class FakeSteam:
    def __init__(self): self.game = None
    def get_running_game(self): return self.game


class FakeSonar:
    def __init__(self):
        self.selected = "Custom"
        self.down = False
        self.selects = []

    def _check(self):
        if self.down:
            raise SonarUnavailable("down")

    def get_selected_game_config(self):
        self._check()
        return {"name": self.selected}

    extra = ()
    def configs_changed(self):
        self._check()
        return bool(self.extra) and not getattr(self, "_seen", False) and not setattr(self, "_seen", True)

    def find_config(self, name):
        self._check()
        return find_match(name, CONFIGS + list(self.extra))

    def select_config(self, name):
        self._check()
        m = find_match(name, CONFIGS + list(self.extra))
        if m:
            self.selected = m["name"]
            self.selects.append(m["name"])
        return m


@pytest.fixture
def rig(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"default": "Custom", "Hunt: Showdown 1896": "Hunt: Showdown"}))
    steam, sonar = FakeSteam(), FakeSonar()
    return steam, sonar, Controller(steam, sonar, GameProfiles(f))


def test_switches_on_game_and_back_to_default(rig):
    steam, sonar, c = rig
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    assert sonar.selected == "Apex Legends" and c.status.game == "Apex Legends"
    steam.game = None
    c.tick()
    assert sonar.selected == "Custom" and c.status.game is None


def test_explicit_mapping_used(rig):
    steam, sonar, c = rig
    steam.game = RunningGame(2, "Hunt: Showdown 1896")
    c.tick()
    assert sonar.selected == "Hunt: Showdown"


def test_manual_change_mid_game_not_overridden(rig):
    steam, sonar, c = rig
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    sonar.selected = "Custom EQ 2"
    c.tick()
    c.tick()
    assert sonar.selected == "Custom EQ 2"


def test_unknown_game_keeps_profile(rig):
    steam, sonar, c = rig
    steam.game = RunningGame(3, "Tetris")
    c.tick()
    assert sonar.selects == [] and c.status.profile == "Custom"


def test_sonar_down_then_recovers(rig):
    steam, sonar, c = rig
    steam.game = RunningGame(1, "Apex Legends")
    sonar.down = True
    c.tick()
    assert not c.status.sonar_ok and sonar.selects == []
    sonar.down = False
    c._retry_at = 0  # skip backoff wait
    c.tick()
    assert c.status.sonar_ok and sonar.selected == "Apex Legends"


def test_pause_stops_switching(rig):
    steam, sonar, c = rig
    c.set_paused(True)
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    assert sonar.selects == []
    c.set_paused(False)
    c.tick()
    assert sonar.selected == "Apex Legends"


# -- restore previous / notifications / mapping ----------------------------

def make_rig(tmp_path, **extra):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"default": "Custom", **extra}))
    steam, sonar = FakeSteam(), FakeSonar()
    return steam, sonar, Controller(steam, sonar, GameProfiles(f)), f


def test_restore_previous_returns_to_pre_game_profile(tmp_path):
    steam, sonar, c, _ = make_rig(tmp_path, restore_previous=True)
    sonar.selected = "Custom EQ 2"
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    steam.game = RunningGame(9, "Path of Exile 2")  # game to game keeps the original
    c.tick()
    steam.game = None
    c.tick()
    assert sonar.selected == "Custom EQ 2"


def test_default_used_when_restore_off(tmp_path):
    steam, sonar, c, _ = make_rig(tmp_path)
    sonar.selected = "Custom EQ 2"
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    steam.game = None
    c.tick()
    assert sonar.selected == "Custom"


def test_notifications_on_switch_and_can_be_disabled(tmp_path):
    steam, sonar, c, _ = make_rig(tmp_path)
    seen = []
    c.on_notify = lambda t, m: seen.append((t, m))
    steam.game = RunningGame(1, "Apex Legends")
    c.tick()
    assert seen == [("Apex Legends", "Sonar profile: Apex Legends")]

    steam2, sonar2, c2, _ = make_rig(tmp_path, notifications=False)
    seen2 = []
    c2.on_notify = lambda t, m: seen2.append(1)
    steam2.game = RunningGame(1, "Apex Legends")
    c2.tick()
    assert seen2 == []


def test_map_current_game_persists_and_survives_reload(tmp_path):
    steam, sonar, c, f = make_rig(tmp_path, **{"_comment": ["keep me"]})
    assert c.map_current_game() == "No game is running"
    steam.game = RunningGame(77, "Some Game")
    c.tick()                       # no profile for it: stays on Custom
    sonar.selected = "Path of Exile"
    assert c.map_current_game() == "Some Game → Path of Exile"
    data = json.loads(f.read_text())
    assert data["77"] == "Path of Exile" and data["_comment"] == ["keep me"]
    assert c._profiles.lookup(77, None) == "Path of Exile"


def test_misses_are_cached(monkeypatch, tmp_path):
    import steam_local
    s = steam_local.SteamLocal()
    calls = []
    monkeypatch.setattr(s, "_library_dirs", lambda: calls.append(1) or [tmp_path])
    assert s._lookup_name(5) is None and s._lookup_name(5) is None
    assert len(calls) == 1


def test_bad_sonar_response_is_unavailable():
    from sonar_manager import SonarManager
    m = SonarManager()

    class R:
        def json(self): return {"not": "a list"}
    m._request = lambda *a, **k: R()
    with pytest.raises(SonarUnavailable):
        m.get_configs()


def test_new_sonar_profile_picked_up_while_game_running(tmp_path, monkeypatch):
    import controller as ctl
    steam, sonar, c, _ = make_rig(tmp_path)
    steam.game = RunningGame(50, "Brand New Game")
    c.tick()
    assert sonar.selects == [] and c._unresolved
    sonar.extra = [{"id": "99", "name": "Brand New Game"}]   # user imports a preset
    c._recheck_at = 0                                          # skip the wait
    c.tick()                                                   # detects change
    c.tick()                                                   # re-applies
    assert sonar.selected == "Brand New Game"


def test_configs_changed_detects_added_and_removed():
    from sonar_manager import SonarManager
    m = SonarManager()
    lists = [[{"id": "1", "name": "A"}], [{"id": "1", "name": "A"}],
             [{"id": "1", "name": "A"}, {"id": "2", "name": "B"}]]
    m._get_list = lambda path: lists.pop(0)
    m.get_configs(None)                 # prime the cache
    assert m.configs_changed() is False  # same list
    assert m.configs_changed() is True   # B appeared
