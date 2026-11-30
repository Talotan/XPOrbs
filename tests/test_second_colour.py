"""1.5.0: the optional second orb colour (db.color2, color2On, colorBalance): OrbMath.ColourSplit / IsSecondary, the
saved settings, which orbs of a burst, a nameplate pop and the options preview take it, the arrival flash staying
primary, and the Look tab's tickbox, swatch and share slider."""

import math

import pytest
from conftest import lua_list
from test_m5 import build, ctl, panel_texts, show
from test_p2_unknown import fire, live_recs
from test_shape_look import up
from test_shapes import PRE, flying, go, tint_of
from test_v013 import flash_tex, right_click, run_until_flash
from test_v09 import make, pop_textures
from test_v102 import load_db

PRIMARY = [0.72, 0.28, 1.0]
SECOND = [1.0, 80 / 255, 80 / 255]  # #FF5050
GREEN = [0.1, 0.9, 0.3]
RESTED = [0.15, 0.38, 1.0]


@pytest.fixture
def m(env):
    return build(env)


def om(m):
    return m.ns.OrbMath


def table(m, colour):
    return (getattr(m, "lua", None) or m.env.lua).table_from(colour)


def mix(g, primary=PRIMARY, second=GREEN, balance=50, on=True, rested=RESTED):
    g.db.color, g.db.color2 = table(g, primary), table(g, second)
    g.db.restedColor = table(g, rested)
    g.db.color2On, g.db.colorBalance = on, balance
    g.db.classColor = False
    g.db.restedTint = True


def split(n, balance):
    """The spec of OrbMath.ColourSplit for a sane balance."""
    secondary = math.ceil(n * balance / 100 - 0.5) if n > 0 else 0
    return n - secondary, secondary


def is_secondary(j, n, s):
    return math.floor(j * s / n) > math.floor((j - 1) * s / n)


# ---------------------------------------------------------------- ColourSplit / IsSecondary


@pytest.mark.parametrize(
    "n,balance,want",
    [
        (10, 0, (10, 0)),
        (10, 100, (0, 10)),
        (10, 50, (5, 5)),
        (7, 50, (4, 3)),  # 3.5: the tie goes to the primary
        (5, 50, (3, 2)),
        (1, 50, (1, 0)),
        (1, 51, (0, 1)),
        (3, 50, (2, 1)),
        (6, 25, (5, 1)),  # 6 * 25 / 100 - 0.5 = 1.0
        (10, 35, (7, 3)),
        (8, 5, (8, 0)),
        (0, 50, (0, 0)),
        (-4, 50, (0, 0)),
    ],
)
def test_colour_split(m, n, balance, want):
    got = tuple(om(m).ColourSplit(n, balance))
    assert got == want


def test_colour_split_clamps_and_survives_junk(m):
    cs = om(m).ColourSplit
    assert tuple(cs(10, 150)) == (0, 10) and tuple(cs(10, -20)) == (10, 0)
    for junk in (None, "x", True, float("nan"), {}):
        assert tuple(cs(10, junk)) == (5, 5)  # a non-number counts as 50


def test_colour_split_matches_the_spec_everywhere(m):
    for n in range(1, 41):
        for balance in range(0, 101, 5):
            assert tuple(om(m).ColourSplit(n, balance)) == split(n, balance), (
                n,
                balance,
            )


def test_is_secondary_has_exactly_s_trues_and_spreads_them(m):
    f = om(m).IsSecondary
    for n in range(1, 31):
        for s in range(0, n + 1):
            flags = [bool(f(j, n, s)) for j in range(1, n + 1)]
            assert sum(flags) == s, (n, s)
            assert flags == [is_secondary(j, n, s) for j in range(1, n + 1)]
    # evenly interleaved, not grouped: 3 of 10 never sit next to each other, 5 of 10 alternate
    flags = [bool(f(j, 10, 3)) for j in range(1, 11)]
    assert not any(a and b for a, b in zip(flags, flags[1:]))
    assert [bool(f(j, 10, 5)) for j in range(1, 11)] == [False, True] * 5


PHI = (math.sqrt(5) - 1) / 2


def secondary_order(n):
    """The preview's pick order: normal slot j ranked by frac(j * golden ratio)."""
    return sorted(range(1, n + 1), key=lambda j: (j * PHI) % 1)


def test_secondary_order_is_a_spread_permutation(m):
    f = om(m).SecondaryOrder
    for n in range(31):
        order = [int(x) for x in lua_list(f(n))] if n else []
        assert sorted(order) == list(range(1, n + 1)), n
        assert order == secondary_order(n), n
        # every prefix is spread out: no gap between picks (or to the ends) much wider than an even share
        for k in range(1, n + 1):
            picks = sorted(order[:k])
            gaps = [b - a for a, b in zip([0] + picks, picks + [n + 1])]
            assert max(gaps) <= 3 * (n + 1) / k + 1, (n, k, picks)


def test_secondary_order_degenerate_inputs_are_empty(m):
    f = om(m).SecondaryOrder
    for bad in (None, "a", -2, 0, float("nan")):
        assert len(lua_list(f(bad))) == 0


def test_is_secondary_degenerate_inputs_are_false(m):
    f = om(m).IsSecondary
    assert not f(1, 0, 0) and not f(1, 5, 0) and not f(1, -3, 2)
    assert not f(None, 5, 2) and not f("a", 5, 2)


# ---------------------------------------------------------------- settings


def test_defaults(m):
    assert [float(m.db.color2[i]) for i in (1, 2, 3)] == SECOND
    assert m.db.color2On is False and m.db.colorBalance == 50
    assert tuple(m.ns.ranges.colorBalance.values()) == (0, 100, 5)
    for key in ("color2", "color2On", "colorBalance"):
        assert m.ns.ACCOUNT_KEYS[key] is None  # per profile
    assert m.account.version == 8


def test_sanitize_fixes_junk(env):
    db = load_db(
        env,
        {
            "version": 7,
            "color2": [2, -1, "x"],
            "color2On": "yes",
            "colorBalance": "lots",
        },
    )
    assert [float(db.color2[i]) for i in (1, 2, 3)] == SECOND
    assert db.color2On is False and db.colorBalance == 50


def test_sanitize_clamps_and_snaps(env):
    db = load_db(env, {"version": 7, "color2": [1.5, -0.5, 0.5], "colorBalance": 62})
    assert [float(db.color2[i]) for i in (1, 2, 3)] == [1, 0, 0.5]
    assert db.colorBalance == 60
    assert load_db(env, {"version": 7, "colorBalance": 500}).colorBalance == 100
    assert load_db(env, {"version": 7, "colorBalance": -9}).colorBalance == 0


def test_a_saved_second_colour_and_its_picker_hue_survive(env):
    db = load_db(
        env,
        {
            "version": 7,
            "color2": [0.1, 0.2, 0.3],
            "color2On": True,
            "colorBalance": 25,
            "colorHS": {"color2": [0.25, 0.5], "other": [0.1, 0.1]},
        },
    )
    assert [round(float(db.color2[i]), 2) for i in (1, 2, 3)] == [0.1, 0.2, 0.3]
    assert db.color2On is True and db.colorBalance == 25
    assert [float(db.colorHS.color2[i]) for i in (1, 2)] == [0.25, 0.5]
    assert db.colorHS.other is None


def test_the_bench_presets_overwrite_the_new_keys():
    from conftest import ROOT

    bench = (ROOT / "dev" / "Bench.lua").read_text(encoding="utf-8")
    block = bench[bench.index("local PRESET_KEYS") : bench.index("local PRESETS")]
    for key in ("color2", "color2On", "colorBalance"):
        assert f'"{key}"' in block


# ---------------------------------------------------------------- a burst's orbs


def burst_tints(g, **kw):
    go(g, "starlight", style="stream", trail=False, advance=0.1, **kw)
    return [(bool(o.rested), tuple(tint_of(o.body))) for o in flying(g)]


def near(tint, colour):
    return tint == pytest.approx(colour)


def test_off_is_today(env):
    g = make(env)
    mix(g, on=False)
    for rested, tint in burst_tints(g, n=10, nPurple=3):
        assert near(tint, RESTED if rested else PRIMARY)


def test_the_second_colour_does_not_change_the_random_draws(env):
    """On or off, a burst makes exactly the same number of random() calls (the colours cost none)."""
    env.lua.execute(
        "XO_CALLS = 0; math.random = function() XO_CALLS = XO_CALLS + 1; return 0.5 end"
    )
    g = make(env, fixed_random=False)
    calls = []
    for on in (True, False, True):
        mix(g, on=on)
        before = int(env.G.XO_CALLS)
        go(g, "starlight", style="stream", trail=False, advance=0.1, n=10, nPurple=3)
        calls.append(int(env.G.XO_CALLS) - before)
        g.tick(0.05, 40)  # let it land
    assert calls[0] == calls[1] == calls[2] and calls[0] > 0


def test_a_burst_mixes_the_normal_orbs_evenly(env):
    g = make(env)
    mix(g, balance=50)
    out = burst_tints(g, n=10, nPurple=4)
    assert [r for r, _ in out] == [True] * 4 + [False] * 6
    for rested, tint in out[:4]:
        assert near(tint, RESTED)  # rested orbs are untouched
    normals = [tint for rested, tint in out if not rested]
    _, s = split(6, 50)
    want = [GREEN if is_secondary(j, 6, s) else PRIMARY for j in range(1, 7)]
    for tint, colour in zip(normals, want):
        assert near(tint, colour)
    assert sum(near(t, GREEN) for t in normals) == 3


@pytest.mark.parametrize("balance,count", [(0, 0), (100, 8), (50, 4), (25, 2), (75, 6)])
def test_the_share_follows_the_balance(env, balance, count):
    g = make(env)
    mix(g, balance=balance)
    tints = [tint for _, tint in burst_tints(g, n=8)]
    assert sum(near(t, GREEN) for t in tints) == count
    assert sum(near(t, PRIMARY) for t in tints) == 8 - count


def test_class_colour_replaces_only_the_primary(env):
    g = make(env)
    env.lua.execute(
        "function UnitClass() return 'Mage', 'MAGE', 8 end; RAID_CLASS_COLORS = { MAGE = { r = 0.25, g = 0.78, b = 0.92 } }"
    )
    mix(g, balance=50)
    g.db.classColor = True
    tints = [tint for _, tint in burst_tints(g, n=6)]
    assert sum(near(t, [0.25, 0.78, 0.92]) for t in tints) == 3
    assert sum(near(t, GREEN) for t in tints) == 3


def test_no_rested_tint_means_every_orb_is_normal(env):
    g = make(env)
    mix(g, balance=50)
    g.db.restedTint = False
    tints = [tint for _, tint in burst_tints(g, n=6, nPurple=4)]
    assert (
        sum(near(t, GREEN) for t in tints) == 3
        and sum(near(t, PRIMARY) for t in tints) == 3
    )


@pytest.mark.parametrize("shape", ["retro", "bubble", "crackle"])
def test_every_shape_takes_the_mix(env, shape):
    g = make(env)
    mix(g, balance=50)
    go(g, shape, style="stream", trail=False, advance=0.1, n=6)
    # each shape tints its own layers from the colour; a green orb is greener than its primary twin
    greens = [
        o
        for o in flying(g)
        if tint_of(o.body)[1] > tint_of(o.body)[0] and tint_of(o.body)[1] > 0.5
    ]
    assert 2 <= len(greens) <= 4


@pytest.mark.parametrize("style", ["crossfade", "streampop"])
def test_the_other_styles_take_the_mix(env, style):
    g = make(env)
    mix(g, balance=50)
    fire(g, style, n=6)
    g.tick(0.05, 6)
    tints = [tuple(tint_of(o.body)) for o in live_recs(g)]
    assert len(tints) == 6
    assert (
        sum(near(t, GREEN) for t in tints) == 3
        and sum(near(t, PRIMARY) for t in tints) == 3
    )


# ---------------------------------------------------------------- the nameplate pop


def pop_bodies(g):
    textures = pop_textures(g)
    return [
        tuple(tint_of(textures[i])) for i in range(1, len(textures), 3)
    ]  # (under, body, spark) per orb


def test_the_pop_mixes_its_normal_orbs(env):
    g = make(env)
    mix(g, balance=50)
    fire(g, "popstream", n=10, nPurple=4)
    bodies = pop_bodies(g)
    assert len(bodies) >= 10
    bodies = bodies[:10]
    for tint in bodies[:4]:
        assert near(tint, RESTED)
    normals = bodies[4:]
    _, s = split(6, 50)
    for j, tint in enumerate(normals, start=1):
        assert near(tint, GREEN if is_secondary(j, 6, s) else PRIMARY), j


def test_the_pop_with_the_second_colour_off_is_today(env):
    g = make(env)
    mix(g, on=False)
    fire(g, "popstream", n=8, nPurple=2)
    bodies = pop_bodies(g)[:8]
    for i, tint in enumerate(bodies):
        assert near(tint, RESTED if i < 2 else PRIMARY)


# ---------------------------------------------------------------- the arrival flash


def test_the_flash_stays_primary(env):
    g = make(env)
    mix(g, primary=[1, 0, 0], second=[0, 1, 0], balance=100, rested=[0, 0, 1])
    g.stub.xp, g.stub.xpMax = 500, 1000
    g.slash("test 5")
    flash = None
    for _ in range(400):
        g.stub.tick(0.01)
        candidates = [
            f
            for f in g.stub.frames.values()
            if f.kind == "Texture"
            and f.shown
            and f.calls
            and f.calls["SetTexture"]
            and str(f.calls["SetTexture"][1]).endswith("media\\flash")
        ]
        if candidates:
            flash = candidates[0]
            break
    assert flash is not None
    got = [float(flash.calls["SetVertexColor"][i]) for i in (1, 2, 3)]
    assert got == pytest.approx(
        [1, 0.45, 0.45]
    )  # red lifted towards white, no green in it


def test_normal_rgb_stays_primary(m):
    mix(m, primary=[1, 0, 0], second=[0, 1, 0], balance=100)
    assert [float(v) for v in m.ns.Orbs.NormalRGB(m.db)] == pytest.approx([1, 0, 0])


# ---------------------------------------------------------------- the options preview


def preview_bodies(sp):
    box = sp.orbArea
    return [
        (bool(box.rested[i]), tuple(tint_of(box.tex[(i - 1) * 3 + 2])))
        for i in range(1, int(box.n) + 1)
    ]


def sync(m):
    sp = m.ns.ShapePreview
    sp.Sync(sp)
    m.stub.tick(0.1)
    return sp


def test_the_preview_shows_the_same_mix(m):
    up(m)
    mix(m, balance=50)
    m.db.density, m.db.previewCluster = 100, False
    sp = sync(m)
    slots = preview_bodies(sp)
    assert len(slots) >= 6 and any(r for r, _ in slots) and not all(r for r, _ in slots)
    normals = [t for r, t in slots if not r]
    _, s = split(len(normals), 50)
    picked = set(secondary_order(len(normals))[:s])
    for j, tint in enumerate(normals, start=1):
        assert near(tint, GREEN if j in picked else PRIMARY), j
    for r, tint in slots:
        if r:
            assert near(tint, RESTED)


def test_raising_the_share_only_adds_secondary_orbs_in_the_preview(m):
    # an orb that took the second colour keeps it as the share goes up, so the slider reads as "more of them"
    up(m)
    mix(m, balance=0)
    m.db.density, m.db.previewCluster = 200, False
    sp = sync(m)
    previous = set()
    for balance in range(0, 101, 5):
        m.db.colorBalance = balance
        sp = sync(m)
        now = {i for i, (r, t) in enumerate(preview_bodies(sp)) if not r and near(t, GREEN)}
        assert previous <= now, balance
        previous = now
    assert previous and all(near(t, GREEN) for r, t in preview_bodies(sp) if not r)


def test_the_preview_off_shows_primary_only(m):
    up(m)
    mix(m, on=False)
    sp = sync(m)
    for r, tint in preview_bodies(sp):
        assert near(tint, RESTED if r else PRIMARY)


def test_changing_the_second_colour_settings_redraws_the_preview(m):
    up(m)
    mix(m, on=False)
    sp = sync(m)
    before = [t for _, t in preview_bodies(sp)]
    m.db.color2On = True
    sp = sync(m)
    after_on = [t for _, t in preview_bodies(sp)]
    assert after_on != before
    m.db.color2 = table(m, [0, 0, 1])
    sp = sync(m)
    after_colour = [t for _, t in preview_bodies(sp)]
    assert after_colour != after_on
    m.db.colorBalance = 100
    sp = sync(m)
    after_balance = [t for _, t in preview_bodies(sp)]
    assert after_balance != after_colour
    assert all(
        near(t, [0, 0, 1])
        for (r, _), t in zip(preview_bodies(sp), after_balance)
        if not r
    )


# ---------------------------------------------------------------- the Look tab


@pytest.fixture
def look(env):
    m = build(env)
    show(m)
    return m


def same(m, a, b):
    return bool(m.lua.eval("rawequal")(a, b))


def row_y(m, key):
    return -m.opt.rows[key].points[1][5]


def test_the_row_sits_above_the_rested_row_in_the_same_layout(look):
    m = look
    assert row_y(m, "restedTint") == row_y(m, "color2On") + 30
    assert m.opt.rows["color2On"].height == 28
    assert same(
        m, m.opt.rows["color2On"], m.opt.rows["color2"]
    )  # one row holds the tickbox and the swatch
    tick, swatch, rested_tick, rested_swatch = (
        ctl(m, "color2On"),
        ctl(m, "color2"),
        ctl(m, "restedTint"),
        ctl(m, "restedColor"),
    )
    assert tick.points[1][4] == rested_tick.points[1][4]
    assert swatch.points[1][4] == rested_swatch.points[1][4]
    assert "Secondary Colour" in panel_texts(m)


def test_the_tickbox_toggles_and_the_swatch_follows(look):
    m = look
    tick, swatch = ctl(m, "color2On"), ctl(m, "color2")
    assert (
        tick.checked is False
        and swatch.alpha == pytest.approx(0.35)
        and not swatch.IsEnabled(swatch)
    )
    m.stub.click(tick)
    assert m.db.color2On is True and swatch.alpha == 1 and swatch.IsEnabled(swatch)
    m.stub.click(tick)
    assert m.db.color2On is False and swatch.alpha == pytest.approx(0.35)


def test_the_swatch_edits_the_second_colour(look):
    m = look
    m.db.color2On = True
    m.ns.Options.Refresh(m.ns.Options)
    m.stub.click(ctl(m, "color2"))
    cp = m.G.ColorPickerFrame
    cp.r, cp.g, cp.b = 0.2, 0.3, 0.4
    cp.info.swatchFunc()
    assert [float(m.db.color2[i]) for i in (1, 2, 3)] == pytest.approx([0.2, 0.3, 0.4])
    assert [float(m.db.color[i]) for i in (1, 2, 3)] == pytest.approx(PRIMARY)


def test_the_tickbox_tooltip(look):
    m = look
    m.stub.hover(ctl(m, "color2On"))
    # a title and a wrapped body (showTip2), so the long text does not run off as one line
    assert str(m.stub.tooltip.text) == "Secondary Colour"
    assert str(m.stub.tooltip.lines[1]) == (
        "Mixes the secondary colour in with your primary colour. Rested orbs keep the rested orb colour. "
        "Class colour only replaces the primary colour."
    )


def test_one_reset_covers_the_tickbox_and_the_swatch(look):
    m = look
    m.db.color2On, m.db.color2 = True, table(m, [0.5, 0.5, 0.5])
    m.ns.Options.Refresh(m.ns.Options)
    assert (
        same(m, m.opt.resets["color2On"], m.opt.resets["color2"])
        and m.opt.resets["color2On"].shown
    )
    m.stub.hover(m.opt.resets["color2On"])
    assert str(m.stub.tooltip.text) == "Reset to default: off, #FF5050"
    m.stub.click(m.opt.resets["color2On"])
    assert m.db.color2On is False
    assert [float(m.db.color2[i]) for i in (1, 2, 3)] == SECOND


def test_the_share_slider_is_hidden_while_off_and_shown_while_on(look):
    m = look
    row, slider = m.opt.rows["colorBalance"], ctl(m, "colorBalance")
    assert not row.shown
    m.stub.click(ctl(m, "color2On"))
    assert row.shown
    assert (slider.minV, slider.maxV, slider.step) == (0, 100, 5)
    assert "Secondary share" in panel_texts(m)
    m.stub.click(ctl(m, "color2On"))
    assert not row.shown


def test_the_share_slider_writes_the_balance_and_has_a_reset(look):
    m = look
    m.stub.click(ctl(m, "color2On"))
    m.stub.slide(ctl(m, "colorBalance"), 30)
    assert m.db.colorBalance == 30 and "30%" in panel_texts(m)
    right_click(m, "colorBalance")
    m.stub.enterText(m.opt.editBoxes["colorBalance"], "73")
    assert m.db.colorBalance == 75
    m.stub.hover(m.opt.resets["colorBalance"])
    assert str(m.stub.tooltip.text) == "Reset to default: 50%"
    m.stub.click(m.opt.resets["colorBalance"])
    assert m.db.colorBalance == 50


def test_the_max_orbs_row_moves_up_when_the_share_slider_is_hidden(look):
    m = look
    off_y = row_y(m, "cap")
    assert (
        off_y == row_y(m, "restedTint") + 28 + 8
    )  # straight under the colour rows, no hole
    m.stub.click(ctl(m, "color2On"))
    assert row_y(m, "cap") == off_y + 32
    assert row_y(m, "colorBalance") == row_y(m, "color2On") + 28
    m.stub.click(ctl(m, "color2On"))
    assert row_y(m, "cap") == off_y


def test_the_second_colour_comes_above_the_rested_colour(look):
    m = look
    tab_height = look.opt.tabHeights.Look
    order = ("color", "color2On", "restedTint", "cap")
    off = {k: row_y(m, k) for k in order}
    assert [off[k] for k in order] == sorted(off.values())  # top to bottom
    assert not m.opt.rows["colorBalance"].shown
    assert off["color2On"] == off["color"] + 30
    assert off["restedTint"] == off["color2On"] + 30  # directly under, no hole
    assert off["cap"] == off["restedTint"] + 28 + 8
    m.stub.click(ctl(m, "color2On"))
    assert m.opt.rows["colorBalance"].shown
    on = {k: row_y(m, k) for k in order}
    assert on["color"] == off["color"] and on["color2On"] == off["color2On"]
    assert on["color2On"] < row_y(m, "colorBalance") < on["restedTint"]
    assert row_y(m, "colorBalance") == on["color2On"] + 28
    assert on["restedTint"] == off["restedTint"] + 32
    assert on["cap"] == off["cap"] + 32
    assert on["restedTint"] == row_y(m, "colorBalance") + 32 + 2  # the usual 2 px under the slider
    m.stub.click(ctl(m, "color2On"))
    assert {k: row_y(m, k) for k in order} == off
    assert look.opt.tabHeights.Look == tab_height == 468  # unchanged from before the reorder


def test_the_look_tab_height(look):
    assert look.opt.tabHeights.Look == 468 <= 500
