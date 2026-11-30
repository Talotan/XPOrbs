"""P2a: minimap button (LibDataBroker + LibDBIcon), Addon Compartment entry, /xporbs minimap, option checkbox."""

import struct

import pytest
from conftest import ROOT, TESTS, addon_files, lua_list
from test_m5 import build, ctl, show

NAME = "XPOrbs"


def make(env, libs=True, drop=None):
    """Full addon with the options stubs; libs=False leaves LibStub undefined, drop= removes one library."""

    def pre(e):
        e.load_chunk(TESTS / "stubs_p2a.lua", "stubs_p2a.lua")(e.ns)
        if drop:
            e.ns.stub.p2a.libs[drop] = None
        if not libs:
            e.G.LibStub = None

    m = build(env, pre=pre)
    m.p2a = env.ns.stub.p2a
    m.opened = env.lua.table()
    env.lua.eval(
        "function(ns, t) ns.commands.options = function() t[#t + 1] = 1 end end"
    )(env.ns, m.opened)
    return m


@pytest.fixture
def m(env):
    return make(env)


# ---------------------------------------------------------------- toc and icon


def toc_fields():
    out = {}
    for line in (ROOT / "XPOrbs.toc").read_text(encoding="utf-8").splitlines():
        if line.startswith("## ") and ":" in line:
            k, v = line[3:].split(":", 1)
            out[k.strip()] = v.strip()
    return out


def test_icon_texture_is_a_64px_32bit_tga():
    assert toc_fields()["IconTexture"] == "Interface\\AddOns\\XPOrbs\\media\\icon-list"
    path = ROOT / "media" / "icon-list.tga"  # bordered: AddOns list draws no frame
    assert path.is_file()
    hdr = path.read_bytes()[:18]
    w, h = struct.unpack("<HH", hdr[12:16])
    assert (w, h, hdr[16]) == (64, 64, 32)
    assert hdr[1] == 0 and hdr[2] in (2, 10)  # no colour map; true-colour, raw or RLE


def test_libs_listed_first_in_toc():
    lines = (ROOT / "XPOrbs.toc").read_text(encoding="utf-8").splitlines()
    files = [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
    assert [f.replace("\\", "/") for f in files[:4]] == [
        "Libs/LibStub/LibStub.lua",
        "Libs/CallbackHandler-1.0/CallbackHandler-1.0.lua",
        "Libs/LibDataBroker-1.1/LibDataBroker-1.1.lua",
        "Libs/LibDBIcon-1.0/LibDBIcon-1.0.lua",
    ]
    assert "Minimap.lua" in addon_files()
    assert addon_files()[0] == "Core.lua"


@pytest.mark.parametrize(
    "field",
    [
        "AddonCompartmentFunc",
        "AddonCompartmentFuncOnEnter",
        "AddonCompartmentFuncOnLeave",
    ],
)
def test_compartment_functions_exist_after_load(m, field):
    fn = toc_fields()[field]
    assert fn.startswith("XPOrbs_OnAddonCompartment")
    assert m.G[fn] is not None


# ---------------------------------------------------------------- libs present


def test_registered_once_with_name_and_minimap_db(m):
    regs = m.p2a.registers
    assert len(regs) == 1
    assert regs[1].name == NAME
    assert m.lua.eval("rawequal")(regs[1].db, m.account.minimap)
    obj = m.p2a.object
    assert obj.type == "launcher"
    assert obj.icon == "Interface\\AddOns\\XPOrbs\\media\\icon"
    # the texture path the game resolves must exist as a 64x64 32-bit TGA
    tga = (ROOT / "media" / "icon.tga").read_bytes()
    assert (
        obj.icon != toc_fields()["IconTexture"]
    )  # the minimap button stays borderless (LibDBIcon rings it)
    assert tga[2] == 2 and tga[12:16] == bytes([64, 0, 64, 0]) and tga[16] == 32
    assert obj.label == "XP Orbs" and obj.text == "XP Orbs"


def test_left_click_opens_options(m):
    m.p2a.object.OnClick(None, "LeftButton")
    assert len(m.opened) == 1


def test_right_click_toggles_enabled_and_prints(m):
    m.p2a.object.OnClick(None, "RightButton")
    assert m.db.enabled is False
    assert m.say()[-1].endswith(": orbs off")
    m.p2a.object.OnClick(None, "RightButton")
    assert m.db.enabled is True
    assert m.say()[-1].endswith(": orbs on")
    assert len(m.opened) == 0


def test_right_click_refreshes_open_panel(m):
    show(m)
    m.p2a.object.OnClick(None, "RightButton")
    assert ctl(m, "enabled").checked is False


def test_tooltip_lines(m):
    tt = m.stub.newTooltip()
    m.p2a.object.OnTooltipShow(tt)
    assert tt.title == "XP Orbs"
    lines = lua_list(tt.lines)
    assert [x.text for x in lines] == [
        "orbs on",
        "Left-click: options",
        "Right-click: turn orbs on/off",
        "Shift + right-click: hide this button",
    ]
    assert lines[1].r == lines[1].g == lines[1].b < 1  # grey hints
    m.db.enabled = False
    tt = m.stub.newTooltip()
    m.p2a.object.OnTooltipShow(tt)
    assert tt.lines[1].text == "orbs off"


def test_compartment_click_enter_leave(m):
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "LeftButton")
    assert len(m.opened) == 1
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "RightButton")
    assert m.db.enabled is False
    m.G.XPOrbs_OnAddonCompartmentEnter(NAME, m.lua.table())
    gt = m.G.GameTooltip
    assert gt.owner is not None and gt.shown is True
    assert gt.title == "XP Orbs" and gt.lines[1].text == "orbs off"
    m.G.XPOrbs_OnAddonCompartmentLeave()
    assert gt.shown is False


# ---------------------------------------------------------------- the icon follows enabled

ICON_ON = r"Interface\AddOns\XPOrbs\media\icon"
ICON_OFF = r"Interface\AddOns\XPOrbs\media\icon-off"


def is_ok(result):
    return result is True  # a refusal comes back as (False, reason)


def read_tga(name):
    raw = (ROOT / "media" / name).read_bytes()
    w, h = struct.unpack("<HH", raw[12:16])
    return raw[:18], raw[18 : 18 + w * h * 4]


def test_icon_after_load_follows_enabled(env):
    assert make(env).p2a.object.icon == ICON_ON


def test_icon_after_load_is_grey_when_saved_disabled(env):
    saved = env.lua.table_from({"version": 8, "profiles": env.lua.table_from(
        {"Default": env.lua.table_from({"enabled": False})})})
    env.G.XPOrbsDB = saved
    m = make(env)
    assert m.db.enabled is False and m.p2a.object.icon == ICON_OFF


@pytest.mark.parametrize("via_compartment", [False, True])
def test_right_click_swaps_the_icon(m, via_compartment):
    def right_click():
        if via_compartment:
            m.G.XPOrbs_OnAddonCompartmentClick(NAME, "RightButton")
        else:
            m.p2a.object.OnClick(None, "RightButton")

    assert m.p2a.object.icon == ICON_ON
    right_click()
    assert m.db.enabled is False and m.p2a.object.icon == ICON_OFF
    right_click()
    assert m.db.enabled is True and m.p2a.object.icon == ICON_ON


def test_enabled_checkbox_and_its_reset_swap_the_icon(m):
    show(m)
    m.stub.click(ctl(m, "enabled"))
    assert m.db.enabled is False and m.p2a.object.icon == ICON_OFF
    m.stub.click(m.opt.resets["enabled"])  # the row's reset puts it back on
    assert m.db.enabled is True and m.p2a.object.icon == ICON_ON
    m.stub.click(ctl(m, "enabled"))
    assert m.p2a.object.icon == ICON_OFF
    m.stub.click(ctl(m, "enabled"))
    assert m.p2a.object.icon == ICON_ON


def test_slash_reset_and_the_panel_reset_swap_the_icon_back(m):
    m.p2a.object.OnClick(None, "RightButton")
    assert m.p2a.object.icon == ICON_OFF
    m.slash("reset")
    assert m.db.enabled is True and m.p2a.object.icon == ICON_ON
    m.p2a.object.OnClick(None, "RightButton")
    assert m.p2a.object.icon == ICON_OFF
    show(m)
    m.stub.click(m.opt.resetAll)
    m.stub.popupAccept(m.stub.popupDialog)
    assert m.db.enabled is True and m.p2a.object.icon == ICON_ON


def test_profile_operations_swap_the_icon(m):
    ns, profiles, icon = m.ns, m.ns.Profiles, lambda: m.p2a.object.icon
    assert is_ok(profiles.New("Off"))  # a copy of Default (enabled), now active
    ns.db.enabled = False  # the box changed behind the icon's back: only a profile change fixes it
    assert icon() == ICON_ON
    assert is_ok(profiles.Switch("Default"))
    assert ns.db.enabled is True and icon() == ICON_ON
    assert is_ok(profiles.Switch("Off"))  # the other state
    assert ns.db.enabled is False and icon() == ICON_OFF
    assert is_ok(profiles.CopyFrom("Default"))  # Off becomes a copy of the enabled Default
    assert ns.db.enabled is True and icon() == ICON_ON
    ns.db.enabled = False
    assert is_ok(profiles.New("Off2"))  # a copy of a disabled profile
    assert ns.db.enabled is False and icon() == ICON_OFF
    assert is_ok(profiles.Reset())
    assert ns.db.enabled is True and icon() == ICON_ON
    m.account.profiles["Default"].enabled = False
    assert is_ok(profiles.Switch("Default"))
    assert icon() == ICON_OFF
    assert is_ok(profiles.Switch("Off2"))
    assert icon() == ICON_ON
    assert is_ok(profiles.Delete("Off2"))  # active profile deleted: back on Default, which is off
    assert ns.activeProfile == "Default" and ns.db.enabled is False and icon() == ICON_OFF


def test_icon_is_only_written_when_it_differs(m):
    obj, writes = m.p2a.object, m.lua.table()
    m.lua.eval(
        """function(obj, writes)
            local real = {}
            for k, v in pairs(obj) do real[k] = v; obj[k] = nil end
            setmetatable(obj, {
                __index = real,
                __newindex = function(_, k, v) if k == "icon" then writes[#writes + 1] = v end real[k] = v end,
            })
        end"""
    )(obj, writes)
    m.ns.Minimap.RefreshIcon()
    m.ns.Minimap.RefreshIcon()
    assert len(lua_list(writes)) == 0
    m.p2a.object.OnClick(None, "RightButton")
    assert [str(x) for x in lua_list(writes)] == [ICON_OFF]


@pytest.mark.parametrize("kw", [{"libs": False}, {"drop": "LibDBIcon-1.0"}, {"drop": "LibDataBroker-1.1"}])
def test_refresh_icon_is_a_no_op_without_the_libraries(env, kw):
    m = make(env, **kw)
    m.ns.Minimap.RefreshIcon()
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "RightButton")
    m.ns.Profiles.Reset()
    show(m)
    m.stub.click(ctl(m, "enabled"))


def test_icon_off_tga_is_a_grey_copy_of_the_icon():
    head_on, px_on = read_tga("icon.tga")
    head_off, px_off = read_tga("icon-off.tga")
    assert head_off == head_on
    assert head_off[2] == 2 and head_off[12:16] == bytes([64, 0, 64, 0]) and head_off[16] == 32
    assert len(px_off) == 64 * 64 * 4
    for i in range(0, len(px_on), 4):
        b, g, r, a = px_on[i : i + 4]  # TGA stores BGRA
        ob, og, orr, oa = px_off[i : i + 4]
        assert oa == a
        assert ob == og == orr
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        assert abs(ob - lum * 0.75) <= 1.0, i


# ---------------------------------------------------------------- /xporbs minimap and the checkbox


def test_slash_minimap_off_on(m):
    m.slash("minimap off")
    assert m.account.minimap.hide is True
    assert m.p2a.calls[len(m.p2a.calls)] == "Hide" and m.p2a.shown[NAME] is False
    m.slash("minimap on")
    assert m.account.minimap.hide is False
    assert m.p2a.calls[len(m.p2a.calls)] == "Show" and m.p2a.shown[NAME] is True


def test_slash_minimap_reports_state_and_help(m):
    m.slash("minimap")
    assert "minimap button shown" in m.say()[-1]
    m.slash("minimap off")
    m.slash("minimap")
    assert "minimap button hidden" in m.say()[-1]
    m.slash("minimap banana")
    assert "usage: /xporbs minimap on|off" in m.say()[-1]
    m.slash("help")
    assert any("/xporbs minimap on|off" in line for line in m.say())
    m.slash("status chat")
    assert any(line.endswith("minimap button: hidden") for line in m.say())


def test_checkbox_drives_same_path(m):
    show(m)
    box = ctl(m, "minimap")
    assert box.checked is True
    m.stub.click(box)
    assert m.account.minimap.hide is True and m.p2a.shown[NAME] is False
    m.stub.click(box)
    assert m.account.minimap.hide is False and m.p2a.shown[NAME] is True
    m.slash("minimap off")
    show(m)
    assert box.checked is False


# ---------------------------------------------------------------- saved settings


def test_old_save_without_minimap_gets_default(env):
    env.G.XPOrbsDB = env.lua.table_from({"density": 250, "version": 5})
    m = make(env)
    assert m.account.minimap.hide is False and m.db.density == 250


@pytest.mark.parametrize("bad", ["yes", 7, True])
def test_corrupt_minimap_is_reset(env, bad):
    env.G.XPOrbsDB = env.lua.table_from({"minimap": bad, "version": 5})
    m = make(env)
    assert m.account.minimap.hide is False


def test_non_boolean_hide_is_reset(env):
    env.G.XPOrbsDB = env.lua.table_from(
        {"version": 5, "minimap": env.lua.table_from({"hide": "no"})}
    )
    m = make(env)
    assert m.account.minimap.hide is False


def test_minimap_pos_survives_sanitize(env):
    mm = env.lua.table_from({"hide": True, "minimapPos": 123.5})
    env.G.XPOrbsDB = env.lua.table_from({"version": 5, "minimap": mm})
    m = make(env)
    assert m.account.minimap.minimapPos == 123.5 and m.account.minimap.hide is True


def test_reset_restores_default_and_keeps_table(m):
    table = m.account.minimap
    m.slash("minimap off")
    table.minimapPos = 10  # LibDBIcon's own key: reset must leave it where the player dragged it
    refreshes = m.p2a.refreshes
    m.slash("reset")
    assert m.lua.eval("rawequal")(
        m.account.minimap, table
    )  # LibDBIcon still holds this table
    # schema 8: /xporbs reset is the current profile only; the minimap button is an account setting and is left as it
    # was (it was hidden, and stays hidden; LibDBIcon is not asked to refresh)
    assert m.account.minimap.hide is True and m.account.minimap.minimapPos == 10
    assert m.p2a.shown[NAME] is False and m.p2a.refreshes == refreshes


# ---------------------------------------------------------------- libs missing


@pytest.mark.parametrize(
    "kw", [{"libs": False}, {"drop": "LibDBIcon-1.0"}, {"drop": "LibDataBroker-1.1"}]
)
def test_libs_missing_addon_still_works(env, kw):
    m = make(env, **kw)
    assert len(m.p2a.registers) == 0
    assert m.ns.Minimap.err is not None
    m.slash("status chat")
    assert any("minimap button: unavailable (" in line for line in m.say())
    # the slash command and the options checkbox still save the choice
    m.slash("minimap off")
    assert m.account.minimap.hide is True
    show(m)
    m.stub.click(ctl(m, "minimap"))
    assert m.account.minimap.hide is False
    # the compartment entry needs no library
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "LeftButton")
    assert len(m.opened) == 1
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "RightButton")
    assert m.db.enabled is False
    m.slash("reset")  # reset with no library must not throw either


def test_libs_missing_error_logged_once(env):
    env.G.XPOrbsDB = env.lua.table_from({"debug": True, "version": 5})
    m = make(env, libs=False)
    entries = [str(x) for x in lua_list(m.account.log)]
    assert sum("MINIMAP_ERR" in x for x in entries) == 1


# ---------------------------------------------------------------- left-click toggles the options


SETTINGS_PANEL = """
function(G)
    local sp = { shown = false, hides = 0 }
    function sp:IsShown() return self.shown end
    function sp:Hide() self.shown = false; self.hides = self.hides + 1 end
    function sp:Close() self.shown = false end
    G.SettingsPanel = sp
    return sp
end
"""


def open_window(m, ours=True):
    """Stub the Settings window as open; ours=False means another addon's category is showing."""
    sp = m.lua.eval(SETTINGS_PANEL)(m.G)
    sp.shown = True
    if ours:
        show(m)
        m.opt.panel.Show(m.opt.panel)
    else:
        m.opt.panel.Hide(
            m.opt.panel
        )  # stub frames start shown; a real canvas panel is hidden off-category
    return sp


@pytest.mark.parametrize("via", ["button", "compartment"])
def test_second_click_closes_open_options(m, via):
    def click():
        if via == "button":
            m.p2a.object.OnClick(None, "LeftButton")
        else:
            m.G.XPOrbs_OnAddonCompartmentClick(NAME, "LeftButton")

    click()  # window not open yet: opens
    assert len(m.opened) == 1
    sp = open_window(m)
    click()  # open on our category: closes, does not reopen
    assert sp.shown is False and len(m.opened) == 1
    click()
    assert len(m.opened) == 2


def test_click_switches_from_another_category(m):
    sp = open_window(m, ours=False)
    m.p2a.object.OnClick(None, "LeftButton")
    assert sp.shown is True and len(m.opened) == 1


def test_click_without_settings_panel_global(m):
    m.G.SettingsPanel = None
    m.p2a.object.OnClick(None, "LeftButton")
    m.G.XPOrbs_OnAddonCompartmentClick(NAME, "LeftButton")
    assert len(m.opened) == 2
