"""M3: plate tracker + kill pipeline, driven through the WoW stub (stubs_m3.lua)."""

import pytest
from conftest import TESTS, lua_list

CHAT = "Boar dies, you gain 50 experience."
CHAT_RESTED = "Boar dies, you gain 50 experience. (+25 exp Rested bonus)"


def pin_legacy_anchor(db, account):
    """The zoom anchor is on by default now; tests of the older anchors pin the old off state and curve numbers."""
    db.zoomAnchor = False
    account.zoomA, account.zoomB, account.zoomMin = 10, 500, 2
    db.unknownOrigin = "off"  # likewise the single-point start (the default is now \"wide\")


class Game:
    def __init__(self, env, probe=True, debug=True, pre=None):
        self.env = env
        self.ns = env.ns
        self.stub = env.ns.stub
        env.load_chunk(TESTS / "stubs_m3.lua", "stubs_m3.lua")(env.ns)
        if pre:
            pre(
                env.ns.stub
            )  # e.g. stub.failEvents, before the addon registers its events
        env.load_addon()
        env.ns.fire("ADDON_LOADED", "XPOrbs")
        self.account = env.G.XPOrbsDB  # schema 8: the account-wide root; self.db is the active profile
        self.db = env.ns.db
        self.account.debug = debug
        pin_legacy_anchor(self.db, self.account)
        self.probe = probe
        self.stub.xp, self.stub.xpMax = 0, 1000
        env.ns.fire("PLAYER_ENTERING_WORLD")
        self.calls = env.lua.table()
        self.fake_orbs = None
        if probe:
            self.fake_orbs_on()  # probe=True: Orbs:Burst is replaced by a recorder (bursts() lists the calls)

    def fake_orbs_on(self):
        self.ns.Orbs = self.env.lua.eval(
            "function(calls) return { Burst = function(self, a) calls[#calls + 1] = a end } end"
        )(self.calls)

    def plate(self, unit="nameplate1", **opts):
        return self.stub.addPlate(unit, self.env.lua.table_from(opts))

    def tick(self, dt, n=1):
        for _ in range(n):
            self.stub.tick(dt)

    def chat(self, msg=CHAT):
        self.ns.fire("CHAT_MSG_COMBAT_XP_GAIN", msg)

    def log(self):
        return [str(x) for x in lua_list(self.account.log)] if self.account.log else []

    def has_log(self, needle):
        return any(needle in line for line in self.log())

    def stats(self):
        s = self.ns.Kills.matcher.Stats(self.ns.Kills.matcher)
        return {
            k: s[k] for k in ("tier1", "tier2", "tier4", "dropped", "other")
        }

    def bursts(self):
        return [self.calls[i] for i in range(1, len(self.calls) + 1)]


@pytest.fixture
def game(env):
    return Game(env)


def test_tier2_plate_removed_dead_then_chat(env):
    g = Game(env, probe=False)
    g.fake_orbs_on()
    g.plate(guid="G1", name="Boar", cx=700, cy=400)
    g.tick(0.05)
    g.stub.removePlate("nameplate1", True)
    g.chat()
    g.tick(0.1)
    assert g.stats()["tier2"] == 1 and g.stats()["tier1"] == 0
    (b,) = g.bursts()
    assert (b["x"], b["y"]) == (960, 626.4)  # no target frame: the default estimate
    assert (
        b["n"] == 14 and b["scale"] == 1 and b["nPurple"] == 0 and b["kind"] == "kill"
    )
    assert g.has_log(
        "BURST tier=2 kind=kill amount=50 rested=nil origin=estimate plate=yes"
    )


def test_tier1_unit_died_guid_match(env):
    g = Game(env)
    g.plate(guid="G1", name="Boar", cx=300, cy=200)
    g.tick(0.05)
    env.ns.fire("UNIT_DIED", "G1")
    g.stub.removePlate(
        "nameplate1", True
    )  # removal after UNIT_DIED must not add a second death
    g.chat()
    g.tick(0.1)
    assert g.stats()["tier1"] == 1 and g.stats()["tier2"] == 0
    assert g.has_log("UNIT_DIED guidReadable=true matched=true")
    assert g.has_log(
        "BURST tier=1 kind=kill amount=50 rested=nil origin=estimate plate=yes"
    )


def test_unit_died_after_tier2_is_not_a_duplicate(env):
    g = Game(env)
    g.plate(guid="G1", cx=300, cy=200)
    g.tick(0.05)
    g.stub.removePlate("nameplate1", True)
    env.ns.fire(
        "UNIT_DIED", "G1"
    )  # late: matches the held entry, which already has its tier-2 death
    g.chat()
    g.tick(2.0)
    s = g.stats()
    assert s["tier2"] == 1 and s["tier1"] == 0 and s["dropped"] == 0


def test_unit_died_matches_held_plate_when_not_dead_at_removal(env):
    g = Game(env)
    g.plate(guid="G1", cx=300, cy=200)
    g.tick(0.05)
    g.stub.removePlate(
        "nameplate1", False
    )  # health not yet zero when the plate went away
    env.ns.fire("UNIT_DIED", "G1")
    g.chat()
    g.tick(0.1)
    assert g.stats()["tier1"] == 1


def test_secret_values_fall_through_to_tier4(env):
    g = Game(env)
    secret = g.stub.SECRET
    g.plate(guid=secret, name=secret, cx=secret, cy=secret)
    g.stub.units["nameplate1"].dead = secret
    g.stub.units["nameplate1"].hp = secret
    g.tick(0.05, 3)
    env.ns.fire("UNIT_DIED", secret)
    g.stub.removePlate("nameplate1")
    g.chat()
    g.tick(0.6)
    s = g.stats()
    assert s["tier4"] == 1 and s["tier1"] == 0 and s["tier2"] == 0
    assert g.has_log("UNIT_DIED guidReadable=false matched=false")
    assert g.has_log("PLATE_REMOVED deadReadable=false")


def test_unreadable_guid_on_unit_died_falls_through_to_tier2(env):
    g = Game(env)
    g.plate(guid=g.stub.SECRET, cx=500, cy=300)
    g.tick(0.05)
    env.ns.fire("UNIT_DIED", g.stub.SECRET)
    g.stub.removePlate("nameplate1", True)
    g.chat()
    g.tick(0.1)
    s = g.stats()
    assert s["tier2"] == 1 and s["tier1"] == 0


def test_everything_secret_does_not_crash(env):
    g = Game(env)
    g.plate(guid="G1", cx=1, cy=1)
    g.stub.secretAll = True
    g.tick(0.05, 3)
    env.ns.fire("UNIT_DIED", "G1")
    g.stub.removePlate("nameplate1", True)
    g.chat()
    g.stub.setXP(50)
    g.tick(1.0, 3)
    assert not g.has_log("error")


def test_held_plate_ttl_expires(env):
    g = Game(env)
    g.plate(guid="G1", cx=300, cy=200)
    g.stub.removePlate("nameplate1", False)
    plates = env.ns.Plates
    assert plates.FindByGUID(plates, "G1") is not None
    assert plates.HeldCount(plates) == 1
    g.tick(1.9)
    assert plates.FindByGUID(plates, "G1") is not None
    g.tick(0.2)
    assert plates.FindByGUID(plates, "G1") is None
    assert plates.HeldCount(plates) == 0


def test_retry_and_poller_go_idle(env):
    g = Game(env)
    plates, kills = env.ns.Plates, env.ns.Kills
    assert not plates.RetryActive(plates) and not kills.PollActive(kills)
    assert g.stub.updaters() == 0
    g.plate(guid="G1", cx=300, cy=200)
    assert not plates.RetryActive(plates)  # the GUID was readable at once: nothing to retry
    g.stub.removePlate("nameplate1", True)
    g.chat()
    assert kills.PollActive(kills)
    g.tick(0.1)
    assert kills.PollActive(kills)  # chat paired; the delta is still owed for up to 1 s
    g.tick(0.5, 4)
    assert not kills.PollActive(kills)
    assert g.stub.updaters() == 0


def test_unreadable_guid_is_retried_until_readable_then_goes_idle(env):
    g = Game(env)
    plates = env.ns.Plates
    g.plate(name="Boar", cx=300, cy=200)  # no guid yet
    assert plates.RetryActive(plates)
    g.tick(0.1)
    assert plates.RetryActive(plates)
    g.stub.units["nameplate1"].guid = "G9"
    g.tick(0.3)
    assert plates.entries["nameplate1"]["guid"] == "G9"
    assert not plates.RetryActive(plates)


def test_late_plate_is_picked_up_by_the_retry(env):
    g = Game(env)
    plates = env.ns.Plates
    plate = g.plate(name="Boar")
    g.stub.plates["nameplate1"] = None
    plates.entries["nameplate1"]["plate"] = None
    g.tick(0.3)  # still no plate
    assert plates.entries["nameplate1"]["plate"] is None
    g.stub.plates["nameplate1"] = plate
    g.tick(0.3)
    assert g.env.lua.eval("rawequal")(plates.entries["nameplate1"]["plate"], plate)


def test_friendly_plate_does_not_start_retry(env):
    g = Game(env)
    g.plate(canAttack=False)
    assert not env.ns.Plates.RetryActive(env.ns.Plates)


def test_amountcheck_logged_equal_and_unequal(env):
    g = Game(env)
    g.chat()
    g.stub.setXP(50)
    assert g.has_log("AMOUNTCHECK chat=50 delta=50 equal=true")
    g.tick(1.0, 2)
    g.chat(
        CHAT_RESTED
    )  # chat says 50 but the bar moved by 75 (rested double-counted by the client)
    g.stub.setXP(125)
    assert g.has_log("AMOUNTCHECK chat=50 delta=75 equal=false")


def test_amountcheck_delta_before_chat(env):
    g = Game(env)
    g.stub.setXP(50)
    g.chat()
    assert g.has_log("AMOUNTCHECK chat=50 delta=50 equal=true")


def test_amountcheck_not_logged_outside_window(env):
    g = Game(env)
    g.chat()
    g.tick(1.5)
    g.stub.setXP(50)
    assert not g.has_log("AMOUNTCHECK")


def test_kill_calls_orbs_once_with_expected_n(env):
    g = Game(env, probe=False)
    g.fake_orbs_on()
    g.plate(guid="G1", cx=300, cy=200)
    g.tick(0.05)
    g.stub.removePlate("nameplate1", True)
    g.chat()
    g.stub.setXP(50)  # delta claims the kill: no extra "other" burst
    g.tick(0.5, 4)
    (b,) = g.bursts()
    assert b["n"] == 14  # 5% of a level -> (3 + 5 * sqrt(5)) at multiplier 100
    assert b["scale"] == 1 and b["nPurple"] == 0 and b["kind"] == "kill"
    assert (b["x"], b["y"]) == (960, 626.4)


def test_kill_rested_split(env):
    g = Game(env, probe=False)
    g.fake_orbs_on()
    g.plate(guid="G1", cx=300, cy=200)
    g.tick(0.05)
    g.stub.removePlate("nameplate1", True)
    g.chat(CHAT_RESTED)
    g.tick(0.1)
    (b,) = g.bursts()
    assert b["n"] == 14 and b["nPurple"] == 7  # floor(14 * 25 / 50 + 0.5)


def test_tier4_falls_back_to_target_then_screen_centre(env):
    g = Game(env, probe=False)
    g.fake_orbs_on()
    g.plate(guid="G1", cx=640, cy=360, isTarget=True)
    g.tick(0.05)
    g.chat()
    g.tick(0.6)
    (b,) = g.bursts()
    assert (b["x"], b["y"]) == (
        960,
        626.4,
    )  # plate positions are no longer used as the stream origin
    assert g.has_log(
        "tier=4 kind=kill amount=50 rested=nil origin=estimate plate=no"
    )


def test_tier4_screen_centre_when_no_target(env):
    g = Game(env, probe=False)
    g.fake_orbs_on()
    g.chat()
    g.tick(0.6)
    (b,) = g.bursts()
    assert (b["x"], b["y"]) == (960, 626.4)
    assert g.has_log("origin=estimate")


def test_grey_mob_death_is_dropped_and_quest_is_other(env):
    g = Game(env)
    g.plate(guid="G1", cx=300, cy=200)
    g.tick(0.05)
    g.stub.removePlate("nameplate1", True)  # dead, but no XP message follows
    g.tick(0.5, 4)
    assert g.stats()["dropped"] == 1
    g.stub.setXP(400)  # quest turn-in: delta without a chat kill
    g.tick(0.5)
    assert g.stats()["other"] == 1
    assert g.has_log("BURST tier=4 kind=other amount=400")


def test_level_up_delta_wraps(env):
    g = Game(env)
    g.stub.xp, g.stub.xpMax = 900, 1000
    env.ns.fire("PLAYER_ENTERING_WORLD")
    env.ns.fire("PLAYER_LEVEL_UP")
    g.stub.setXP(50, 1200)
    assert g.has_log("XPUPDATE delta=150 leveled=true")
    assert g.has_log("PLAYER_LEVEL_UP")


def test_unit_died_registered_and_combat_log_never(env):
    g = Game(env)
    assert env.ns.Kills.unitDiedRegistered is True
    for f in g.stub.frames.values():
        assert f.events["COMBAT_LOG_EVENT_UNFILTERED"] is None


def test_unit_died_registration_failure_is_survived(env):
    lua_stub_fail = env.load_chunk(TESTS / "stubs_m3.lua", "stubs_m3.lua")
    lua_stub_fail(env.ns)
    env.ns.stub.failEvents["UNIT_DIED"] = True
    env.load_addon()
    env.ns.fire("ADDON_LOADED", "XPOrbs")
    assert env.ns.Kills.unitDiedRegistered is False


def test_status_lines(env):
    g = Game(env)
    g.plate(guid="G1", cx=1, cy=1)
    env.G.SlashCmdList.XPORBS("status chat")
    chat = [str(g.stub.chat[i]) for i in range(1, len(g.stub.chat) + 1)]
    assert any("plates: tracked=1 held=0 retry=idle" in m for m in chat)
    assert any("kills: tier1=0" in m and "UNIT_DIED=yes" in m for m in chat)
    assert not any("geom:" in m or "probe" in m for m in chat)


def test_debug_off_logs_nothing(env):
    g = Game(env, debug=False)
    g.plate(guid="G1")
    g.chat()
    g.tick(1.0)
    assert not g.account.log


def test_a_zero_xp_max_does_not_prime_the_cache(env):
    """Before player data is in the client returns 0 / 0; priming that made the first real update look like a
    level-up and burst the whole current XP."""
    g = Game(
        env,
        pre=lambda stub: env.lua.execute(
            "UnitXP = function() return 0 end; UnitXPMax = function() return 0 end"
        ),
    )
    set_xp = env.lua.eval(
        "function(xp, max) UnitXP = function() return xp end; UnitXPMax = function() return max end end"
    )
    set_xp(300, 1000)  # the real values arrive
    env.ns.fire("PLAYER_XP_UPDATE", "player")
    g.tick(2.0)
    assert g.bursts() == [] and g.has_log("no cache yet; cache primed")
    g.chat()  # a real kill: 50 XP
    set_xp(350, 1000)
    env.ns.fire("PLAYER_XP_UPDATE", "player")
    g.tick(0.6)
    (b,) = g.bursts()
    assert b["kind"] == "kill" and b["n"] == 14
