"""The Arrival tab's pick button (the options step aside while picking, then come back on Arrival), the picking banner
(Picker.lua), and the Set Landing Point and Test Glow buttons (Anchor.lua, Orbs:TestGlow)."""

import pytest
from test_m5 import armed, build, buttons, chain
from test_v013 import flash_tex, tex_frames

# Anchor.lua's look constants
SIZE_SCALE, ALPHA_SCALE = 1.4, 0.85
POP_FROM, POP_PEAK = 0.2, 1.6
FLASH = "Interface\\AddOns\\XPOrbs\\media\\flash"
ORB = "Interface\\AddOns\\XPOrbs\\media\\orb"
BANNER_TEXT = "Picking XP bar frame. Right-click to cancel."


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


# ---------------------------------------------------------------- Set Landing Point


def anchor_button(m):
    return m.opt.anchorButton


def glow_button(m):
    return m.opt.testGlowButton


def same(m, a, b):
    return m.lua.eval("rawequal")(a, b)


def layers(m):
    """The anchor's textures in draw order: underlay, body, second body pass, sparkle."""
    t = m.ns.Anchor.textures
    return t[1], t[2], t[3], t[4]


def base_body(m):
    """The body diameter once the pop is over."""
    return m.db.shapeLook.starlight.size * m.ns.OrbShapes.k.glow * SIZE_SCALE


def pop_scale(age):
    if age < 0.18:
        u = age / 0.18
        return POP_FROM + (POP_PEAK - POP_FROM) * (1 - (1 - u) ** 2)
    age -= 0.18
    if age < 0.22:
        u = age / 0.22
        return POP_PEAK + (1 - POP_PEAK) * (u * u * (3 - 2 * u))
    return 1.0


def settled(m):
    """Show the anchor and let the pop finish."""
    m.ns.Anchor.Show(m.ns.Anchor)
    m.stub.tick(0.45)
    return layers(m)


def test_the_button_toggles_the_anchor_and_its_label(m):
    open_panel(m)
    btn = anchor_button(m)
    assert btn.text == "Set Landing Point" and not m.ns.Anchor.IsShown(m.ns.Anchor)
    m.stub.click(btn)
    assert m.ns.Anchor.IsShown(m.ns.Anchor) and m.ns.Anchor.frame.shown
    assert btn.text == "Hide Landing Point"
    m.stub.click(btn)
    assert not m.ns.Anchor.IsShown(m.ns.Anchor) and not m.ns.Anchor.frame.shown
    assert btn.text == "Set Landing Point"


def row_y(m, key):
    return -m.opt.rows[key].points[1][5]


def test_the_buttons_have_a_row_between_landing_point_and_offset_x(m):
    anchor, test, pick = anchor_button(m), glow_button(m), pick_button(m)
    assert not same(m, pick.points[1][2], anchor.points[1][2])  # not on the pick row any more
    assert same(m, anchor.points[1][2], test.points[1][2])  # the two share one row
    assert same(m, anchor.points[1][2], m.opt.rows.landingButtons)
    assert row_y(m, "targetAnchor") < row_y(m, "landingButtons") < row_y(m, "glowOffsetX")
    assert row_y(m, "landingButtons") == row_y(m, "targetAnchor") + 68  # the 62 px grid row and 6 px of air
    assert row_y(m, "glowOffsetX") == row_y(m, "landingButtons") + 32


def test_the_buttons_sit_at_the_control_column_with_a_gap(m):
    anchor, test = anchor_button(m), glow_button(m)
    assert anchor.points[1][4] == pick_button(m).points[1][4]  # the same control column as the pick button
    assert anchor.width == 140 and test.width == 110
    assert anchor.height == test.height == 22
    assert test.points[1][4] == anchor.points[1][4] + anchor.width + 10


def test_the_anchor_frame_sits_above_the_settings_window_and_ignores_the_mouse(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    frame = m.ns.Anchor.frame
    assert frame.calls["SetFrameStrata"][1] == "FULLSCREEN_DIALOG"
    assert frame.calls["EnableMouse"][1] is False
    assert same(m, frame.createdParent, m.G.UIParent)
    assert len(m.ns.Anchor.textures) == 4


def test_the_anchor_sits_where_orbs_would_land(m):
    under, body, body2, spark = settled(m)
    x, y = destination(m)
    for tex in (under, body, body2, spark):
        assert anchor_pos(m, tex) == pytest.approx((x, y))
    k = m.ns.OrbShapes.k
    size = m.db.shapeLook.starlight.size * SIZE_SCALE
    assert body.width == pytest.approx(size * k.glow)
    assert body2.width == pytest.approx(body.width)
    assert under.width == pytest.approx(size * k.glow * k.underSize)
    assert spark.width == pytest.approx(size * k.sparkle)


def test_every_layer_is_a_little_see_through(m):
    under, body, body2, spark = settled(m)
    k = m.ns.OrbShapes.k
    assert body.alpha == pytest.approx(ALPHA_SCALE)
    assert body2.alpha == pytest.approx(ALPHA_SCALE)
    assert under.alpha == pytest.approx(k.underAlpha * ALPHA_SCALE)
    assert spark.alpha == pytest.approx(k.sparkleAlpha * ALPHA_SCALE)


def test_the_second_body_pass_is_set_up_like_the_first_and_sits_above_it(m):
    under, body, body2, spark = settled(m)
    for call in ("SetTexture", "SetBlendMode", "SetVertexColor"):
        assert list(body2.calls[call].values()) == list(body.calls[call].values()), call
    assert body2.calls["SetBlendMode"][1] == "ADD" and body2.shown
    # the same sublevel as the body (the later-created texture draws on top), and the sparkle's is higher
    assert body2.calls["SetDrawLayer"][2] == body.calls["SetDrawLayer"][2] == 0
    assert spark.calls["SetDrawLayer"][2] > 0
    frames = list(m.stub.frames.values())

    def created(tex):
        return next(i for i, f in enumerate(frames) if same(m, f, tex))

    assert created(body) < created(body2) < created(spark)


def test_the_anchor_includes_the_landing_offsets(m):
    body = settled(m)[1]
    bx, by = anchor_pos(m, body)
    m.db.glowOffsetX, m.db.glowOffsetY = 150, -200
    m.ns.Anchor.Hide(m.ns.Anchor)
    m.ns.Anchor.Show(m.ns.Anchor)
    x, y = destination(m)
    assert anchor_pos(m, body) == pytest.approx((x, y))
    assert (x - bx, y - by) == pytest.approx((150, -200))


def test_the_anchor_follows_a_changed_offset_after_a_tick(m):
    body = settled(m)[1]
    bx, by = anchor_pos(m, body)
    m.db.glowOffsetX = 40
    m.stub.tick(0.05)
    assert anchor_pos(m, body) == (bx, by)  # under the 0.1 s read step
    m.stub.tick(0.06)
    assert anchor_pos(m, body) == pytest.approx((bx + 40, by))


def test_the_anchor_follows_the_size_and_the_colour(m):
    under, body, body2, spark = settled(m)
    m.db.shapeLook.starlight.size = 30
    m.db.color = m.lua.table_from([1, 0, 0])
    m.stub.tick(0.11)
    assert body.width == pytest.approx(30 * SIZE_SCALE * m.ns.OrbShapes.k.glow)
    assert list(body.calls["SetVertexColor"].values()) == [1, 0, 0]
    assert list(body2.calls["SetVertexColor"].values()) == [1, 0, 0]
    m.stub.setClass("MAGE", 0.25, 0.78, 0.92)
    m.db.classColor = True
    m.stub.tick(0.11)
    assert list(body.calls["SetVertexColor"].values()) == pytest.approx([0.25, 0.78, 0.92])
    assert list(body2.calls["SetVertexColor"].values()) == pytest.approx([0.25, 0.78, 0.92])


def test_the_sparkle_spins_every_frame(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    spark = layers(m)[3]
    m.stub.tick(0.01)
    first = spark.calls["SetRotation"][1]
    m.stub.tick(0.01)
    assert spark.calls["SetRotation"][1] != first


# ---- the pop on appearing


def test_the_first_frame_is_already_small(m):
    m.ns.Anchor.Show(m.ns.Anchor)  # no tick yet: nothing may flash at full size
    assert all(t.shown for t in layers(m))
    assert layers(m)[1].width == pytest.approx(base_body(m) * POP_FROM)
    assert layers(m)[2].width == pytest.approx(base_body(m) * POP_FROM)


def test_the_pop_overshoots_then_settles_to_normal(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = layers(m)[1]
    m.stub.tick(0.09)
    assert body.width == pytest.approx(base_body(m) * pop_scale(0.09))
    assert base_body(m) < body.width < base_body(m) * POP_PEAK
    m.stub.tick(0.09)  # 0.18 s: the peak
    assert body.width == pytest.approx(base_body(m) * POP_PEAK)
    m.stub.tick(0.11)  # 0.29 s: coming back down
    assert body.width == pytest.approx(base_body(m) * pop_scale(0.29))
    assert base_body(m) < body.width < base_body(m) * POP_PEAK
    m.stub.tick(0.12)  # 0.41 s
    assert body.width == pytest.approx(base_body(m))


def test_the_pop_scales_every_layer_about_the_landing_point(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    m.stub.tick(0.09)
    x, y = destination(m)
    k = m.ns.OrbShapes.k
    under, body, body2, spark = layers(m)
    size = m.db.shapeLook.starlight.size * SIZE_SCALE * pop_scale(0.09)
    assert spark.width == pytest.approx(size * k.sparkle)
    assert under.width == pytest.approx(size * k.glow * k.underSize)
    for tex in (under, body, body2, spark):
        assert anchor_pos(m, tex) == pytest.approx((x, y))


def test_a_reread_mid_pop_does_not_snap_the_size_back(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = layers(m)[1]
    m.stub.tick(0.05)
    m.stub.tick(0.05)
    m.stub.tick(0.01)  # the 0.1 s re-read has run
    assert body.width == pytest.approx(base_body(m) * pop_scale(0.11))
    assert base_body(m) < body.width < base_body(m) * POP_PEAK


def test_a_size_change_mid_pop_keeps_the_pop_scale(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    body = layers(m)[1]
    m.stub.tick(0.05)
    m.db.shapeLook.starlight.size = 30
    m.stub.tick(0.06)  # 0.11 s: the re-read picks the new size up
    assert body.width == pytest.approx(base_body(m) * pop_scale(0.11))


def test_the_pop_replays_on_a_new_show_only(m):
    body = settled(m)[1]
    assert body.width == pytest.approx(base_body(m))
    m.db.glowOffsetX = 60  # moving the landing point does not replay it
    m.stub.tick(0.11)
    assert body.width == pytest.approx(base_body(m))
    m.ns.Anchor.Hide(m.ns.Anchor)
    m.ns.Anchor.Show(m.ns.Anchor)  # hidden -> shown: again from small
    assert body.width == pytest.approx(base_body(m) * POP_FROM)
    m.stub.tick(0.18)
    assert body.width == pytest.approx(base_body(m) * POP_PEAK)
    m.stub.tick(0.3)
    assert body.width == pytest.approx(base_body(m))
    m.ns.Anchor.Show(m.ns.Anchor)  # already shown: nothing
    assert body.width == pytest.approx(base_body(m))


def test_the_anchor_hides_when_the_panel_hides(m):
    open_panel(m)
    m.stub.click(anchor_button(m))
    assert m.ns.Anchor.IsShown(m.ns.Anchor)
    panel = m.opt.panel
    panel.Hide(panel)
    panel.scripts.OnHide(panel)
    assert not m.ns.Anchor.IsShown(m.ns.Anchor) and not m.ns.Anchor.frame.shown
    assert m.ns.Anchor.frame.scripts.OnUpdate is None
    assert anchor_button(m).text == "Set Landing Point"  # without waiting for the next show


def test_a_destination_of_nothing_hides_the_orb_and_never_throws(m):
    m.ns.Anchor.Show(m.ns.Anchor)
    m.lua.eval("function(ns) ns.Target.GetDestination = function() return nil end end")(m.ns)
    m.stub.tick(0.11)
    assert not any(tex.shown for tex in m.ns.Anchor.textures.values())
    assert m.ns.Anchor.IsShown(m.ns.Anchor)
    m.lua.eval("function(ns) ns.Target.GetDestination = function() error('boom') end end")(m.ns)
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
    assert anchor_button(m).text == "Hide Landing Point"


def test_a_pick_ending_in_combat_leaves_the_anchor_off_until_the_panel_is_back(m):
    open_panel(m)
    m.stub.click(anchor_button(m))
    m.stub.click(pick_button(m))
    m.stub.inCombat = True  # combat starts while picking: the reopen waits for combat to end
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
    assert anchor_button(m).text == "Set Landing Point"


def test_the_anchor_is_back_when_the_picker_fails_to_arm(m):
    m.stub.failEvents["GLOBAL_MOUSE_DOWN"] = True
    open_panel(m)
    m.stub.click(anchor_button(m))
    m.stub.click(pick_button(m))
    assert m.ns.Anchor.IsShown(m.ns.Anchor) and opened(m) == 1


# ---------------------------------------------------------------- Test Glow


def flash_position(fl):
    pt = fl.points[1]
    assert pt[1] == "CENTER" and pt[3] == "BOTTOMLEFT"
    return pt[4], pt[5]


def shown_overlay_textures(m):
    ov = m.orbs.overlay
    return [t for t in tex_frames(m) if t.shown and t.parentFrame is not None and same(m, t.parentFrame, ov)]


def test_test_glow_works_before_any_burst_and_draws_at_the_landing_point(m):
    assert m.orbs.overlay is None
    open_panel(m)
    m.db.glowOffsetX, m.db.glowOffsetY = 30, -20
    m.stub.click(glow_button(m))
    assert m.orbs.driver.scripts.OnUpdate is not None
    m.stub.tick(0.05)  # the driver draws it on its first frame
    fl = flash_tex(m)
    assert fl.shown and fl.calls["SetTexture"][1] == FLASH
    assert flash_position(fl) == pytest.approx(destination(m))
    assert len(shown_overlay_textures(m)) == 1  # only the flash: no orbs
    assert flash_position(fl) == pytest.approx(destination(m))


def test_test_glow_draws_with_the_normal_colour_and_a_typical_kills_brightness(m):
    m.db.color = m.lua.table_from([1, 0, 0])
    m.db.classColor = False
    assert m.orbs.TestGlow(m.orbs) is True
    m.stub.tick(0.05)
    fl = flash_tex(m)
    red, green, blue = (fl.calls["SetVertexColor"][i] for i in (1, 2, 3))
    assert (red, green, blue) == pytest.approx((1, 0.45, 0.45))  # red lifted towards white
    # alpha = (0.6 + 0.08 * 3 arrivals) * (1 - age / 0.4) at full intensity
    assert fl.alpha == pytest.approx((0.6 + 0.08 * 3) * (1 - 0.05 / 0.4))


@pytest.mark.parametrize("shape,art", [("bar", FLASH), ("vertical", FLASH + "_v"), ("round", ORB)])
def test_test_glow_uses_the_art_of_the_target_shape(m, shape, art):
    m.db.glowShape = shape
    m.orbs.TestGlow(m.orbs)
    m.stub.tick(0.05)
    fl = flash_tex(m)
    assert fl.calls["SetTexture"][1] == art and fl.shown
    x, y, _ = m.ns.Target.GetDestination(m.ns.Target, shape == "round", False)
    assert flash_position(fl) == pytest.approx((x, y))


def test_test_glow_follows_the_glow_intensity(m):
    m.db.glowIntensity = 100
    m.orbs.TestGlow(m.orbs)
    m.stub.tick(0.05)
    wide = flash_tex(m).width
    m.db.glowIntensity = 50
    m.stub.tick(0.05)
    assert flash_tex(m).width < wide


def test_the_driver_goes_idle_after_the_flash(m):
    m.orbs.TestGlow(m.orbs)
    m.stub.tick(0.1)
    assert m.orbs.driver.scripts.OnUpdate is not None
    for _ in range(12):
        m.stub.tick(0.05)
    assert not flash_tex(m).shown
    assert m.orbs.driver.scripts.OnUpdate is None
    assert m.orbs.TestGlow(m.orbs) is True  # and it can start again
    assert m.orbs.driver.scripts.OnUpdate is not None


def test_test_glow_does_nothing_with_glow_off(m):
    m.db.glow = False
    assert m.orbs.TestGlow(m.orbs) is False
    assert m.orbs.overlay is None  # not even built
    assert m.orbs.driver is None


def test_the_test_glow_button_is_disabled_and_dimmed_with_glow_off(m):
    open_panel(m)
    btn = glow_button(m)
    assert btn.disabled is not True and btn.alpha in (None, 1)
    m.db.glow = False
    m.opt.Refresh(m.opt)
    assert btn.disabled is True and btn.alpha < 1
    m.stub.click(btn)  # a disabled button does nothing even if the stub clicks it
    assert m.orbs.overlay is None
    assert anchor_button(m).disabled is not True  # only Test Glow depends on Show glow
    m.db.glow = True
    m.opt.Refresh(m.opt)
    assert btn.disabled is False and btn.alpha == 1


def test_the_test_glow_button_has_a_tooltip(m):
    btn = glow_button(m)
    btn.scripts.OnEnter(btn)
    assert m.stub.tooltip.text == "Flash the arrival glow where orbs land."
    assert btn.scripts.OnLeave is not None


def test_test_glow_leaves_orbs_in_flight_alone(m):
    m.slash("test 5")
    m.stub.tick(0.05)
    before = len(shown_overlay_textures(m))
    assert before > 0
    m.orbs.TestGlow(m.orbs)
    assert len(shown_overlay_textures(m)) >= before
    for _ in range(80):
        m.stub.tick(0.05)
    assert m.orbs.driver.scripts.OnUpdate is None  # everything finished cleanly


def test_test_glow_never_throws(m):
    m.lua.eval("function(ns) ns.Target.PortraitMode = function() error('boom') end end")(m.ns)
    assert m.orbs.TestGlow(m.orbs) is False


# ---------------------------------------------------------------- the picking banner


def banner(m):
    return m.ns.Target.banner


def banner_text(m):
    f = banner(m)
    return next(
        t.text
        for t in m.stub.frames.values()
        if t.kind == "FontString" and t.parentFrame is not None and same(m, t.parentFrame, f)
    )


def test_no_banner_until_picking_starts(m):
    assert banner(m) is None


def test_the_banner_shows_while_armed_with_the_exact_text(m):
    m.slash("pick")
    assert armed(m) and banner(m).shown
    assert banner_text(m) == "Picking XP bar frame. Right-click to cancel."


def test_the_banner_is_near_the_top_above_the_dialogs_and_ignores_the_mouse(m):
    m.slash("pick")
    f = banner(m)
    assert f.calls["SetFrameStrata"][1] == "FULLSCREEN_DIALOG"
    assert f.calls["EnableMouse"][1] is False
    assert same(m, f.createdParent, m.G.UIParent)
    pt = f.points[1]
    assert pt[1] == "TOP" and same(m, pt[2], m.G.UIParent) and pt[3] == "TOP"
    assert pt[4] == 0 and pt[5] == -120
    assert f.width > len(BANNER_TEXT) * 7 and f.height > 0  # sized to the text, plus padding


@pytest.mark.parametrize("how", ["left", "right", "esc", "unnamed", "clear"])
def test_the_banner_hides_when_picking_ends(m, how):
    m.stub.focus = chain(m, ["Holder"])[-1] if how == "left" else chain(m, [None])[-1]
    m.slash("pick")
    assert banner(m).shown
    if how == "left":
        m.stub.mouseDown("LeftButton")
        assert m.db.targetFrame == "Holder"
    elif how == "right":
        m.stub.mouseDown("RightButton")
    elif how == "esc":
        esc(m)
    elif how == "unnamed":
        m.stub.mouseDown("LeftButton")
    else:
        m.slash("pick clear")
    assert not armed(m) and not banner(m).shown


def test_the_banner_shows_for_the_options_and_setup_entry_points(m):
    open_panel(m)
    m.stub.click(pick_button(m))
    assert banner(m).shown
    m.stub.mouseDown("RightButton")
    assert not banner(m).shown
    m.G.MainStatusTrackingBarContainer.shown = False
    m.ns.fire("PLAYER_ENTERING_WORLD")
    m.stub.runTimers()
    m.stub.click(m.ns.Setup.controls.pick)
    assert banner(m).shown
    esc(m)
    assert not banner(m).shown


def test_a_failed_arm_shows_no_banner(m):
    m.stub.failEvents["GLOBAL_MOUSE_DOWN"] = True
    m.slash("pick")
    assert not armed(m) and banner(m) is None


def test_a_banner_that_cannot_be_built_does_not_stop_the_picker(m):
    m.lua.eval(
        """function(ns)
            ns.Preview.NewWindow = function() error('boom') end
            ns.Preview.AddBackground = function() error('boom') end
            local create = CreateFrame
            CreateFrame = function(kind, name, parent, ...)
                if kind == 'Frame' and name == nil and parent == UIParent and select('#', ...) == 0 then
                    error('boom')
                end
                return create(kind, name, parent, ...)
            end
        end"""
    )(m.ns)
    m.slash("pick")
    assert armed(m)
    m.stub.mouseDown("RightButton")
    assert not armed(m)


def test_the_banner_and_its_children_are_ours_and_never_pickable(m):
    m.slash("pick")
    f = banner(m)
    assert m.ns.Target.PickName(f) is None
    assert m.ns.Target.PickName(m.G.CreateFrame("Frame", None, f)) is None  # an unnamed child climbs to the banner
    child = m.G.CreateFrame("Frame", "XPOrbsBannerChild", f)  # a named one as the mouse focus: skipped as ours
    m.stub.focus = child
    m.stub.tick(0.1)
    assert m.ns.Target.highlight is None or not m.ns.Target.highlight.shown
    m.stub.mouseDown("LeftButton")
    assert m.db.targetFrame is None


def test_pick_by_name_refuses_the_banner(m):
    m.slash("pick")
    m.G.XPOrbsBannerTest = banner(m)
    m.slash("pick XPOrbsBannerTest")
    assert m.db.targetFrame is None
