"""1.5.0: the horizontal arrival flash stays inside the XP bar and matches its height: OrbMath.CropSpan and
GlowBarHeight, the flash's size, anchor and texcoords on a bar, the glowHeight setting and its Arrival slider."""

import pytest
from test_m5 import build, ctl, panel_texts, show
from test_v013 import right_click, run_until_flash
from test_v102 import load_db

FULL = (0, 1, 0, 1)


@pytest.fixture
def m(env):
    return build(env)


def om(m):
    return m.ns.OrbMath


def bar(m, w=400, h=20, xp_frac=0.0):
    """A horizontal status bar at (100, 200), w x h, filled to xp_frac; the stock container is hidden."""
    m.G.MainStatusTrackingBarContainer.shown = False
    m.stub.xp, m.stub.xpMax = xp_frac * 1000, 1000
    return m.stub.makeStatusBar(
        "EQOL_XPBar", 100, 200, w, h, 0, 1000, xp_frac * 1000, "HORIZONTAL"
    )


def burst(m):
    m.slash("test 5")
    fl = run_until_flash(m)
    assert fl is not None
    return fl


def texcoord(fl):
    c = fl.calls["SetTexCoord"]
    return FULL if c is None else tuple(c[i] for i in range(1, 5))


def flash_w(m):
    return m.ns.OrbSize(m.db) * 12  # intensity 100: the size factor is 1


# ---------------------------------------------------------------- CropSpan


def test_cropspan_inside_the_window_is_untouched(m):
    assert om(m).CropSpan(300, 80, 100, 500) == pytest.approx((220, 380, 0, 1))


def test_cropspan_overhanging_the_left_end(m):
    assert om(m).CropSpan(100, 80, 100, 500) == pytest.approx((100, 180, 0.5, 1))


def test_cropspan_overhanging_the_right_end(m):
    assert om(m).CropSpan(500, 80, 100, 500) == pytest.approx((420, 500, 0, 0.5))


def test_cropspan_wider_than_the_window_shows_the_middle_slice(m):
    # span -100..300 against the window 0..200: texcoords 0.25..0.75
    assert om(m).CropSpan(100, 200, 0, 200) == pytest.approx((0, 200, 0.25, 0.75))


def test_cropspan_outside_the_window_is_nil(m):
    assert om(m).CropSpan(700, 80, 100, 500) is None
    assert om(m).CropSpan(-100, 80, 100, 500) is None
    assert (
        om(m).CropSpan(20, 80, 100, 500) is None
    )  # only touches the edge: nothing visible


@pytest.mark.parametrize(
    "args",
    [(300, 0, 100, 500), (300, -5, 100, 500), (300, 80, 500, 100), (300, 80, 100, 100)],
)
def test_cropspan_degenerate_inputs_are_nil(m, args):
    assert om(m).CropSpan(*args) is None


# ---------------------------------------------------------------- GlowBarHeight


@pytest.mark.parametrize(
    "bar_h,setting,expect",
    [
        (20, 0, 35),  # Auto: 1.75 x the bar
        (60, 0, 64),  # clamped to 64
        (2, 0, 8),  # clamped to 8
        (20, 30, 30),  # a manual height wins
        (60, 12, 12),
    ],
)
def test_glow_bar_height(m, bar_h, setting, expect):
    assert om(m).GlowBarHeight(bar_h, setting) == pytest.approx(expect)


# ---------------------------------------------------------------- the flash on a bar


@pytest.mark.parametrize("frac", [0.0, 0.5, 1.0])
@pytest.mark.parametrize("bar_h,expect_h", [(20, 35), (60, 64)])
def test_the_flash_is_cropped_to_the_bar_and_matches_its_height(
    m, frac, bar_h, expect_h
):
    bar(m, 400, bar_h, frac)
    fl = burst(m)
    w = flash_w(m)
    dx = 100 + 400 * frac
    left = max(dx - w / 2, 100)
    right = min(dx + w / 2, 500)
    pt = fl.points[1]
    assert (pt[1], pt[3]) == ("LEFT", "BOTTOMLEFT")
    assert (pt[4], pt[5]) == pytest.approx((left, 200 + bar_h * 0.5))
    assert (fl.width, fl.height) == pytest.approx((right - left, expect_h))
    assert texcoord(fl) == pytest.approx(
        ((left - (dx - w / 2)) / w, (right - (dx - w / 2)) / w, 0, 1)
    )


def test_the_ends_actually_crop(m):
    bar(m, 400, 20, 0.0)
    fl = burst(m)
    w = flash_w(m)
    assert fl.width == pytest.approx(w / 2) and texcoord(fl)[0] == pytest.approx(0.5)
    bar_end = bar(m, 400, 20, 1.0)
    assert bar_end is not None
    m.run(2)
    fl = burst(m)
    assert fl.width == pytest.approx(w / 2) and texcoord(fl)[1] == pytest.approx(0.5)


def test_a_manual_height_replaces_the_auto_one(m):
    bar(m, 400, 20, 0.5)
    m.db.glowHeight = 24
    fl = burst(m)
    assert fl.height == pytest.approx(24)


def test_intensity_scales_the_width_but_not_the_height(m):
    bar(m, 400, 20, 0.5)
    fl = burst(m)
    base_w, base_h = fl.width, fl.height
    m.db.glowIntensity = 200  # the size factor is 1.2
    m.stub.tick(0)
    assert fl.width == pytest.approx(base_w * 1.2) and fl.height == pytest.approx(
        base_h
    )


def test_the_x_offset_moves_the_crop_window_with_the_landing_point(m):
    bar(m, 400, 20, 0.0)
    m.db.glowOffsetX = -100  # lands at x = 0; the window is 0..400
    fl = burst(m)
    w = flash_w(m)
    assert fl.points[1][1] == "LEFT" and fl.points[1][4] == pytest.approx(0)
    assert fl.width == pytest.approx(w / 2)
    assert texcoord(fl) == pytest.approx((0.5, 1, 0, 1))


def test_a_landing_point_off_the_window_falls_back_to_centred_with_the_new_height(m):
    bar(m, 400, 20, 0.0)
    m.lua.execute(  # slide the measured rect 5000 px away, so the landing point is outside its window
        """
        local T = ...
        local base = T.GetDestination
        function T:GetDestination(...)
            local x, y, ok = base(self, ...)
            if self.lastRect then
                self.lastRect.left = self.lastRect.left + 5000
            end
            return x, y, ok
        end
        """,
        m.ns.Target,
    )
    fl = burst(m)
    w = flash_w(m)
    assert fl.points[1][1] == "CENTER"
    assert (fl.points[1][4], fl.points[1][5]) == pytest.approx((100, 210))
    assert (fl.width, fl.height) == pytest.approx((w, 35))
    assert texcoord(fl) == pytest.approx(FULL)


def test_round_after_a_cropped_flash_restores_texcoords_and_centre(m):
    bar(m, 400, 20, 0.0)
    fl = burst(m)
    assert texcoord(fl) != pytest.approx(FULL)
    m.run(2)
    m.db.glowShape = "round"
    fl = burst(m)
    assert texcoord(fl) == pytest.approx(FULL) and fl.points[1][1] == "CENTER"


def test_vertical_after_a_cropped_flash_restores_texcoords_and_centre(m):
    bar(m, 400, 20, 0.0)
    fl = burst(m)
    assert texcoord(fl) != pytest.approx(FULL)
    m.run(2)
    m.db.glowShape = "vertical"
    fl = burst(m)
    assert texcoord(fl) == pytest.approx(FULL) and fl.points[1][1] == "CENTER"


def test_an_uncropped_flash_after_a_cropped_one_restores_the_texcoords(m):
    bar(m, 400, 20, 0.5)  # inside the window: texcoords (0, 1, 0, 1) but anchored LEFT
    fl = burst(m)
    assert fl.points[1][1] == "LEFT"
    m.run(2)
    m.G.EQOL_XPBar.shown = False  # no bar anywhere: the fallback
    fl = burst(m)
    assert fl.points[1][1] == "CENTER" and texcoord(fl) == pytest.approx(FULL)


def test_no_bar_found_keeps_todays_flash(m):
    m.G.MainStatusTrackingBarContainer.shown = False
    fl = burst(m)
    w = flash_w(m)
    assert m.ns.Target.lastRect is None
    assert fl.points[1][1] == "CENTER"
    assert (fl.width, fl.height) == pytest.approx((w, w / 7))
    assert texcoord(fl) == pytest.approx(FULL)


def test_a_manual_height_does_not_touch_the_fallback_flash(m):
    m.G.MainStatusTrackingBarContainer.shown = False
    m.db.glowHeight = 40
    fl = burst(m)
    w = flash_w(m)
    assert fl.height == pytest.approx(w / 7)


def test_test_glow_crops_too(m):
    bar(m, 400, 20, 0.0)
    assert m.orbs.TestGlow(m.orbs) is True
    fl = run_until_flash(m)
    assert fl is not None
    assert fl.points[1][1] == "LEFT" and fl.points[1][4] == pytest.approx(100)
    assert fl.width == pytest.approx(flash_w(m) / 2) and fl.height == pytest.approx(35)
    assert texcoord(fl)[0] == pytest.approx(0.5)


# ---------------------------------------------------------------- the setting


def test_glow_height_default_and_range(m):
    assert m.db.glowHeight == 0
    assert tuple(m.ns.ranges.glowHeight.values()) == (0, 64, 2)
    assert m.ns.ACCOUNT_KEYS["glowHeight"] is None  # a per-profile key


def test_sanitize_clamps_and_rejects_junk(env):
    assert load_db(env, {"version": 7, "glowHeight": 500}).glowHeight == 64


def test_sanitize_junk_falls_back_to_auto(env):
    assert load_db(env, {"version": 7, "glowHeight": "tall"}).glowHeight == 0


def test_sanitize_keeps_a_stored_height_and_the_schema(env):
    d = load_db(env, {"version": 7, "glowHeight": 30})
    assert d.glowHeight == 30 and env.G.XPOrbsDB.version == 8


# ---------------------------------------------------------------- the slider


def test_the_slider_sits_under_glow_intensity(m):
    def y(k):
        return -m.opt.rows[k].points[1][5]

    assert y("glowHeight") == y("glowIntensity") + 32
    assert m.opt.rows["glowHeight"].height == 32


def test_the_slider_label_range_and_auto_text(m):
    show(m)
    s = ctl(m, "glowHeight")
    assert (s.minV, s.maxV, s.step) == (0, 64, 2)
    texts = panel_texts(m)
    assert "Glow height" in texts and "Auto" in texts


def test_the_slider_shows_pixels_off_auto(m):
    show(m)
    m.stub.slide(ctl(m, "glowHeight"), 30)
    assert m.db.glowHeight == 30 and "30 px" in panel_texts(m)
    m.stub.slide(ctl(m, "glowHeight"), 0)
    assert m.db.glowHeight == 0 and "Auto" in panel_texts(m)


@pytest.mark.parametrize(
    "typed,expect", [("auto", 0), ("Auto", 0), ("0", 0), ("25", 26), ("100", 64)]
)
def test_typing_a_height(m, typed, expect):
    m.db.glowHeight = 40
    show(m)
    right_click(m, "glowHeight")
    m.stub.enterText(m.opt.editBoxes["glowHeight"], typed)
    assert m.db.glowHeight == expect and ctl(m, "glowHeight").value == expect


def test_the_reset_button_says_auto(m):
    show(m)
    m.stub.slide(ctl(m, "glowHeight"), 20)
    m.stub.hover(m.opt.resets["glowHeight"])
    assert m.stub.tooltip.text == "Reset to default: Auto"
    m.stub.click(m.opt.resets["glowHeight"])
    assert m.db.glowHeight == 0


def test_the_tooltip(m):
    show(m)
    m.stub.hover(ctl(m, "glowHeight"))
    assert str(m.stub.tooltip.text) == (
        "Height of the glow on your XP bar. Auto follows the bar's height. "
        "Only used when Target frame shape is Horizontal."
    )


def test_dimmed_with_show_glow_off(m):
    show(m)
    row, s = m.opt.rows["glowHeight"], ctl(m, "glowHeight")
    assert row.alpha in (None, 1) and s.IsEnabled(s)
    m.stub.click(ctl(m, "glow"))
    assert row.alpha == pytest.approx(0.4) and not s.IsEnabled(s)
    m.stub.click(ctl(m, "glow"))
    assert row.alpha == 1 and s.IsEnabled(s)


@pytest.mark.parametrize("shape", ["vertical", "round"])
def test_dimmed_unless_the_shape_is_horizontal(m, shape):
    show(m)
    row, s = m.opt.rows["glowHeight"], ctl(m, "glowHeight")
    m.stub.click(ctl(m, "glowShape_" + shape))
    assert row.alpha == pytest.approx(0.4) and not s.IsEnabled(s)
    m.stub.click(ctl(m, "glowShape_bar"))
    assert row.alpha == 1 and s.IsEnabled(s)
