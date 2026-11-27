"""The Arrival tab's pick button (the options step aside while picking, then come back on Arrival) and the Show Target
Anchor button (Anchor.lua)."""

import pytest
from test_m5 import armed, build, buttons, chain


@pytest.fixture
def m(env):
    m = build(env)
    m.sp = m.lua.eval(
        """function(G, ns)
            local sp = { shown = false, closes = 0, closeArg = nil }
            function sp:IsShown() return self.shown end
            function sp:Close(skip)
                self.closes = self.closes + 1
                self.closeArg = skip
                self.shown = false
                local panel = ns.Options.panel
                panel:Hide() -- the canvas panel hides with the window, and the client runs its OnHide
                panel.scripts.OnHide(panel)
            end
            G.SettingsPanel = sp
            -- opening the category shows the window and our panel
            local open = Settings.OpenToCategory
            Settings.OpenToCategory = function(id)
                open(id)
                sp.shown = true
                local panel = ns.Options.panel
                panel:Show()
                panel.scripts.OnShow(panel)
            end
            -- every SelectTab, in order
            local Options = ns.Options
            local select = Options.SelectTab
            Options.tabCalls = {}
            Options.SelectTab = function(self, which)
                Options.tabCalls[#Options.tabCalls + 1] = which
                return select(self, which)
            end
            return sp
        end"""
    )(m.G, m.ns)
    return m


def open_panel(m):
    """The Settings window open on our category."""
    m.sp.shown = True
    m.opt.panel.Show(m.opt.panel)
    m.opt.panel.scripts.OnShow(m.opt.panel)


def opened(m):
    return len(list(m.stub.settings.opened.values()))


def tab_calls(m):
    return list(m.opt.tabCalls.values())


def pick_button(m):
    return buttons(m)["Pick XP bar frame"]


def esc(m):
    """What Blizzard's CloseSpecialWindows does for the catcher: hide it, whereupon the client runs OnHide."""
    names = list(m.G.UISpecialFrames.values())
    assert "XPOrbsPickCatcher" in names
    catcher = m.ns.Target.pickCatcher
    assert catcher.shown
    catcher.Hide(catcher)
    catcher.scripts.OnHide(catcher)


def anchor_pos(m, tex):
    """A texture's CENTER offset from the anchor frame's bottom-left."""
    pt = tex.points[1]
    assert pt[1] == "CENTER" and pt[3] == "BOTTOMLEFT"
    return pt[4], pt[5]


def destination(m):
    target = m.ns.Target
    centre = m.db.glowShape == "round"
    x, y, _ = target.GetDestination(target, centre, False)
    return x, y


# ---------------------------------------------------------------- the pick button and the options window


def test_pick_button_closes_the_open_panel_and_arms(m):
    open_panel(m)
    m.stub.click(pick_button(m))
    assert m.sp.closes == 1 and m.sp.closeArg is True
    assert armed(m) and m.ns.Target.IsPicking(m.ns.Target)
    assert opened(m) == 0  # still out of the way
    assert m.opt.pickWatcher.scripts.OnUpdate is not None


def test_a_left_click_pick_reopens_the_panel_on_arrival(m):
    m.stub.focus = chain(m, ["Holder"])[-1]
    open_panel(m)
    m.stub.click(pick_button(m))
    m.stub.mouseDown("LeftButton")
    assert m.db.targetFrame == "Holder"
    m.stub.tick(0.05)
    assert opened(m) == 1 and tab_calls(m) == ["Arrival"]
    assert m.sp.shown
    assert m.opt.pickWatcher.scripts.OnUpdate is None
    m.stub.tick(0.05)
    assert opened(m) == 1  # once


@pytest.mark.parametrize("how", ["right", "unnamed", "esc"])
def test_every_other_end_reopens_the_panel_too(m, how):
    m.stub.focus = chain(m, [None, None])[-1]
    open_panel(m)
    m.stub.click(pick_button(m))
    if how == "right":
        m.stub.mouseDown("RightButton")
    elif how == "unnamed":
        m.stub.mouseDown("LeftButton")  # nothing named under the mouse: refused
        assert m.db.targetFrame is None
    else:
        esc(m)
        assert "pick cancelled" in m.say()[-1]
    assert not armed(m)
    m.stub.tick(0.05)
    assert opened(m) == 1 and tab_calls(m) == ["Arrival"]


def test_a_pick_that_cannot_arm_reopens_at_once(m):
    m.stub.failEvents["GLOBAL_MOUSE_DOWN"] = True
    open_panel(m)
    m.stub.click(pick_button(m))
    assert not armed(m)
    assert opened(m) == 1 and tab_calls(m) == ["Arrival"]  # no tick needed
    assert m.opt.pickWatcher is None


def test_slash_pick_with_the_panel_closed_reopens_nothing(m):
    m.slash("pick")
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert opened(m) == 0 and tab_calls(m) == [] and m.sp.closes == 0


def test_slash_pick_with_the_panel_open_leaves_it_alone(m):
    open_panel(m)
    m.slash("pick")
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert m.sp.closes == 0 and opened(m) == 0


def test_in_combat_the_panel_stays_and_the_picker_still_arms(m):
    m.stub.inCombat = True
    open_panel(m)
    m.stub.click(pick_button(m))
    assert m.sp.closes == 0 and m.sp.shown
    assert armed(m)
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert opened(m) == 0 and tab_calls(m) == []
    assert not any("can't close the options" in line for line in m.say())


def test_clicking_pick_twice_in_combat_keeps_waiting_once(m):
    m.stub.inCombat = True
    open_panel(m)
    m.ns.Anchor.Show(m.ns.Anchor)
    m.stub.click(pick_button(m))
    m.stub.click(pick_button(m))  # re-arms; the anchor must still come back
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert m.ns.Anchor.IsShown(m.ns.Anchor)


def test_the_picker_has_the_esc_catcher_only_while_armed(m):
    names = list(m.G.UISpecialFrames.values())
    assert "XPOrbsPickCatcher" not in names  # made on first use
    m.slash("pick")
    catcher = m.ns.Target.pickCatcher
    assert catcher.name == "XPOrbsPickCatcher" and catcher.shown
    m.stub.mouseDown("RightButton")
    assert not catcher.shown
    m.slash("pick")
    m.slash("pick")  # re-armed while armed
    assert catcher.shown
    assert list(m.G.UISpecialFrames.values()).count("XPOrbsPickCatcher") == 1


def test_a_finished_pick_does_not_cancel_again_when_the_catcher_hides(m):
    m.slash("pick")
    catcher = m.ns.Target.pickCatcher
    m.stub.mouseDown("RightButton")
    n = len(m.say())
    catcher.scripts.OnHide(catcher)  # disarm hid it; the client runs OnHide
    assert len(m.say()) == n


def test_the_catcher_never_takes_the_keyboard(m):
    m.slash("pick")
    catcher = m.ns.Target.pickCatcher
    assert catcher.calls is None or catcher.calls["EnableKeyboard"] is None
    assert catcher.scripts.OnKeyDown is None


# ---------------------------------------------------------------- the Setup window after Esc


def test_esc_during_the_setup_pick_shows_the_window_again(m):
    m.G.MainStatusTrackingBarContainer.shown = False
    m.ns.fire("PLAYER_ENTERING_WORLD")
    m.stub.runTimers()
    window = m.ns.Setup.window
    m.stub.click(m.ns.Setup.controls.pick)
    assert armed(m) and not window.shown
    esc(m)
    m.stub.tick(0.05)
    assert window.shown and not armed(m)
    assert m.ns.Setup.pickWatcher.scripts.OnUpdate is None


# ---------------------------------------------------------------- Show Target Anchor


def anchor_button(m):
    return m.opt.anchorButton


def test_the_button_toggles_the_anchor_and_its_label(m):
    open_panel(m)
    btn = anchor_button(m)
    assert btn.text == "Show Target Anchor" and not m.ns.Anchor.IsShown(m.ns.Anchor)
    m.stub.click(btn)
    assert m.ns.Anchor.IsShown(m.ns.Anchor) and m.ns.Anchor.frame.shown
    assert btn.text == "Hide Target Anchor"
    m.stub.click(btn)
    assert not m.ns.Anchor.IsShown(m.ns.Anchor) and not m.ns.Anchor.frame.shown
    assert btn.text == "Show Target Anchor"


def test_the_buttons_share_the_pick_row(m):
    pick, anchor = pick_button(m), anchor_button(m)
    assert pick.height == anchor.height == 22
    p, a = pick.points[1], anchor.points[1]
    assert p[2] is not None and m.lua.eval("rawequal")(p[2], a[2])  # the same row
    assert a[4] >= p[4] + pick.width + 8  # a gap, no overlap


def test_the_anchor_frame_sits_above_the_settings_window_and_ignores_the_mouse(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    frame = m.ns.Anchor.frame
    assert frame.calls["SetFrameStrata"][1] == "FULLSCREEN_DIALOG"
    assert frame.calls["EnableMouse"][1] is False
    assert m.lua.eval("rawequal")(frame.createdParent, m.G.UIParent)
    assert len(m.ns.Anchor.textures) == 3


def test_the_anchor_sits_where_orbs_would_land(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    under, body, spark = (m.ns.Anchor.textures[i] for i in (1, 2, 3))
    x, y = destination(m)
    for tex in (under, body, spark):
        assert anchor_pos(m, tex) == pytest.approx((x, y))
    k = m.ns.OrbShapes.k
    size = m.db.shapeLook.starlight.size
    assert body.width == pytest.approx(size * k.glow)
    assert under.width == pytest.approx(size * k.glow * k.underSize)
    assert spark.width == pytest.approx(size * k.sparkle)
    assert body.alpha == 1
    assert under.alpha == pytest.approx(k.underAlpha)
    assert spark.alpha == pytest.approx(k.sparkleAlpha)


def test_the_anchor_includes_the_landing_offsets(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = m.ns.Anchor.textures[2]
    bx, by = anchor_pos(m, body)
    m.db.glowOffsetX, m.db.glowOffsetY = 150, -200
    m.ns.Anchor.Hide(m.ns.Anchor)
    m.ns.Anchor.Show(m.ns.Anchor)
    x, y = destination(m)
    assert anchor_pos(m, body) == pytest.approx((x, y))
    assert (x - bx, y - by) == pytest.approx((150, -200))


def test_the_anchor_follows_a_changed_offset_after_a_tick(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = m.ns.Anchor.textures[2]
    bx, by = anchor_pos(m, body)
    m.db.glowOffsetX = 40
    m.stub.tick(0.05)
    assert anchor_pos(m, body) == (bx, by)  # under the 0.1 s read step
    m.stub.tick(0.06)
    assert anchor_pos(m, body) == pytest.approx((bx + 40, by))


def test_the_anchor_follows_the_size_and_the_colour(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = m.ns.Anchor.textures[2]
    m.db.shapeLook.starlight.size = 30
    m.db.color = m.lua.table_from([1, 0, 0])
    m.stub.tick(0.11)
    assert body.width == pytest.approx(30 * m.ns.OrbShapes.k.glow)
    assert list(body.calls["SetVertexColor"].values()) == [1, 0, 0]
    m.stub.setClass("MAGE", 0.25, 0.78, 0.92)
    m.db.classColor = True
    m.stub.tick(0.11)
    assert list(body.calls["SetVertexColor"].values()) == pytest.approx(
        [0.25, 0.78, 0.92]
    )


def test_the_sparkle_spins_every_frame(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    spark = m.ns.Anchor.textures[3]
    m.stub.tick(0.01)
    first = spark.calls["SetRotation"][1]
    m.stub.tick(0.01)
    assert spark.calls["SetRotation"][1] != first


def test_the_anchor_hides_when_the_panel_hides(m):
    open_panel(m)
    m.stub.click(anchor_button(m))
    assert m.ns.Anchor.IsShown(m.ns.Anchor)
    panel = m.opt.panel
    panel.Hide(panel)
    panel.scripts.OnHide(panel)
    assert not m.ns.Anchor.IsShown(m.ns.Anchor) and not m.ns.Anchor.frame.shown
    assert m.ns.Anchor.frame.scripts.OnUpdate is None
    assert (
        anchor_button(m).text == "Show Target Anchor"
    )  # without waiting for the next show


def test_a_destination_of_nothing_hides_the_orb_and_never_throws(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    m.lua.eval("function(ns) ns.Target.GetDestination = function() return nil end end")(
        m.ns
    )
    m.stub.tick(0.11)
    assert not any(tex.shown for tex in m.ns.Anchor.textures.values())
    assert m.ns.Anchor.IsShown(m.ns.Anchor)
    m.lua.eval(
        "function(ns) ns.Target.GetDestination = function() error('boom') end end"
    )(m.ns)
    m.stub.tick(0.11)
    m.stub.tick(0.11)
    assert m.ns.Anchor.IsShown(m.ns.Anchor)


def test_the_anchor_hides_during_a_pick_from_the_button_and_comes_back(m):
    open_panel(m)
    m.stub.click(anchor_button(m))
    m.stub.click(pick_button(m))
    assert armed(m) and not m.ns.Anchor.IsShown(m.ns.Anchor)
    assert not m.ns.Anchor.frame.shown
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert m.ns.Anchor.IsShown(m.ns.Anchor) and m.ns.Anchor.frame.shown
    assert opened(m) == 1
    assert anchor_button(m).text == "Hide Target Anchor"


def test_a_pick_ending_in_combat_leaves_the_anchor_off_until_the_panel_is_back(m):
    open_panel(m)
    m.stub.click(anchor_button(m))
    m.stub.click(pick_button(m))
    m.stub.inCombat = (
        True  # combat starts while picking: the reopen waits for combat to end
    )
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert opened(m) == 0
    assert not m.ns.Anchor.IsShown(m.ns.Anchor)  # never floating with the window closed


def test_a_hidden_anchor_stays_hidden_after_a_pick(m):
    open_panel(m)
    m.stub.click(pick_button(m))
    m.stub.mouseDown("RightButton")
    m.stub.tick(0.05)
    assert not m.ns.Anchor.IsShown(m.ns.Anchor)
    assert anchor_button(m).text == "Show Target Anchor"


def test_the_anchor_is_back_when_the_picker_fails_to_arm(m):
    m.stub.failEvents["GLOBAL_MOUSE_DOWN"] = True
    open_panel(m)
    m.stub.click(anchor_button(m))
    m.stub.click(pick_button(m))
    assert m.ns.Anchor.IsShown(m.ns.Anchor) and opened(m) == 1
