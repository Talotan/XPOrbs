"""The profile picker at the top of the General tab: the dropdown, New / Copy from... / Delete, their popups and layout."""

import pytest
from conftest import lua_list
from test_m5 import buttons, build, ctl, show

LABEL_X, CTRL_X, RULE_RIGHT = 32, 260, 16 + 552
TIP_BODY = (
    "Characters using the same profile share its settings. Each character remembers its choice; new characters "
    "start on Default. The minimap button, zoom calibration and debug log are the same in every profile."
)
BASE_NEW = "New profile (a copy of the current one):"
CAPTION_DEFAULT = "Shared by every character using Default."
CAPTION_OWN = "Settings below are saved in this profile."
COPY_TIP_ON = "Replace this profile's settings with another's."
COPY_TIP_OFF = "No other profiles yet. Use New to make one."
DEFAULT_TIP = "The Default profile can't be deleted."


@pytest.fixture
def m(env):
    m = build(env)
    show(m)
    return m


def P(m):
    return m.ns.Profiles


def ok(res):
    return res if isinstance(res, bool) else res[0]


def make(m, *names):
    for name in names:
        assert ok(P(m).New(name))


def names(m):
    lst = P(m).List()
    return [str(lst[i]) for i in range(1, len(lst) + 1)]


def menu(m):
    """(text, selected) of the profile dropdown's radios, as the menu would be built right now."""
    dd = ctl(m, "profile")
    dd.GenerateMenu(dd)
    return [(str(e.text), bool(e.selected)) for e in lua_list(dd.menuRoot.entries)]


def copy_menu(m):
    dd = ctl(m, "profileCopy")
    dd.GenerateMenu(dd)
    return [str(e.text) for e in lua_list(dd.menuRoot.buttons)]


def chat(m):
    return m.say()


def row_y(m, key):
    return -m.opt.rows[key].points[1][5]


def geom(frame):
    p = frame.points[1]
    return (p[4], frame.width, frame.height)


def dialog(m):
    return m.stub.popupDialog


def last_popup(m):
    return str(m.stub.popups[len(m.stub.popups)])


def tooltip(m):
    t = m.stub.tooltip
    return str(t.text), [str(x) for x in lua_list(t.lines)] if t.lines else []


# ---------------------------------------------------------------- layout


def test_the_profile_rows_sit_at_the_top_of_the_general_tab(m):
    assert row_y(m, "profile") == 8
    assert row_y(m, "profileButtons") == 40
    assert row_y(m, "profileCaption") == 66 and m.opt.rows.profileCaption.height == 20
    assert (m.opt.rules.profile.points[1][4], m.opt.rules.profile.points[1][5]) == (16, -90)  # a faint rule 4 px under the caption
    assert row_y(m, "enabled") == 96  # the first checkbox row, 6 px under the rule
    assert (
        row_y(m, "profile")
        < row_y(m, "profileButtons")
        < row_y(m, "profileCaption")
        < row_y(m, "enabled")
    )


def test_the_rule_is_a_faint_full_width_line(m):
    for key in ("profile", "account"):
        rule = m.opt.rules[key]
        assert (rule.width, rule.height) == (552, 1) and rule.points[1][4] == 16
        assert [rule.calls.SetColorTexture[i] for i in (1, 2, 3, 4)] == pytest.approx([1, 1, 1, 0.15])


def test_the_general_groups_and_height(m):
    ys = [row_y(m, k) for k in ("enabled", "showAtMax", "questBursts", "exploreBursts")]
    assert ys == [96, 124, 152, 180]
    # the account group: a rule, the caption, then the minimap button, the debug log and the bug report row
    assert -m.opt.rules.account.points[1][5] == 216
    assert row_y(m, "accountCaption") == 222 and m.opt.rows.accountCaption.height == 20
    assert [row_y(m, k) for k in ("minimap", "debug", "copyStatus")] == [246, 274, 304]
    assert m.opt.tabHeights.General == row_y(m, "copyStatus") + 28 + 16 == 348
    assert m.opt.CONTENT_H == m.opt.tabHeights.Arrival == 458


def test_the_captions_are_grey_highlight_font_text_that_follows_the_profile(m):
    cap, acct = m.opt.captions.profileCaption, m.opt.captions.accountCaption
    assert cap.fontTemplate == "GameFontHighlight" and acct.fontTemplate == "GameFontHighlight"
    assert [cap.textColor[i] for i in (1, 2, 3)] == pytest.approx([0.7, 0.7, 0.7])
    assert [acct.textColor[i] for i in (1, 2, 3)] == pytest.approx([0.7, 0.7, 0.7])
    assert cap.points[1][4] == CTRL_X and acct.points[1][4] == LABEL_X
    assert str(cap.text) == CAPTION_DEFAULT and str(acct.text) == "Same in every profile"
    make(m, "Raiding")
    assert str(cap.text) == CAPTION_OWN
    P(m).Switch("Default")
    assert str(cap.text) == CAPTION_DEFAULT


def test_the_label_and_the_buttons_geometry(m):
    row = m.opt.rows.profile
    assert row.points[1][4] == 0 and row.width == 584
    new, copy, delete = (
        ctl(m, "profileNew"),
        ctl(m, "profileCopy"),
        ctl(m, "profileDelete"),
    )
    assert [geom(b) for b in (new, copy, delete)] == [(260, 66, 22), (330, 118, 22), (452, 66, 22)]
    assert [str(new.text), str(delete.text)] == ["New", "Delete"]
    assert 452 + 66 <= RULE_RIGHT  # all three end inside the rule's right edge
    for b in (new, copy, delete):
        assert b.createdParent is m.opt.rows.profileButtons or m.lua.eval("rawequal")(
            b.createdParent, m.opt.rows.profileButtons
        )


def test_the_dropdown_sits_in_the_control_column_and_its_label_in_the_label_column(m):
    labels = [
        f
        for f in lua_list(m.stub.frames)
        if f.kind == "FontString" and f.text == "Profile"
    ]
    assert labels and labels[0].points[1][4] == LABEL_X
    dd = ctl(m, "profile")
    host = dd.xpHost
    assert (
        host.points[1][4] == CTRL_X - 8
    )  # the stepper host starts 8 px left, like every other dropdown
    assert dd.width == 150


def test_no_reset_button_and_no_description_on_the_profile_row(m):
    assert m.opt.resets["profile"] is None
    row = m.opt.rows.profile
    kids = [
        f
        for f in lua_list(m.stub.frames)
        if f.kind == "FontString" and f.text and "Each character" in f.text
    ]
    assert kids == []


# ---------------------------------------------------------------- the dropdown


def test_the_menu_lists_every_profile_with_the_current_one_checked(m):
    assert menu(m) == [("Default", True)]
    make(m, "Raiding", "alpha")
    assert menu(m) == [("Default", False), ("alpha", True), ("Raiding", False)]  # alpha was made last


def test_picking_a_profile_switches_to_it_and_repaints(m):
    make(m, "Raiding")
    dd = ctl(m, "profile")
    dd.GenerateMenu(dd)
    default = lua_list(dd.menuRoot.entries)[0]
    default.setSelected()
    assert P(m).Current() == "Default"
    assert menu(m)[0] == ("Default", True)
    assert str(dd.calls.OverrideText[1]) == "Default"


def test_the_button_text_is_the_current_profile_and_long_names_are_shortened(m):
    long = "A profile with a very long name"
    make(m, long)
    shown = str(ctl(m, "profile").calls.OverrideText[1])
    assert shown != long and len(shown) <= 18 and shown.endswith("...")
    assert menu(m)[-1] == (long, True)  # the menu itself keeps the full name


def test_the_tooltip_shows_the_current_full_name_and_the_explanation(m):
    long = "A profile with a very long name"
    make(m, long)
    m.stub.hover(ctl(m, "profile"))
    title, lines = tooltip(m)
    assert title == long and lines == [TIP_BODY]


def test_a_failed_switch_prints_the_reason(m):
    m.lua.eval(
        "function(ns) ns.Profiles.Switch = function() return false, 'because' end end"
    )(m.ns)
    dd = ctl(m, "profile")
    dd.GenerateMenu(dd)
    lua_list(dd.menuRoot.entries)[0].setSelected()
    assert any("because" in line for line in chat(m))


# ---------------------------------------------------------------- New


def click_new(m):
    m.stub.click(ctl(m, "profileNew"))
    return dialog(m)


def test_new_opens_a_popup_with_an_edit_box_prefilled_with_the_key_and_highlighted(m):
    d = click_new(m)
    assert last_popup(m) == "XPORBS_PROFILE_NEW"
    assert d.info.text == "New profile (a copy of the current one):"
    assert (d.info.button1, d.info.button2, d.info.maxLetters) == (
        "Create",
        "Cancel",
        32,
    )
    assert d.info.editBoxWidth == 240
    eb = d.GetEditBox(d)
    assert str(eb.text) == "Aria Stormvale" and eb.highlighted is True
    assert d.editBox is None and d.EditBox is None  # this client only has GetEditBox


def shown_text(d):
    return str(d.GetTextFontString(d).text)


def test_a_refused_name_is_also_shown_in_the_dialog_in_red(m):
    d = click_new(m)
    assert shown_text(d) == BASE_NEW
    d.GetEditBox(d).text = "default"
    m.stub.popupAccept(d)
    assert shown_text(d) == BASE_NEW + "\n|cffff2020A profile with that name already exists.|r"
    assert any("already exists" in line for line in chat(m))  # the chat line stays
    assert str(m.stub.popupResizes[len(m.stub.popupResizes)].which) == "XPORBS_PROFILE_NEW"
    d.GetEditBox(d).text = ""
    m.stub.popupEnter(d)  # Enter shows it too, and the text is set, not appended
    assert shown_text(d) == BASE_NEW + "\n|cffff2020Enter a profile name.|r"


def test_a_popup_shown_again_never_keeps_an_old_error(m):
    d = click_new(m)
    d.GetEditBox(d).text = "default"
    m.stub.popupAccept(d)
    assert "ffff2020" in shown_text(d)
    d.info.OnShow(d, None)  # the same dialog frame, shown once more
    assert shown_text(d) == BASE_NEW


def test_the_error_line_survives_a_client_without_the_text_helpers(m):
    d = click_new(m)
    d.GetTextFontString = None
    d.Text = None
    m.G.StaticPopup_Resize = None
    d.GetEditBox(d).text = "default"
    assert m.stub.popupAccept(d) is True  # nothing thrown, popup stays open


def test_the_prefill_is_empty_when_a_profile_of_that_name_exists(m):
    make(m, "Aria Stormvale")
    P(m).Switch("Default")
    d = click_new(m)
    assert str(d.GetEditBox(d).text or "") == ""


def test_the_prefill_is_empty_without_a_character_key(m):
    m.G.UnitNameUnmodified = None
    m.G.UnitName = None
    d = click_new(m)
    assert str(d.GetEditBox(d).text or "") == ""


def test_create_makes_a_copy_and_switches_to_it(m):
    m.ns.db.cap = 22
    d = click_new(m)
    d.GetEditBox(d).text = "Raiding"
    assert not m.stub.popupAccept(d)  # the popup closes
    assert P(m).Current() == "Raiding" and m.ns.db.cap == 22
    assert menu(m)[-1] == ("Raiding", True)  # repainted
    assert str(ctl(m, "profile").calls.OverrideText[1]) == "Raiding"


def test_a_failed_create_prints_the_reason_and_keeps_the_popup_open(m):
    d = click_new(m)
    d.GetEditBox(d).text = "default"
    assert m.stub.popupAccept(d) is True
    assert any("already exists" in line for line in chat(m))
    assert P(m).Current() == "Default"
    d.GetEditBox(d).text = "Raiding"
    assert not m.stub.popupAccept(d) and P(m).Current() == "Raiding"


def test_enter_creates_like_the_button_and_stays_open_on_failure(m):
    d = click_new(m)
    d.GetEditBox(d).text = ""
    m.stub.popupEnter(d)
    assert d.shown is not False and any("profile name" in line for line in chat(m))
    d.GetEditBox(d).text = "Raiding"
    m.stub.popupEnter(d)
    assert P(m).Current() == "Raiding" and d.shown is False


def test_escape_cancels(m):
    d = click_new(m)
    d.GetEditBox(d).text = "Raiding"
    m.stub.popupEscape(d)
    assert d.shown is False and names(m) == ["Default"]


def test_a_percent_sign_in_a_name_is_harmless(m):
    d = click_new(m)
    d.GetEditBox(d).text = "100% %s %d"
    assert not m.stub.popupAccept(d)
    assert P(m).Current() == "100% %s %d"
    m.stub.click(ctl(m, "profileDelete"))
    d = dialog(m)
    assert (
        d.text_arg1 == "100% %s %d"
        and "%s" in d.info.text
        and "100%" not in d.info.text
    )
    assert (
        d.formattedText
        == 'Delete the profile "100% %s %d"? Characters using it go back to Default.'
    )


# ---------------------------------------------------------------- Copy from...


def test_copy_from_is_disabled_without_another_profile_and_keeps_its_text(m):
    assert ctl(m, "profileCopy").disabled is True
    make(m, "Raiding")
    assert ctl(m, "profileCopy").disabled is False
    assert str(ctl(m, "profileCopy").calls.OverrideText[1]) == "Copy from..."


def test_the_copy_button_explains_itself_and_why_it_is_disabled(m):
    copy = ctl(m, "profileCopy")
    assert copy.calls.SetMotionScriptsWhileDisabled is not None
    m.stub.hover(copy)
    assert str(m.stub.tooltip.text) == COPY_TIP_OFF
    make(m, "Raiding")
    m.stub.hover(copy)
    assert str(m.stub.tooltip.text) == COPY_TIP_ON


def test_a_percent_in_either_name_of_the_copy_confirmation_is_harmless(m):
    make(m, "50% off", "100%s")
    dd = ctl(m, "profileCopy")
    dd.GenerateMenu(dd)
    lua_list(dd.menuRoot.buttons)[0].onClick()
    d = dialog(m)
    assert d.formattedText.startswith('Overwrite profile "100%s" with a copy of "')
    assert "50%" not in d.info.text and "100%s" not in d.info.text


def test_the_copy_menu_lists_the_other_profiles_as_plain_buttons(m):
    make(m, "Raiding", "Questing")
    assert copy_menu(m) == ["Default", "Raiding"]  # not the current one (Questing)
    dd = ctl(m, "profileCopy")
    assert len(lua_list(dd.menuRoot.entries)) == 0  # no radios


def test_picking_a_source_asks_first_and_only_copy_changes_anything(m):
    make(m, "Raiding")
    m.ns.db.cap = 11
    default_cap = m.G.XPOrbsDB.profiles.Default.cap
    dd = ctl(m, "profileCopy")
    dd.GenerateMenu(dd)
    lua_list(dd.menuRoot.buttons)[0].onClick()
    d = dialog(m)
    assert last_popup(m) == "XPORBS_PROFILE_COPY"
    assert (d.text_arg1, d.text_arg2) == ("Raiding", "Default")  # what it overwrites, then the source
    assert (
        d.info.text
        == 'Overwrite profile "%s" with a copy of "%s"? Characters sharing it change too.'
    )
    assert (
        d.formattedText
        == 'Overwrite profile "Raiding" with a copy of "Default"? Characters sharing it change too.'
    )
    assert (d.info.button1, d.info.button2) == ("Copy", "Cancel")
    assert m.ns.db.cap == 11  # nothing yet
    m.stub.popupAccept(d)
    assert m.ns.db.cap == default_cap and P(m).Current() == "Raiding"


def test_a_copy_does_nothing_when_the_current_profile_changed_meanwhile(m):
    make(m, "Raiding", "Questing")
    dd = ctl(m, "profileCopy")
    dd.GenerateMenu(dd)
    lua_list(dd.menuRoot.buttons)[0].onClick()
    d = dialog(m)
    m.ns.db.cap = 11
    P(m).Switch("Default")
    m.stub.popupAccept(d)
    assert P(m).Current() == "Default"
    assert (
        m.G.XPOrbsDB.profiles.Questing.cap == 11  # Questing was current: it is untouched by the stale copy
        and m.G.XPOrbsDB.profiles.Raiding.cap == 40
        and m.G.XPOrbsDB.profiles.Default.cap == 40
    )
    assert any("changed" in line for line in chat(m))


def test_a_copy_does_nothing_when_the_source_is_gone(m):
    make(m, "Raiding", "Questing")
    P(m).Switch("Questing")
    dd = ctl(m, "profileCopy")
    dd.GenerateMenu(dd)
    entry = [e for e in lua_list(dd.menuRoot.buttons) if str(e.text) == "Raiding"][0]
    entry.onClick()
    d = dialog(m)
    P(m).Delete("Raiding")
    m.ns.db.cap = 12
    m.stub.popupAccept(d)
    assert m.ns.db.cap == 12 and any(
        "no longer" in line or "no such" in line for line in chat(m)
    )


# ---------------------------------------------------------------- Delete


def test_delete_is_disabled_on_default_and_the_tooltip_still_shows(m):
    delete = ctl(m, "profileDelete")
    assert delete.disabled is True
    assert delete.calls.SetMotionScriptsWhileDisabled is not None
    m.stub.hover(delete)
    assert str(m.stub.tooltip.text) == DEFAULT_TIP
    make(m, "Raiding")
    assert ctl(m, "profileDelete").disabled is False


def test_delete_asks_first_then_removes_the_current_profile(m):
    make(m, "Raiding")
    m.stub.click(ctl(m, "profileDelete"))
    d = dialog(m)
    assert last_popup(m) == "XPORBS_PROFILE_DELETE" and d.text_arg1 == "Raiding"
    assert (
        d.info.text
        == 'Delete the profile "%s"? Characters using it go back to Default.'
    )
    assert (d.info.button1, d.info.button2) == ("Delete", "Cancel")
    assert "Raiding" in names(m)  # nothing yet
    m.stub.popupAccept(d)
    assert names(m) == ["Default"] and P(m).Current() == "Default"
    assert ctl(m, "profileDelete").disabled is True  # repainted
    assert menu(m) == [("Default", True)]


def test_delete_does_nothing_when_the_profile_changed_or_is_gone(m):
    make(m, "Raiding", "Questing")
    m.stub.click(ctl(m, "profileDelete"))  # Questing is current
    d = dialog(m)
    P(m).Switch("Raiding")
    m.stub.popupAccept(d)
    assert names(m) == ["Default", "Questing", "Raiding"] and any(
        "changed" in line for line in chat(m)
    )
    m.stub.click(ctl(m, "profileDelete"))
    d = dialog(m)
    m.lua.eval("function(ns) ns.Profiles.Delete('Raiding') end")(m.ns)
    m.stub.popupAccept(
        d
    )  # Raiding is already gone and Default is current: nothing to do, nothing thrown
    assert names(m) == ["Default", "Questing"]


# ---------------------------------------------------------------- popups that can't be shown, fallbacks


def test_a_popup_that_cannot_be_shown_says_so(m):
    m.G.StaticPopup_Show = None
    m.stub.click(ctl(m, "profileNew"))
    assert any("couldn't" in line for line in chat(m))
    make(m, "Raiding")
    m.stub.click(ctl(m, "profileDelete"))
    assert sum("couldn't" in line for line in chat(m)) == 2


def test_without_a_dropdown_template_a_button_cycles_through_the_profiles_and_copy_is_hidden(
    env,
):
    from test_m5 import build as build_panel

    def no_dropdowns(e):
        e.ns.stub.missingTemplates = e.lua.table_from(
            {
                "XPOrbsDropdownWithSteppersTemplate": True,
                "WowStyle1DropdownTemplate": True,
                "WowStyle2DropdownTemplate": True,
            }
        )

    m = build_panel(env, pre=no_dropdowns)
    show(m)
    btn = ctl(m, "profile")
    assert str(btn.text) == "Default" and ctl(m, "profileCopy") is None
    make(m, "Raiding")
    assert str(ctl(m, "profile").text) == "Raiding"
    m.stub.click(btn)
    assert P(m).Current() == "Default"
    m.stub.click(btn)
    assert P(m).Current() == "Raiding"
    assert str(btn.text) == "Raiding"
    m.stub.hover(btn)
    assert str(m.stub.tooltip.text) == "Raiding"


# ---------------------------------------------------------------- the footer button and the panel refresh


def test_the_footer_button_is_reset_this_profile_in_the_same_place(m):
    b = buttons(m)
    assert "Reset all to default" not in b and "Reset this profile" in b
    btn = b["Reset this profile"]
    assert (btn.width, btn.height) == (160, 22)
    assert (
        btn.points[1][1] == "BOTTOMLEFT"
        and btn.points[1][4] == 16 + 552 - 160
        and btn.points[1][5] == 11
    )


def test_opening_the_panel_repaints_the_profile_row(m):
    make(m, "Raiding")
    m.G.XPOrbsDB.profiles.Zeta = m.lua.table_from({"cap": 9})
    show(m)
    assert [n for n, _ in menu(m)] == ["Default", "Raiding", "Zeta"]


# ---------------------------------------------------------------- Reset this profile


def test_the_reset_confirmation_names_the_profile_it_resets(m):
    make(m, "100% sure")
    m.ns.db.cap = 12
    m.stub.click(buttons(m)["Reset this profile"])
    d = dialog(m)
    assert last_popup(m) == "XPORBS_RESET_ALL" and d.text_arg1 == "100% sure"
    assert "%s" in d.info.text and "100%" not in d.info.text
    assert d.formattedText == (
        'Reset every XP Orbs setting in the profile "100% sure" to default? Characters sharing it change too.'
    )
    m.stub.popupAccept(d)
    assert m.ns.db.cap == 40 and P(m).Current() == "100% sure"


def test_a_reset_does_nothing_when_the_profile_changed_before_it_was_confirmed(m):
    make(m, "Raiding")
    m.ns.db.cap = 12
    m.stub.click(buttons(m)["Reset this profile"])
    d = dialog(m)
    P(m).Switch("Default")
    m.ns.db.cap = 33
    m.stub.popupAccept(d)
    assert m.ns.db.cap == 33 and m.G.XPOrbsDB.profiles.Raiding.cap == 12
    assert any("changed" in line for line in chat(m))
