"""Schema 8: account-wide settings at the root of XPOrbsDB, everything else in per-character PROFILES (ns.Profiles).

The data layer only: the upgrade from every older save, the per-character choice, the profile operations, what a
downgrade to 1.4.x leaves behind, junk saves, /xporbs reset, the status report and the dev bench's restore."""

import copy

import pytest
from conftest import lupa_rt
from test_bench import bench, finish, load_bench, running, tick
from test_bench import make as make_bench
from test_shape_look import reload_db
from test_upgrade_130 import SAVE_130
from test_v102 import load_db

ACCOUNT_KEYS = {
    "version", "profiles", "profileKeys", "minimap", "setupDismissed", "debug", "log", "zoomPoints", "zoomA",
    "zoomB", "zoomMin", "bench",
}  # fmt: skip


def arr(*items):
    """A Lua array as the dict lupa's table_from(recursive) wants."""
    return {i + 1: x for i, x in enumerate(items)}


def py(value):
    """A Lua table as nested dicts (arrays keep their integer keys, like the saves below)."""
    if lupa_rt.lua_type(value) != "table":
        return value
    return {k: py(value[k]) for k in value.keys()}


def without_log(value):
    out = dict(value)
    out.pop("log", None)
    return out


# Every key the released 1.4.1 stored, all different from the default (git show v1.4.1:Core.lua), schema 7. The active
# look keys agree with the current shape's own entry, as a real save does.
SAVE_141 = {
    "version": 7,
    "enabled": False,
    "density": 150,
    "cap": 25,
    "size": 20,
    "opacity": 80,
    "flightTime": 0.75,
    "flightMode": "speed",
    "flightSpeed": 160,
    "color": arr(0.2, 0.4, 0.6),
    "classColor": True,
    "restedTint": False,
    "restedColor": arr(0.5, 0.25, 0.75),
    "trail": False,
    "trailOpacity": 55,
    "questBursts": False,
    "exploreBursts": False,
    "targetFrame": "MainStatusTrackingBarContainer",
    "showAtMax": True,
    "sound": False,
    "soundVoice": "swish",
    "soundVolume": 150,
    "debug": True,
    "previewCluster": True,
    "unknownOrigin": "off",
    "zoomSpread": False,
    "style": "crossfade",
    "popMode": "direct",
    "flightPath": "helix",
    "orbShape": "bubble",
    "blend": "solid",
    "pulse": True,
    "sparkle": False,
    "crackleSpeed": 120,
    "shapeLook": {
        "starlight": {"size": 12, "density": 200, "opacity": 90, "blend": "natural", "pulse": False,
                      "sparkle": True, "crackleSpeed": 100},
        "retro": {"size": 3, "density": 125, "opacity": 70, "blend": "solid", "pulse": False,
                  "sparkle": False, "crackleSpeed": 100},
        "bubble": {"size": 20, "density": 150, "opacity": 80, "blend": "solid", "pulse": True,
                   "sparkle": False, "crackleSpeed": 120},
        "crackle": {"size": 9, "density": 75, "opacity": 60, "blend": "natural", "pulse": False,
                    "sparkle": True, "crackleSpeed": 180},
    },
    "glow": False,
    "glowShape": "vertical",
    "glowIntensity": 150,
    "glowOffsetX": 17,
    "glowOffsetY": -9,
    "setupDismissed": True,
    "minimap": {"hide": True, "minimapPos": 211},
    "zoomAnchor": False,
    "zoomA": 12,
    "zoomB": 222,
    "zoomMin": 3,
    "zoomPoints": arr({"z": 5, "off": 30}, {"z": 12, "off": 21}),
    "log": arr("10.5 an old log line"),
    "colorHS": {"color": arr(0.5, 0.6), "restedColor": arr(0.1, 0.2)},
}  # fmt: skip

# what 1.4.2+ added to the defaults after 1.4.1: filled in on load
ADDED_AFTER_141 = {
    "orbStrata": "FULLSCREEN_DIALOG",
    "targetAnchor": "fill",
    "glowHeight": 0,
    "color2": {1: 1.0, 2: 80 / 255, 3: 80 / 255},
    "color2On": False,
    "colorBalance": 50,
}

ARIA = ("Aria", "Stormvale")
BREN = ("Bren", "Oakfield")
KEY_ARIA = "Aria Stormvale"


def play_as(env, name, surname=None, regional=True, realm="Testrealm"):
    stub = env.ns.stub
    stub.playerName, stub.playerSurname, stub.regional, stub.realm = (
        name,
        surname,
        regional,
        realm,
    )


def play(env, who):
    play_as(env, *who)


def profiles_of(env):
    return env.G.XPOrbsDB.profiles


def result(res):
    """(ok, reason) of an ns.Profiles call (lupa gives a bare bool when only `true` came back)."""
    if isinstance(res, tuple):
        return res[0], res[1] if len(res) > 1 else None
    return res, None


def is_ok(res):
    return result(res)[0] is True


def refused(res):
    ok, reason = result(res)
    return ok is False and isinstance(reason, str) and reason != ""


def same(env, a, b):
    return env.lua.eval("rawequal")(a, b)


def shares_a_table(env, a, b):
    """True when any table (a or b included) is reachable from both."""
    return env.lua.eval("""function(a, b)
        local seen = {}
        local function collect(t)
            if type(t) == "table" and not seen[t] then
                seen[t] = true
                for _, v in pairs(t) do collect(v) end
            end
        end
        collect(a)
        local hit, visited = false, {}
        local function scan(t)
            if type(t) == "table" and not visited[t] then
                visited[t] = true
                if seen[t] then hit = true end
                for _, v in pairs(t) do scan(v) end
            end
        end
        scan(b)
        return hit
    end""")(a, b)


def deep_copy_py(value):
    return copy.deepcopy(value)


def say(env):
    return [str(env.ns.stub.chat[i]) for i in range(1, len(env.ns.stub.chat) + 1)]


# ---------------------------------------------------------------- 1. the upgrade to schema 8


def test_the_stub_player_resolves_to_the_regional_key(env):
    load_db(env, {})
    assert env.ns.CharacterKey() == KEY_ARIA


def test_a_fresh_install_gets_the_split_shape(env):
    env.load_addon()
    env.ns.fire("ADDON_LOADED", "XPOrbs")
    root = env.G.XPOrbsDB
    assert root.version == 8
    assert set(root.keys()) == {
        "version", "profiles", "profileKeys", "minimap", "setupDismissed", "debug", "zoomPoints", "zoomA", "zoomB",
        "zoomMin",
    }  # fmt: skip
    assert set(root.profiles.keys()) == {"Default"}
    assert not set(root.profiles.Default.keys()) & ACCOUNT_KEYS
    assert len(list(root.profileKeys.keys())) == 0
    assert same(env, env.ns.db, root.profiles.Default) and same(
        env, env.ns.account, root
    )
    defaults = py(env.ns.defaults)
    assert py(root.profiles.Default) == {
        k: v for k, v in defaults.items() if k not in ACCOUNT_KEYS
    }
    assert env.ns.Profiles.Current() == "Default"


def test_the_account_key_set_is_the_one_table(env):
    env.load_addon()
    assert {k: v for k, v in py(env.ns.ACCOUNT_KEYS).items()} == {
        k: True for k in ACCOUNT_KEYS
    }


def test_golden_141_save_every_setting_arrives_in_default_unchanged(env):
    load_db(env, SAVE_141)
    root = py(env.G.XPOrbsDB)
    default = root["profiles"]["Default"]
    for key, value in SAVE_141.items():
        if key in ACCOUNT_KEYS:
            continue
        assert default[key] == value, key
    for key, value in ADDED_AFTER_141.items():
        assert default[key] == value
    # nothing invented in the profile either
    assert set(default) == (set(SAVE_141) - ACCOUNT_KEYS) | set(ADDED_AFTER_141)


def test_golden_141_save_every_account_key_stays_at_the_root(env):
    load_db(env, SAVE_141)
    root = py(env.G.XPOrbsDB)
    for key in ACCOUNT_KEYS - {"version", "profiles", "profileKeys", "log", "bench"}:
        assert root[key] == SAVE_141[key], key
    assert (
        root["log"][1] == "10.5 an old log line"
    )  # (the load itself may append lines)
    assert root["version"] == 8
    assert root["profileKeys"] == {}
    assert set(root) == {
        "version", "profiles", "profileKeys", "minimap", "setupDismissed", "debug", "log", "zoomPoints", "zoomA",
        "zoomB", "zoomMin",
    }  # fmt: skip
    assert set(root["profiles"]) == {"Default"}


def test_golden_141_save_activates_default_for_the_character(env):
    load_db(env, SAVE_141)
    assert env.ns.Profiles.Current() == "Default"
    assert same(env, env.ns.db, env.G.XPOrbsDB.profiles.Default)
    assert env.ns.db.cap == 25 and env.ns.account.zoomA == 12


def test_golden_130_save_goes_through_7_to_8(env):
    load_db(env, SAVE_130)
    root = py(env.G.XPOrbsDB)
    default = root["profiles"]["Default"]
    assert root["version"] == 8
    assert not set(default) & ACCOUNT_KEYS
    assert set(root) - ACCOUNT_KEYS == set()
    # the 1.4.0 look upgrade still happened, inside the profile
    assert default["orbShape"] == "starlight"
    star = default["shapeLook"]["starlight"]
    assert (star["size"], star["density"], star["opacity"], star["blend"]) == (
        20,
        300,
        100,
        "natural",
    )
    assert (
        default["flightMode"] == "time"
        and default["flightSpeed"] == 170
        and default["flightTime"] == 0.6
    )
    assert (
        default["sound"] is False
        and default["soundVoice"] == "coin"
        and default["soundVolume"] == 100
    )
    assert default["targetFrame"] == "PlayerFrame" and default["style"] == "crossfade"
    assert (
        default["flightPath"] == "helix"
        and default["glowShape"] == "round"
        and default["glowOffsetX"] == 7
    )
    assert default["zoomAnchor"] is False
    for key in (
        "setupDismissed",
        "minimap",
        "debug",
        "zoomA",
        "zoomB",
        "zoomMin",
        "zoomPoints",
    ):
        assert key not in default
    assert root["debug"] is True and root["setupDismissed"] is True
    assert root["minimap"]["minimapPos"] == 123 and root["minimap"]["hide"] is False
    assert (root["zoomA"], root["zoomB"], root["zoomMin"]) == (12, 200, 3)
    assert root["zoomPoints"] == {1: {"z": 5, "off": 30}, 2: {"z": 10, "off": 22}}
    assert root["log"][1] == "an old log line"


@pytest.mark.parametrize(
    "save", [{}, SAVE_141, SAVE_130], ids=["fresh", "v141", "v130"]
)
def test_a_second_load_changes_nothing(env, save):
    load_db(env, save)
    first = without_log(py(env.G.XPOrbsDB))
    reload_db(env)
    assert without_log(py(env.G.XPOrbsDB)) == first
    reload_db(env)
    assert without_log(py(env.G.XPOrbsDB)) == first


def test_init_db_twice_in_one_session_changes_nothing(env):
    load_db(env, SAVE_141)
    before = without_log(py(env.G.XPOrbsDB))
    db = env.ns.db
    env.lua.eval("function(ns) ns:InitDB() end")(env.ns)
    assert without_log(py(env.G.XPOrbsDB)) == before
    assert same(env, env.ns.db, db)  # still the same table


def test_a_newer_version_number_is_never_stamped_down(env):
    load_db(env, {"version": 9, "profiles": {"Default": {"cap": 31}}})
    assert env.G.XPOrbsDB.version == 9 and env.ns.db.cap == 31


def test_a_schema_7_save_is_stamped_8_and_a_flat_old_migration_still_runs_on_it(env):
    # a 1.0-era colour (still the v4 default) is replaced; the flat migrations run before the move into Default
    load_db(
        env,
        {
            "version": 4,
            "color": arr(0.20, 0.50, 1.00),
            "flightTime": 0.75,
            "style": "wide",
        },
    )
    default = py(env.G.XPOrbsDB.profiles.Default)
    assert env.G.XPOrbsDB.version == 8
    assert default["color"] == {1: 0.72, 2: 0.28, 3: 1.0}  # the new default
    assert default["style"] == "popstream" and default["popMode"] == "nameplate"
    assert default["flightTime"] == 1.0


# ---------------------------------------------------------------- 2. one character, one profile


def test_two_characters_share_default(env):
    play(env, ARIA)
    load_db(env, {})
    env.ns.db.cap = 30
    play(env, BREN)
    reload_db(env)
    assert env.ns.Profiles.Current() == "Default" and env.ns.db.cap == 30
    env.ns.db.trailOpacity = 55
    play(env, ARIA)
    reload_db(env)
    assert env.ns.db.trailOpacity == 55


def test_a_character_that_picks_its_own_profile_does_not_leak_either_way(env):
    play(env, ARIA)
    load_db(env, {})
    env.ns.db.cap = 30  # Default
    play(env, BREN)
    reload_db(env)
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert env.ns.Profiles.Current() == "Solo"
    env.ns.db.cap = 10
    env.ns.db.color[1] = 0.11
    default = profiles_of(env).Default
    assert default.cap == 30 and default.color[1] == pytest.approx(
        0.72
    )  # nothing leaked out of Solo
    play(env, ARIA)
    reload_db(env)
    assert env.ns.Profiles.Current() == "Default"
    env.ns.db.cap = 31
    assert profiles_of(env).Solo.cap == 10  # nothing leaked into Solo
    # the choice survives a reload
    play(env, BREN)
    reload_db(env)
    assert env.ns.Profiles.Current() == "Solo" and env.ns.db.cap == 10
    assert py(env.G.XPOrbsDB.profileKeys) == {"Bren Oakfield": "Solo"}


def test_the_same_first_name_with_another_surname_is_a_different_character(env):
    play_as(env, "Aria", "Stormvale")
    load_db(env, {})
    assert is_ok(env.ns.Profiles.New("Solo"))
    play_as(env, "Aria", "Brightwater")
    reload_db(env)
    assert env.ns.CharacterKey() == "Aria Brightwater"
    assert env.ns.Profiles.Current() == "Default"
    play_as(env, "Aria", "Stormvale")
    reload_db(env)
    assert env.ns.Profiles.Current() == "Solo"
    assert py(env.G.XPOrbsDB.profileKeys) == {"Aria Stormvale": "Solo"}


def test_the_non_regional_key_is_name_dash_realm_and_ignores_the_surname(env):
    play_as(env, "Aria", "Stormvale", regional=False, realm="Moonbrook")
    load_db(env, {})
    assert env.ns.CharacterKey() == "Aria - Moonbrook"
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert py(env.G.XPOrbsDB.profileKeys) == {"Aria - Moonbrook": "Solo"}
    play_as(env, "Aria", "Other", regional=False, realm="Moonbrook")
    reload_db(env)
    assert (
        env.ns.Profiles.Current() == "Solo"
    )  # the surname plays no part off the regional path
    play_as(env, "Aria", "Stormvale", regional=False, realm="Elsewhere")
    reload_db(env)
    assert env.ns.Profiles.Current() == "Default"


def test_the_regional_key_never_uses_the_realm(env):
    play_as(env, "Aria", "Stormvale", regional=True, realm="Moonbrook")
    load_db(env, {})
    assert is_ok(env.ns.Profiles.New("Solo"))
    play_as(env, "Aria", "Stormvale", regional=True, realm="Elsewhere")
    reload_db(env)
    assert env.ns.Profiles.Current() == "Solo"


def test_a_regional_name_without_a_surname_is_just_the_name(env):
    for surname in (None, ""):
        play_as(env, "Aria", surname)
        load_db(env, {})
        assert env.ns.CharacterKey() == "Aria"


def test_unit_name_is_the_fallback_when_unit_name_unmodified_is_missing(env):
    env.G.UnitNameUnmodified = None
    env.G.UnitName = env.lua.eval("function() return 'Aria', 'Stormvale' end")
    load_db(env, {})
    assert env.ns.CharacterKey() == KEY_ARIA


def _bad_identity(env, how):
    stub = env.ns.stub
    if how == "no name":
        play_as(env, None, "Stormvale")
    elif how == "empty name":
        play_as(env, "", "Stormvale")
    elif how == "non-string name":
        stub.playerName = 5
    elif how == "unknown object":
        env.G.UNKNOWNOBJECT = "Unknown"
        play_as(env, "Unknown", None)
    elif how == "secret name":
        env.G.issecretvalue = env.lua.eval("function(v) return v == 'Hidden' end")
        play_as(env, "Hidden", "Stormvale")
    elif how == "secret surname":
        env.G.issecretvalue = env.lua.eval("function(v) return v == 'Hidden' end")
        play_as(env, "Aria", "Hidden")
    elif how == "no realm":
        play_as(env, "Aria", "Stormvale", regional=False, realm=None)
    elif how == "empty realm":
        play_as(env, "Aria", "Stormvale", regional=False, realm="")
    elif how == "api errors":
        env.G.UnitNameUnmodified = env.lua.eval("function() error('boom') end")
    elif how == "regional api errors":
        env.G.RegionalUniqueNamesEnabled = env.lua.eval("function() error('boom') end")
    elif how == "no api at all":
        env.G.UnitNameUnmodified = None
        env.G.UnitName = None


BAD_IDENTITIES = [
    "no name", "empty name", "non-string name", "unknown object", "secret name", "secret surname", "no realm",
    "empty realm", "api errors", "regional api errors", "no api at all",
]  # fmt: skip


@pytest.mark.parametrize("how", BAD_IDENTITIES)
def test_no_character_key_means_default_and_nothing_is_recorded(env, how):
    save = {
        "profiles": {"Default": {"cap": 30}, "Solo": {"cap": 10}},
        "profileKeys": {"Aria Stormvale": "Solo"},
    }
    _bad_identity(env, how)
    load_db(env, save)
    assert env.ns.CharacterKey() is None
    assert env.ns.Profiles.Current() == "Default" and env.ns.db.cap == 30
    assert py(env.G.XPOrbsDB.profileKeys) == {
        "Aria Stormvale": "Solo"
    }  # untouched, nothing added
    # picking a profile can't be remembered without a key: refused, and still nothing recorded
    assert refused(env.ns.Profiles.Switch("Solo"))
    assert refused(env.ns.Profiles.New("Fresh"))
    assert py(env.G.XPOrbsDB.profileKeys) == {"Aria Stormvale": "Solo"}
    assert set(py(env.G.XPOrbsDB.profiles)) == {"Default", "Solo"}


def test_switching_back_to_default_removes_the_entry(env):
    load_db(env, {})
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert py(env.G.XPOrbsDB.profileKeys) == {KEY_ARIA: "Solo"}
    assert is_ok(env.ns.Profiles.Switch("Default"))
    assert py(env.G.XPOrbsDB.profileKeys) == {}
    assert is_ok(env.ns.Profiles.Switch("Solo"))
    assert py(env.G.XPOrbsDB.profileKeys) == {KEY_ARIA: "Solo"}


def test_list_has_default_first_then_sorted(env):
    load_db(env, {})
    for name in ("Zeta", "alpha", "Beta"):
        assert is_ok(env.ns.Profiles.New(name))
    names = py(env.ns.Profiles.List())
    assert [names[i] for i in sorted(names)] == ["Default", "alpha", "Beta", "Zeta"]


def test_switch_to_an_unknown_profile_is_refused(env):
    load_db(env, {})
    assert refused(env.ns.Profiles.Switch("Nope"))
    assert env.ns.Profiles.Current() == "Default"


# ---------------------------------------------------------------- 3. the operations


def test_new_is_a_copy_of_the_current_profile_and_switches_to_it(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    assert env.ns.Profiles.Current() == "Raiding"
    p = profiles_of(env)
    assert py(p.Raiding) == py(p.Default)
    assert same(env, env.ns.db, p.Raiding) and not same(env, p.Raiding, p.Default)
    assert py(env.G.XPOrbsDB.profileKeys) == {KEY_ARIA: "Raiding"}


def test_copies_are_deep_nothing_is_shared_between_profiles(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    p = profiles_of(env)
    assert not shares_a_table(env, p.Default, p.Raiding)
    before = py(p.Default)
    env.ns.db.color[1] = 0.01
    env.ns.db.shapeLook.bubble.size = 11
    env.ns.db.colorHS.color[1] = 0.99
    assert py(p.Default) == before
    # the other way round
    assert is_ok(env.ns.Profiles.Switch("Default"))
    env.ns.db.restedColor[2] = 0.02
    env.ns.db.shapeLook.retro.density = 25
    assert (
        p.Raiding.restedColor[2] == pytest.approx(0.25)
        and p.Raiding.shapeLook.retro.density == 125
    )


def test_copy_from_overwrites_in_place_with_a_deep_copy(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    p = profiles_of(env)
    env.ns.db.cap = 11
    env.ns.db.shapeLook.bubble.size = 9
    env.ns.db.extraUnknown = "gone"
    table = env.ns.db
    default_before = py(p.Default)
    assert is_ok(env.ns.Profiles.CopyFrom("Default"))
    assert same(env, env.ns.db, table) and same(
        env, env.ns.db, p.Raiding
    )  # identity kept
    assert py(p.Raiding) == default_before and py(p.Default) == default_before
    assert not shares_a_table(env, p.Default, p.Raiding)
    env.ns.db.shapeLook.bubble.size = 13
    assert p.Default.shapeLook.bubble.size == 20


def test_copy_from_refuses_unknown_and_self(env):
    load_db(env, {})
    assert refused(env.ns.Profiles.CopyFrom("Nope"))
    assert refused(
        env.ns.Profiles.CopyFrom("Default")
    )  # the current profile onto itself
    assert refused(env.ns.Profiles.CopyFrom(None))


def test_delete_repoints_every_character_and_switches_off_it(env):
    play(env, ARIA)
    load_db(env, {})
    assert is_ok(env.ns.Profiles.New("Raiding"))
    assert is_ok(env.ns.Profiles.New("Questing"))
    play(env, BREN)
    reload_db(env)
    assert is_ok(env.ns.Profiles.Switch("Raiding"))
    play(env, ARIA)
    reload_db(env)
    assert env.ns.Profiles.Current() == "Questing"
    assert is_ok(env.ns.Profiles.Delete("Raiding"))  # not the current one
    assert env.ns.Profiles.Current() == "Questing"
    assert py(env.G.XPOrbsDB.profileKeys) == {
        KEY_ARIA: "Questing"
    }  # Bren's entry is gone too
    assert "Raiding" not in py(profiles_of(env))
    assert is_ok(env.ns.Profiles.Delete("Questing"))  # the current one
    assert env.ns.Profiles.Current() == "Default" and same(
        env, env.ns.db, profiles_of(env).Default
    )
    assert py(env.G.XPOrbsDB.profileKeys) == {}
    play(env, BREN)
    reload_db(env)
    assert env.ns.Profiles.Current() == "Default"


def test_delete_refuses_default_and_unknown(env):
    load_db(env, {})
    assert refused(env.ns.Profiles.Delete("Default"))
    assert refused(env.ns.Profiles.Delete("default"))
    assert refused(env.ns.Profiles.Delete("Nope"))
    assert "Default" in py(profiles_of(env))


def test_reset_resets_only_the_active_profile_in_place(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    p = profiles_of(env)
    env.ns.db.cap = 22
    table = env.ns.db
    default_before = py(p.Default)
    account_before = without_log(py(env.G.XPOrbsDB))
    del account_before["profiles"], account_before["profileKeys"]
    assert is_ok(env.ns.Profiles.Reset())
    assert same(env, env.ns.db, table)
    defaults = py(env.ns.defaults)
    assert py(env.ns.db) == {k: v for k, v in defaults.items() if k not in ACCOUNT_KEYS}
    assert py(p.Default) == default_before
    after = without_log(py(env.G.XPOrbsDB))
    del after["profiles"], after["profileKeys"]
    assert after == account_before
    assert py(env.G.XPOrbsDB.profileKeys) == {KEY_ARIA: "Raiding"}


def test_slash_reset_is_the_current_profile_only_and_keeps_every_account_key(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    root = env.G.XPOrbsDB
    root.bench = env.lua.table_from({"schema": 2, "runs": {}}, recursive=True)
    minimap = root.minimap
    before = without_log(py(root))
    default_before = py(root.profiles.Default)
    env.ns.db.cap = 5
    env.G.SlashCmdList.XPORBS("reset")
    assert env.ns.db.cap == 40
    after = py(root)
    assert after["profiles"]["Default"] == default_before
    for key in (
        "minimap",
        "setupDismissed",
        "debug",
        "zoomPoints",
        "zoomA",
        "zoomB",
        "zoomMin",
        "bench",
        "version",
        "profileKeys",
    ):
        assert after[key] == before[key], key
    assert after["minimap"] == {"hide": True, "minimapPos": 211}
    assert same(env, root.minimap, minimap)
    assert any("this profile's settings reset to defaults" in line for line in say(env))


def test_the_help_text_says_reset_is_for_this_profile(env):
    load_db(env, {})
    env.G.SlashCmdList.XPORBS("help")
    line = next(x for x in say(env) if "/xporbs reset" in x)
    assert "profile" in line


def test_minimap_position_survives_every_operation(env):
    load_db(env, SAVE_141)
    minimap = env.G.XPOrbsDB.minimap

    def intact():
        assert (
            env.G.XPOrbsDB.minimap.minimapPos == 211
            and env.G.XPOrbsDB.minimap.hide is True
        )
        assert same(env, env.G.XPOrbsDB.minimap, minimap) and same(
            env, env.ns.account.minimap, minimap
        )
        assert env.ns.db.minimap is None

    for op in (
        lambda: env.ns.Profiles.New("Raiding"),
        lambda: env.ns.Profiles.Switch("Default"),
        lambda: env.ns.Profiles.Switch("Raiding"),
        lambda: env.ns.Profiles.CopyFrom("Default"),
        lambda: env.ns.Profiles.Reset(),
        lambda: env.ns.Profiles.Delete("Raiding"),
        lambda: env.G.SlashCmdList.XPORBS("reset"),
        lambda: reload_db(env),
    ):
        op()
        intact()


def test_calibration_and_flags_are_account_wide_across_a_switch(env):
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    acct = env.ns.account
    assert (acct.zoomA, acct.zoomB, acct.zoomMin) == (
        12,
        222,
        3,
    ) and acct.setupDismissed is True
    assert env.ns.db.zoomAnchor is False  # zoomAnchor itself stays per profile
    env.ns.db.zoomAnchor = True
    assert is_ok(env.ns.Profiles.Switch("Default"))
    assert env.ns.db.zoomAnchor is False and (
        env.ns.account.zoomA,
        env.ns.account.zoomB,
    ) == (12, 222)


# ---------------------------------------------------------------- 4. downgrade and reset in 1.4.3


def test_return_from_a_143_downgrade_strips_the_root_leftovers_and_keeps_the_profiles(
    env,
):
    play(env, ARIA)
    save = {
        "version": 8,
        "profiles": {"Default": {"cap": 30, "shapeLook": py_shape(31)}, "Raiding": {"cap": 22, "orbShape": "retro"}},
        "profileKeys": {KEY_ARIA: "Raiding"},
        "minimap": {"hide": True, "minimapPos": 77},
        "zoomA": 33,
        # what 1.4.3 filled in at the root while the player was away
        "enabled": True, "cap": 99, "size": 9, "color": arr(0.1, 0.1, 0.1), "orbShape": "bubble",
        "shapeLook": py_shape(8), "targetFrame": "OldFrame", "colorHS": {"color": arr(0.4, 0.4)},
        "glowOffsetX": 55, "trail": False, "zoomAnchor": False, "style": "stream", "flightTime": 0.5,
        "mystery": "keep me",
    }  # fmt: skip
    load_db(env, save)
    root = py(env.G.XPOrbsDB)
    for key in (
        "enabled",
        "cap",
        "size",
        "color",
        "orbShape",
        "shapeLook",
        "targetFrame",
        "colorHS",
        "glowOffsetX",
        "trail",
        "zoomAnchor",
        "style",
        "flightTime",
    ):
        assert key not in root, key
    assert root["mystery"] == "keep me"  # unknown keys are left alone
    assert (
        root["profiles"]["Default"]["cap"] == 30
        and root["profiles"]["Raiding"]["cap"] == 22
    )
    assert root["profiles"]["Raiding"]["orbShape"] == "retro"
    assert root["profiles"]["Default"]["shapeLook"]["starlight"]["size"] == 31
    assert root["profileKeys"] == {KEY_ARIA: "Raiding"}
    assert root["minimap"] == {"hide": True, "minimapPos": 77} and root["zoomA"] == 33
    assert env.ns.Profiles.Current() == "Raiding" and env.ns.db.cap == 22
    assert set(root) - ACCOUNT_KEYS == {"mystery"}
    again = without_log(root)
    reload_db(env)
    assert without_log(py(env.G.XPOrbsDB)) == again


def py_shape(starlight_size):
    return {"starlight": {"size": starlight_size, "density": 100, "opacity": 100, "blend": "natural",
                          "pulse": False, "sparkle": True, "crackleSpeed": 100}}  # fmt: skip


def test_return_from_a_143_reset_the_root_settings_become_default(env):
    # 1.4.3's /xporbs reset deleted profiles and profileKeys, kept version 8 and refilled the defaults at the root
    save = {
        "version": 8,
        "minimap": {"hide": False, "minimapPos": 140},
        "debug": True,
        "log": arr("1 line"),
        "bench": {"schema": 2, "runs": {}},
        "setupDismissed": False,
        "cap": 17, "size": 20, "orbShape": "starlight", "flightMode": "speed", "enabled": True,
        "shapeLook": py_shape(20), "zoomA": 5, "zoomB": 175, "zoomMin": 5, "zoomPoints": {},
        "trail": False, "glowOffsetY": 4,
    }  # fmt: skip
    load_db(env, save)
    root = py(env.G.XPOrbsDB)
    assert root["version"] == 8
    default = root["profiles"]["Default"]
    assert (
        default["cap"] == 17
        and default["trail"] is False
        and default["glowOffsetY"] == 4
    )
    assert default["flightMode"] == "speed"  # a schema-8 save is never migrated again
    assert default["shapeLook"]["starlight"]["size"] == 20
    assert set(root) - ACCOUNT_KEYS == set()
    assert root["profileKeys"] == {}
    assert root["minimap"] == {"hide": False, "minimapPos": 140} and root["bench"] == {
        "schema": 2,
        "runs": {},
    }
    assert not set(default) & ACCOUNT_KEYS
    assert env.ns.Profiles.Current() == "Default"


# ---------------------------------------------------------------- 5. junk shapes


@pytest.mark.parametrize("junk", ["x", 5, True])
def test_profiles_that_is_not_a_table_is_replaced_and_the_root_settings_become_default(
    env, junk
):
    load_db(env, {"version": 8, "profiles": junk, "cap": 21, "zoomA": 40})
    root = py(env.G.XPOrbsDB)
    assert (
        set(root["profiles"]) == {"Default"}
        and root["profiles"]["Default"]["cap"] == 21
    )
    assert "cap" not in root and root["zoomA"] == 40
    assert env.ns.db.cap == 21


@pytest.mark.parametrize("junk", ["x", 5, True])
def test_profile_keys_that_is_not_a_table_becomes_empty(env, junk):
    load_db(env, {"profiles": {"Default": {"cap": 21}}, "profileKeys": junk})
    assert py(env.G.XPOrbsDB.profileKeys) == {}
    assert env.ns.Profiles.Current() == "Default"


def test_profile_keys_entries_that_point_nowhere_or_are_not_strings_are_dropped(env):
    load_db(env, {
        "profiles": {"Default": {"cap": 21}, "Solo": {"cap": 12}},
        "profileKeys": {KEY_ARIA: "Ghost", "Bren Oakfield": "Solo", "Cael Ironwood": 5, 7: "Solo",
                        "Dara Thornfield": "Default"},
    })  # fmt: skip
    assert py(env.G.XPOrbsDB.profileKeys) == {"Bren Oakfield": "Solo"}
    assert (
        env.ns.Profiles.Current() == "Default"
    )  # Aria pointed at a profile that doesn't exist


def test_a_profile_that_is_not_a_table_is_dropped_and_default_always_exists(env):
    load_db(
        env,
        {
            "profiles": {"Broken": "junk", "Solo": {"cap": 12}, "Num": 4},
            "profileKeys": {KEY_ARIA: "Broken"},
        },
    )
    p = py(env.G.XPOrbsDB.profiles)
    assert set(p) == {"Default", "Solo"}
    assert p["Default"]["cap"] == 40  # created from the defaults
    assert py(env.G.XPOrbsDB.profileKeys) == {}
    assert env.ns.Profiles.Current() == "Default"


def test_an_empty_profiles_table_gets_default(env):
    load_db(env, {"profiles": {}})
    assert set(py(env.G.XPOrbsDB.profiles)) == {"Default"} and env.ns.db.cap == 40


def test_a_default_that_is_not_a_table_is_replaced(env):
    load_db(env, {"profiles": {"Default": "junk"}})
    assert env.ns.db.cap == 40 and env.ns.Profiles.Current() == "Default"


def test_profile_settings_are_sanitised_on_load_and_when_switched_to(env):
    load_db(
        env,
        {
            "profiles": {
                "Default": {"cap": 21},
                "Solo": {"cap": 9999, "orbShape": "nonsense", "color": "x"},
            }
        },
    )
    assert is_ok(env.ns.Profiles.Switch("Solo"))
    db = env.ns.db
    assert (
        db.cap == 80
        and db.orbShape == "starlight"
        and db.color[1] == pytest.approx(0.72)
    )
    assert db.version is None and db.profiles is None


def test_junk_account_values_are_repaired_at_the_root(env):
    load_db(
        env,
        {
            "minimap": "x",
            "zoomA": "y",
            "zoomPoints": 5,
            "debug": "yes",
            "setupDismissed": 3,
        },
    )
    root = py(env.G.XPOrbsDB)
    assert (
        root["minimap"] == {"hide": False}
        and root["zoomA"] == 5
        and root["zoomPoints"] == {}
    )
    assert root["debug"] is False and root["setupDismissed"] is False


# ---------------------------------------------------------------- 6. name validation


@pytest.fixture
def fresh(env):
    load_db(env, {})
    return env


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        None,
        5,
        "a|b",
        "|",
        "x" * 33,
        "Default",
        "default",
        "DEFAULT",
        " default ",
    ],
)
def test_bad_profile_names_are_refused_by_new(fresh, name):
    assert refused(fresh.ns.Profiles.New(name))
    assert (
        py(profiles_of(fresh)).keys() == {"Default"}
        and fresh.ns.Profiles.Current() == "Default"
    )


def test_good_profile_names_and_trimming(fresh):
    assert is_ok(fresh.ns.Profiles.New("  Raiding  "))
    assert fresh.ns.Profiles.Current() == "Raiding"
    assert is_ok(fresh.ns.Profiles.New("x" * 32))
    assert is_ok(fresh.ns.Profiles.New("A"))
    assert is_ok(fresh.ns.Profiles.New("two words & more"))


def test_duplicates_are_rejected_case_insensitively(fresh):
    assert is_ok(fresh.ns.Profiles.New("Raiding"))
    for name in ("raiding", "RAIDING", " Raiding "):
        assert refused(fresh.ns.Profiles.New(name))
    assert set(py(profiles_of(fresh))) == {"Default", "Raiding"}


def test_the_length_limit_counts_characters_when_strlenutf8_exists(fresh):
    fresh.G.strlenutf8 = fresh.lua.eval(
        "function(s) local n = 0 for _ in string.gmatch(s, '[^\\128-\\191]') do n = n + 1 end return n end"
    )
    assert is_ok(fresh.ns.Profiles.New("é" * 32))  # 64 bytes, 32 characters
    assert refused(fresh.ns.Profiles.New("é" * 33))


# ---------------------------------------------------------------- 7. the status report and the log


def test_the_status_report_never_names_the_character_or_a_profile(env):
    play(env, ARIA)
    load_db(env, SAVE_141)
    assert is_ok(env.ns.Profiles.New("Raiding"))
    assert is_ok(
        env.ns.Profiles.New("Aria Stormvale")
    )  # players name profiles after their characters
    text = "\n".join(
        str(env.ns.StatusLines()[i]) for i in range(1, len(env.ns.StatusLines()) + 1)
    )
    for forbidden in (
        "Aria",
        "Stormvale",
        "Raiding",
        "Testrealm",
        "profileKeys",
        "Oakfield",
    ):
        assert forbidden not in text, forbidden
    assert "profile: own (3 profiles)" in text
    assert "(db schema 8)" in text
    assert "  profiles" not in text and "  profileKeys" not in text


def test_the_status_report_says_default_and_counts_profiles(env):
    load_db(env, {})
    lines = [
        str(env.ns.StatusLines()[i]) for i in range(1, len(env.ns.StatusLines()) + 1)
    ]
    assert "profile: Default (1 profile)" in lines
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert is_ok(env.ns.Profiles.Switch("Default"))
    lines = [
        str(env.ns.StatusLines()[i]) for i in range(1, len(env.ns.StatusLines()) + 1)
    ]
    assert "profile: Default (2 profiles)" in lines


def test_changed_settings_cover_the_profile_and_the_account_keys(env):
    load_db(env, SAVE_141)
    lines = [
        str(env.ns.StatusLines()[i]) for i in range(1, len(env.ns.StatusLines()) + 1)
    ]
    for expected in (
        "  cap = 25",
        "  zoomA = 12",
        "  zoomB = 222",
        "  setupDismissed = true",
        "  minimap.hide = true",
        "  zoomPoints = 2 entries",
    ):
        assert expected in lines, expected
    assert not any("minimapPos" in x or x.startswith("  log") for x in lines)


def test_profile_operations_log_no_names(env):
    play(env, ARIA)
    load_db(env, {"debug": True})
    assert is_ok(env.ns.Profiles.New("Raiding"))
    assert is_ok(env.ns.Profiles.Switch("Default"))
    assert is_ok(env.ns.Profiles.Delete("Raiding"))
    log = " ".join(str(x) for x in py(env.G.XPOrbsDB.log).values())
    for forbidden in ("Aria", "Stormvale", "Raiding"):
        assert forbidden not in log


def test_debug_and_log_are_account_wide(env):
    load_db(env, {})
    env.G.SlashCmdList.XPORBS("debug on")
    assert env.G.XPOrbsDB.debug is True and env.ns.db.debug is None
    env.lua.eval("function(ns) ns:Log('hello %d', 5) end")(env.ns)
    assert "hello 5" in str(env.G.XPOrbsDB.log[len(env.G.XPOrbsDB.log)])
    assert env.ns.db.log is None
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert env.ns.account.debug is True


# ---------------------------------------------------------------- 8. what a switch refreshes


def test_a_switch_reapplies_the_orb_layer_and_repaints_the_panel(env):
    load_db(env, {"profiles": {"Default": {}, "Solo": {"orbStrata": "LOW"}}})
    calls = []
    env.ns.Orbs = env.lua.table_from({"ApplyStrata": env.lua.eval("function() end")})
    env.ns.Orbs.ApplyStrata = lambda: calls.append("strata")
    env.ns.Options = env.lua.table()
    env.ns.Options.Refresh = lambda *_: calls.append("refresh")
    assert is_ok(env.ns.Profiles.Switch("Solo"))
    assert calls == ["strata", "refresh"]
    calls.clear()
    assert is_ok(env.ns.Profiles.Reset())
    assert calls == ["strata", "refresh"]
    calls.clear()
    assert is_ok(env.ns.Profiles.CopyFrom("Default"))
    assert calls == ["strata", "refresh"]
    calls.clear()
    assert is_ok(
        env.ns.Profiles.Delete("Solo")
    )  # the current profile: Default comes back, so it applies again
    assert calls == ["strata", "refresh"]
    assert is_ok(env.ns.Profiles.New("Extra"))
    assert is_ok(env.ns.Profiles.Switch("Default"))
    calls.clear()
    assert is_ok(
        env.ns.Profiles.Delete("Extra")
    )  # not the current profile: nothing changed
    assert calls == []


def test_the_apply_step_tolerates_missing_modules(env):
    load_db(env, {})
    env.ns.Orbs = None
    env.ns.Options = None
    env.ns.Setup = None
    assert is_ok(env.ns.Profiles.New("Solo"))
    assert is_ok(env.ns.Profiles.Reset())


# ---------------------------------------------------------------- 9. the dev bench


def settled_bench(env):
    """The bench harness, after one more load: the harness pokes values in by hand (a legacy zoom curve, an active size
    that its shape entry disagrees with), which a load rightly sanitises; that is done before anything is measured."""
    e = make_bench(env)
    e.ns.fire("ADDON_LOADED", "XPOrbs")
    return e


def test_the_bench_store_is_account_wide(env):
    e = make_bench(env)
    bench(e, "aoe 1")
    finish(e)
    root = e.G.XPOrbsDB
    assert root.bench is not None and len(root.bench.runs) == 1
    assert e.ns.db.bench is None and root.profiles.Default.bench is None


def test_a_bench_restore_goes_back_to_the_profile_it_was_taken_from(env):
    e = settled_bench(env)
    assert is_ok(e.ns.Profiles.New("Solo"))
    e.ns.db.density, e.ns.db.glowOffsetX = 150, 12
    solo_before = py(e.G.XPOrbsDB.profiles.Solo)
    default_before = py(e.G.XPOrbsDB.profiles.Default)
    bench(e, "max 1")
    tick(e, 60)
    assert running(e) and e.ns.db.density == 300
    # the reload that interrupted the run; meanwhile this character was moved to Default
    e.ns.Bench.frame.scripts.OnUpdate = None
    e.ns.Bench.eventFrame.scripts.OnEvent = None
    e.G.XPOrbsDB.profileKeys = e.lua.table()
    load_bench(e)
    e.ns.fire("ADDON_LOADED", "XPOrbs")
    assert e.ns.Profiles.Current() == "Default"
    assert (
        py(e.G.XPOrbsDB.profiles.Solo) == solo_before
    )  # the snapshot went to Solo, not to where the player is now
    assert py(e.G.XPOrbsDB.profiles.Default) == default_before
    assert e.G.XPOrbsDB.bench.restore is None
    assert any(
        "restored your settings after an interrupted run" in line for line in say(e)
    )


def test_a_bench_snapshot_without_a_name_restores_into_default_and_never_writes_account_keys(
    env,
):
    e = settled_bench(env)
    before = py(e.G.XPOrbsDB.profiles.Default)
    account_before = {
        k: v
        for k, v in without_log(py(e.G.XPOrbsDB)).items()
        if k not in ("profiles", "bench")
    }
    # a snapshot from before schema 8: every db key but `bench`, account keys included, no profile name
    snap = deep_copy_py(before)
    snap.update({"density": 77, "cap": 33, "version": 7, "minimap": {"hide": True}, "debug": True,
                 "zoomA": 99, "setupDismissed": True, "log": arr("x")})  # fmt: skip
    e.G.XPOrbsDB.bench = e.lua.table_from(
        {"schema": 2, "runs": {}, "restore": snap}, recursive=True
    )
    e.ns.fire("ADDON_LOADED", "XPOrbs")
    default = py(e.G.XPOrbsDB.profiles.Default)
    assert default["density"] == 77 and default["cap"] == 33
    for key in (
        "version",
        "minimap",
        "debug",
        "zoomA",
        "setupDismissed",
        "log",
        "profiles",
        "bench",
    ):
        assert key not in default, key
    after = {
        k: v
        for k, v in without_log(py(e.G.XPOrbsDB)).items()
        if k not in ("profiles", "bench")
    }
    assert after == account_before
    assert e.G.XPOrbsDB.bench.restore is None


def test_a_bench_snapshot_for_a_profile_that_is_gone_is_dropped_without_touching_any_profile(
    env,
):
    e = settled_bench(env)
    before = py(e.G.XPOrbsDB.profiles)
    e.G.XPOrbsDB.bench = e.lua.table_from(
        {"schema": 2, "runs": {}, "restore": {"density": 77, "cap": 33}}, recursive=True
    )
    e.G.XPOrbsDB.bench.restoreProfile = "Ghost"
    e.ns.fire("ADDON_LOADED", "XPOrbs")
    assert py(e.G.XPOrbsDB.profiles) == before
    assert (
        e.G.XPOrbsDB.bench.restore is None and e.G.XPOrbsDB.bench.restoreProfile is None
    )


def test_profile_operations_refuse_while_a_bench_runs(env):
    e = make_bench(env)
    assert is_ok(e.ns.Profiles.New("Solo"))
    bench(e, "max 1")
    tick(e, 20)
    assert running(e)
    before = py(e.G.XPOrbsDB)
    for res in (
        e.ns.Profiles.Switch("Default"),
        e.ns.Profiles.New("Other"),
        e.ns.Profiles.CopyFrom("Default"),
        e.ns.Profiles.Delete("Solo"),
        e.ns.Profiles.Reset(),
    ):
        assert refused(res)
        assert "bench" in result(res)[1]
    e.G.SlashCmdList.XPORBS("reset")
    assert any("bench" in line for line in say(e))
    assert py(e.G.XPOrbsDB) == before
    bench(e, "stop")
    assert not running(e)
    assert is_ok(e.ns.Profiles.Switch("Default"))


# ---------------------------------------------------------------- 10. the options panel's plumbing


def test_the_debug_row_and_its_reset_button_work_on_the_account_table(env):
    from test_m5 import build, ctl, show

    m = build(env)
    show(m)
    assert is_ok(m.ns.Profiles.New("Solo"))
    m.account.debug = True
    m.ns.Options.Refresh(m.ns.Options)
    reset = m.opt.resets["debug"]
    assert reset.shown  # it differs from the default: read from the account table
    reset.scripts.OnClick(reset)
    assert m.account.debug is False and m.ns.db.debug is None
    m.stub.click(ctl(m, "debug"))
    assert m.account.debug is True and m.ns.db.debug is None


def test_the_minimap_checkbox_follows_the_account_table_across_a_switch(env):
    from test_m5 import build, ctl, show

    m = build(env)
    show(m)
    m.account.minimap.hide = True
    assert is_ok(m.ns.Profiles.New("Solo"))  # refreshes the panel
    assert ctl(m, "minimap").checked is False
    m.stub.click(ctl(m, "minimap"))
    assert m.account.minimap.hide is False and m.ns.db.minimap is None


def test_a_colour_picker_left_open_across_a_switch_never_writes_into_the_new_profile(
    env,
):
    from test_m5 import build, ctl, show

    m = build(env)
    show(m)
    m.ns.db.color[1], m.ns.db.color[2], m.ns.db.color[3] = 0.3, 0.3, 0.3
    m.stub.click(ctl(m, "color"))
    info = m.G.ColorPickerFrame.info
    assert is_ok(m.ns.Profiles.New("Solo"))
    m.ns.db.color[1], m.ns.db.color[2], m.ns.db.color[3] = 0.6, 0.6, 0.6
    m.G.ColorPickerFrame.r, m.G.ColorPickerFrame.g, m.G.ColorPickerFrame.b = (
        0.9,
        0.9,
        0.9,
    )
    info.swatchFunc()
    info.cancelFunc()
    assert [m.ns.db.color[i] for i in (1, 2, 3)] == pytest.approx([0.6, 0.6, 0.6])
    assert [m.G.XPOrbsDB.profiles.Default.color[i] for i in (1, 2, 3)] == pytest.approx(
        [0.3, 0.3, 0.3]
    )


def _picker_open(m, key="color", rgb=(0.3, 0.3, 0.3)):
    from test_m5 import ctl

    m.ns.db[key][1], m.ns.db[key][2], m.ns.db[key][3] = rgb
    m.stub.click(ctl(m, key))
    return m.G.ColorPickerFrame.info


def _drag(m, info, rgb):
    cp = m.G.ColorPickerFrame
    cp.r, cp.g, cp.b = rgb
    info.swatchFunc()


def _colour(profile, key="color"):
    return [profile[key][i] for i in (1, 2, 3)]


def test_cancelling_a_picker_after_a_switch_gives_the_old_profile_its_colour_back(env):
    from test_m5 import build, show

    m = build(env)
    show(m)
    info = _picker_open(m)
    _drag(m, info, (0.5, 0.5, 0.5))
    assert _colour(m.ns.db) == pytest.approx([0.5, 0.5, 0.5])  # half-dragged on Default
    assert is_ok(m.ns.Profiles.New("Solo"))
    m.ns.db.color[1], m.ns.db.color[2], m.ns.db.color[3] = 0.6, 0.6, 0.6
    info.cancelFunc()
    assert _colour(m.G.XPOrbsDB.profiles.Default) == pytest.approx([0.3, 0.3, 0.3])
    assert _colour(m.ns.db) == pytest.approx([0.6, 0.6, 0.6])


def test_a_picker_dragged_after_a_reset_leaves_the_reset_profile_at_its_defaults(env):
    from test_m5 import build, show

    m = build(env)
    show(m)
    info = _picker_open(m)
    default = py(m.ns.defaults)["color"]
    assert is_ok(m.ns.Profiles.Reset())
    _drag(m, info, (0.9, 0.9, 0.9))
    assert _colour(m.ns.db) == pytest.approx([default[1], default[2], default[3]])


def test_cancelling_a_picker_after_a_reset_leaves_the_reset_profile_at_its_defaults(
    env,
):
    from test_m5 import build, show

    m = build(env)
    show(m)
    info = _picker_open(m)
    default = py(m.ns.defaults)["color"]
    assert is_ok(m.ns.Profiles.Reset())
    info.cancelFunc()
    assert _colour(m.ns.db) == pytest.approx([default[1], default[2], default[3]])


def test_a_picker_across_a_copy_never_writes_into_the_copied_profile(env):
    from test_m5 import build, show

    m = build(env)
    show(m)
    assert is_ok(m.ns.Profiles.New("Solo"))
    m.ns.db.color[1], m.ns.db.color[2], m.ns.db.color[3] = 0.8, 0.7, 0.6
    assert is_ok(m.ns.Profiles.Switch("Default"))
    info = _picker_open(m, rgb=(0.2, 0.2, 0.2))
    assert is_ok(m.ns.Profiles.CopyFrom("Solo"))
    _drag(m, info, (0.9, 0.9, 0.9))
    info.cancelFunc()
    assert _colour(m.ns.db) == pytest.approx([0.8, 0.7, 0.6])


def test_the_epoch_of_a_profile_only_moves_when_it_is_rewritten_in_place(env):
    from test_m5 import build

    m = build(env)
    P = m.ns.Profiles
    default = m.ns.db
    assert P.Epoch(default) == 0 and P.Epoch(m.lua.table()) == 0
    assert is_ok(P.New("Solo"))
    solo = m.ns.db
    assert P.Epoch(default) == 0 and P.Epoch(solo) == 0
    assert is_ok(P.CopyFrom("Default"))
    assert P.Epoch(solo) == 1 and P.Epoch(default) == 0
    assert is_ok(P.Reset())
    assert P.Epoch(solo) == 2


def test_the_normal_open_drag_cancel_and_open_drag_ok_paths_still_work(env):
    from test_m5 import build, show

    m = build(env)
    show(m)
    info = _picker_open(m)
    _drag(m, info, (0.5, 0.5, 0.5))
    assert _colour(m.ns.db) == pytest.approx([0.5, 0.5, 0.5])
    info.cancelFunc()
    assert _colour(m.ns.db) == pytest.approx([0.3, 0.3, 0.3])
    info = _picker_open(m)
    _drag(m, info, (0.7, 0.7, 0.7))  # OK: Blizzard fires no further callback
    assert _colour(m.ns.db) == pytest.approx([0.7, 0.7, 0.7])


# ---------------------------------------------------------------- 11. picking the profile again at PLAYER_LOGIN


def test_a_surname_that_arrives_after_the_load_still_picks_the_characters_profile(env):
    play_as(
        env, "Name", None
    )  # regional names, but the surname isn't known yet: the key is just "Name"
    load_db(env, {"profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
                  "profileKeys": {"Name Surname": "Mine"}})  # fmt: skip
    assert env.ns.Profiles.Current() == "Default"
    play_as(env, "Name", "Surname")
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.Profiles.Current() == "Mine"
    assert same(env, env.ns.db, env.G.XPOrbsDB.profiles.Mine)
    assert env.ns.db.cap == 12
    assert py(env.G.XPOrbsDB.profileKeys) == {"Name Surname": "Mine"}


def test_a_character_that_was_unidentifiable_at_load_gets_its_profile_at_login(env):
    play_as(env, None, None)
    load_db(env, {"profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
                  "profileKeys": {"Name Surname": "Mine"}})  # fmt: skip
    assert env.ns.CharacterKey() is None and env.ns.Profiles.Current() == "Default"
    play_as(env, "Name", "Surname")
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.Profiles.Current() == "Mine"
    assert same(env, env.ns.db, env.G.XPOrbsDB.profiles.Mine)


def test_login_with_the_same_key_changes_nothing(env):
    play_as(env, "Name", "Surname")
    load_db(env, {"profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
                  "profileKeys": {"Name Surname": "Mine"}})  # fmt: skip
    db, keys = env.ns.db, py(env.G.XPOrbsDB.profileKeys)
    assert env.ns.Profiles.Current() == "Mine"
    assert env.ns.Profiles.Resolve() is False
    env.ns.fire("PLAYER_LOGIN")
    assert same(env, env.ns.db, db) and env.ns.Profiles.Current() == "Mine"
    assert py(env.G.XPOrbsDB.profileKeys) == keys


def test_login_never_touches_profile_keys_when_the_character_has_no_pick(env):
    load_db(
        env,
        {
            "profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
            "profileKeys": {"Bren Oakfield": "Mine"},
        },
    )
    assert env.ns.Profiles.Resolve() is False
    assert env.ns.Profiles.Current() == "Default"
    assert py(env.G.XPOrbsDB.profileKeys) == {"Bren Oakfield": "Mine"}


def test_login_changes_nothing_while_a_bench_run_is_active(env):
    play_as(env, "Name", None)
    load_db(env, {"profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
                  "profileKeys": {"Name Surname": "Mine"}})  # fmt: skip
    play_as(env, "Name", "Surname")
    env.ns.Bench = env.lua.eval("{ IsRunning = function() return true end }")
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.Profiles.Current() == "Default"
    env.ns.Bench = None
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.Profiles.Current() == "Mine"


def test_login_falls_back_to_default_when_the_picked_profile_is_gone(env):
    load_db(
        env,
        {
            "profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
            "profileKeys": {KEY_ARIA: "Mine"},
        },
    )
    assert env.ns.Profiles.Current() == "Mine"
    env.G.XPOrbsDB.profiles.Mine = (
        None  # deleted behind the addon's back; profileKeys still points at it
    )
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.Profiles.Current() == "Default"
    assert same(env, env.ns.db, env.G.XPOrbsDB.profiles.Default)


def test_login_without_a_key_changes_nothing(env):
    load_db(
        env,
        {
            "profiles": {"Default": {"cap": 30}, "Mine": {"cap": 12}},
            "profileKeys": {KEY_ARIA: "Mine"},
        },
    )
    play_as(env, None, None)
    assert env.ns.Profiles.Resolve() is False
    assert env.ns.Profiles.Current() == "Mine"


def test_a_login_before_the_data_is_loaded_initialises_it(env):
    env.load_addon()
    env.ns.fire("PLAYER_LOGIN")
    assert env.ns.account is not None and env.ns.Profiles.Current() == "Default"


def test_a_switch_repaints_the_setup_window(env):
    from test_m5 import build

    m = build(env)
    m.slash("setup")
    window_controls = m.ns.Setup.controls
    m.ns.db.glowOffsetX = 40
    assert is_ok(m.ns.Profiles.New("Solo"))
    m.ns.db.glowOffsetX = -30
    assert is_ok(m.ns.Profiles.Switch("Default"))
    assert window_controls["glowOffsetX_value"].text == "40 px"
    m.account.setupDismissed = True
    assert is_ok(m.ns.Profiles.Switch("Solo"))
    assert window_controls["glowOffsetX_value"].text == "-30 px"
    assert (
        window_controls["dismiss"].checked is True
    )  # the account flag does not follow the profile
