"""The options preview keeps its orbs' animation running through live setting changes: a slider step sets the orbs up
again (new colours, sizes, speeds) but an orb that is already on screen keeps its own clock and its random phase
(Starlight's sparkle angle, Retro's blink, Bubble's breathing, Crackle's bolt timer and frame), so nothing strobes or
jumps. A new slot or a new shape starts fresh, and flying orbs still get a fresh phase every burst."""

import pytest
from test_m5 import build
from test_shape_look import tick, up

# the animation state each shape's set-up draws at random (the preview's own Starlight set-up for starlight)
ANIM = {
    "starlight": ("rotation",),
    "retro": ("phase",),
    "bubble": ("phase",),
    "crackle": ("boltAt", "boltFrame", "boltTurn", "boltAlpha"),
}


def preview(m):
    return m.ns.ShapePreview.orbArea


def anim(m, shape):
    box = preview(m)
    return [
        tuple(float(box.st[i][key]) for key in ANIM[shape]) + (float(box.st[i].born),)
        for i in range(1, int(box.n) + 1)
    ]


def with_shape(env, shape):
    m = build(env)
    up(m)
    m.slash("shape " + shape)
    tick(m, 10)
    return m


def resync(m):
    m.ns.ShapePreview.Sync(m.ns.ShapePreview)


@pytest.mark.parametrize("shape", list(ANIM))
def test_a_slider_step_keeps_every_orbs_animation(env, shape):
    m = with_shape(env, shape)
    before = anim(m, shape)
    tables = [preview(m).st[i] for i in range(1, int(preview(m).n) + 1)]
    m.db.color2On = True
    resync(m)
    for balance in (
        55,
        60,
        65,
        70,
    ):  # dragging the Secondary share slider: one set-up per step
        m.ns.db.colorBalance = balance
        resync(m)
    assert anim(m, shape) == before
    same = m.lua.eval("rawequal")
    assert all(same(preview(m).st[i], t) for i, t in enumerate(tables, 1))


@pytest.mark.parametrize("shape", list(ANIM))
def test_a_slider_step_still_applies_the_new_look(env, shape):
    m = with_shape(env, shape)
    m.ns.SetLook("size", 20)
    resync(m)
    assert float(preview(m).st[1].base) == pytest.approx(float(m.ns.OrbSize(m.db)))


def test_the_crackle_speed_changes_the_interval_but_not_the_bolt(env):
    m = with_shape(env, "crackle")
    box = preview(m)
    before = anim(m, "crackle")
    every = float(box.st[1].boltEvery)
    m.ns.SetLook("crackleSpeed", 200)
    resync(m)
    assert float(box.st[1].boltEvery) == pytest.approx(every / 2)
    assert anim(m, "crackle") == before


def test_each_orb_runs_on_its_own_clock_from_its_birth(env):
    m = with_shape(env, "crackle")
    box = preview(m)
    # a fresh shape's orbs are born now, so their first bolts are spread over one interval (as in flight), not all
    # due at once because the preview has been open a while
    born = float(box.st[1].born)
    assert born == pytest.approx(float(box.time), abs=0.6)
    for i in range(1, int(box.n) + 1):
        st = box.st[i]
        assert (
            float(st.boltAt) - (float(box.time) - float(st.born))
            <= float(st.boltEvery) + 1e-9
        )


def test_a_new_shape_starts_fresh(env):
    m = with_shape(env, "retro")
    old = preview(m).st[1]
    m.slash("shape bubble")
    tick(m, 1)
    assert not m.lua.eval("rawequal")(preview(m).st[1], old)


def test_more_orbs_keep_the_old_ones_and_add_fresh_ones(env):
    m = with_shape(env, "bubble")
    box = preview(m)
    n = int(box.n)
    before = anim(m, "bubble")
    tick(m, 20)
    m.ns.SetLook("density", 200)
    resync(m)
    assert int(box.n) > n
    assert anim(m, "bubble")[:n] == before
    assert float(box.st[n + 1].born) > before[0][-1]  # the new ones are born later


def test_flying_orbs_still_get_a_fresh_phase_each_set_up(env):
    m = with_shape(env, "bubble")
    tex = preview(m).tex
    st = m.lua.table()  # a recycled flight record never carries the preview's keep flag
    m.ns.OrbShapes.by.bubble.setup(tex[1], tex[2], tex[3], st, 1, 1, 1)
    phases = {float(st.phase)}
    for _ in range(5):
        m.ns.OrbShapes.by.bubble.setup(tex[1], tex[2], tex[3], st, 1, 1, 1)
        phases.add(float(st.phase))
    assert len(phases) > 1


@pytest.mark.parametrize("shape", list(ANIM))
def test_a_set_up_draws_at_once_so_no_frame_shows_an_empty_preview(env, shape):
    # a slider can change the look after the preview's OnUpdate already ran this frame; the set-up hides and restyles
    # every texture, so it must draw them again itself or the frame is rendered with no orbs (a black flicker)
    m = with_shape(env, shape)
    box = preview(m)
    m.db.color2On = True
    resync(m)  # no tick after it
    for i in range(1, int(box.n) + 1):
        assert box.tex[(i - 1) * 3 + 2].shown, i  # the body
