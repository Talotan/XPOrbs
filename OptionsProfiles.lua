-- SPDX-License-Identifier: GPL-3.0-or-later
local _, ns = ...

-- The profile picker at the top of the General tab (kit.profileRows, called by OptionsPages.lua): a "Profile" dropdown
-- and, under it, New / Copy from... / Delete. The data layer is Profiles.lua (ns.Profiles); every operation prints its
-- reason when it fails, and every change repaints the rows through the panel's refreshers. Profile names reach the
-- popups only as text_arg1 / data, never inside the dialog text (a name may contain a %).

local kit = ns.OptionsKit
local Options = ns.Options
local refreshers = kit.refreshers
local newRow, label, newDropdown, button = kit.newRow, kit.label, kit.newDropdown, kit.button
local showTip, showTip2, hideTip, enable = kit.showTip, kit.showTip2, kit.hideTip, kit.enable
local LABEL_X, CTRL_X = kit.LABEL_X, kit.CTRL_X

local POPUP_NEW, POPUP_COPY, POPUP_DELETE = "XPORBS_PROFILE_NEW", "XPORBS_PROFILE_COPY", "XPORBS_PROFILE_DELETE"
local NAME_MAX = 32
local SHOWN_MAX = 18 -- characters of a profile name the dropdown button shows (the menu keeps the whole name)
local TIP = "Characters using the same profile share its settings. Each character remembers its choice; new "
    .. "characters start on Default. The minimap button, zoom calibration and debug log are the same in every profile."
local DEFAULT_TIP = "The Default profile can't be deleted."
local COPY_TEXT = "Copy from..."
local COPY_TIP = "Replace this profile's settings with another's."
local COPY_TIP_NONE = "No other profiles yet. Use New to make one."
local NEW_TEXT = "New profile (a copy of the current one):"
local CAPTION_DEFAULT = "Shared by every character using Default."
local CAPTION_OWN = "Settings below are saved in this profile."
local ERROR_COLOUR = "|cffff2020"
-- the button row: three controls, 4 px apart, from the control column to inside the rule's right edge
local GAP, NEW_W, COPY_W, DELETE_W = 4, 66, 118, 66
-- rows (px): the dropdown row, the button row under it, the caption under that; the rule closes the group 4 px lower
local ROW_H, BUTTON_ROW_DY, BUTTON_ROW_H, CAPTION_H, RULE_GAP = 28, 32, 26, 20, 4
local CAPTION_GREY = 0.70

local function profiles()
    return ns.Profiles
end

local function say(reason)
    ns.Print("profile: " .. tostring(reason))
end

-- Runs a profile operation and reports a failure; true when it worked.
local function report(ok, reason)
    if not ok then
        say(reason)
    end
    return ok
end

local function exists(name)
    for _, existing in ipairs(profiles().List()) do
        if existing == name then
            return true
        end
    end
    return false
end

-- At most SHOWN_MAX characters (UTF-8 aware), the cut one ending in "...".
local function shortName(name)
    local chars = {}
    for ch in string.gmatch(name, "[%z\1-\127\194-\244][\128-\191]*") do
        chars[#chars + 1] = ch
    end
    if #chars <= SHOWN_MAX then
        return name
    end
    return table.concat(chars, "", 1, SHOWN_MAX - 3) .. "..."
end

-- This client's edit box of a StaticPopup (12.x: GetEditBox(); older ones kept a field).
local function editBoxOf(dialog)
    return dialog.GetEditBox and dialog:GetEditBox() or dialog.EditBox or dialog.editBox
end

local function showPopup(which, arg1, arg2, data)
    if StaticPopup_Show and type(StaticPopupDialogs) == "table" and StaticPopupDialogs[which] then
        local ok, shown = pcall(StaticPopup_Show, which, arg1, arg2, data)
        if ok and shown then
            return true
        end
    end
    ns.Print("couldn't show the profile dialog")
    return false
end

-- "a profile with that name already exists" -> "A profile with that name already exists."
local function sentence(reason)
    reason = tostring(reason)
    reason = string.upper(string.sub(reason, 1, 1)) .. string.sub(reason, 2)
    if string.sub(reason, -1) ~= "." then
        reason = reason .. "."
    end
    return reason
end

-- Sets (never appends) the New popup's text line: the plain question, plus the reason in red when there is one.
local function showDialogError(dialog, reason)
    pcall(function()
        local line = dialog.GetTextFontString and dialog:GetTextFontString() or dialog.Text or dialog.text
        if not (line and line.SetText) then
            return
        end
        local text = NEW_TEXT
        if reason then
            text = text .. "\n" .. ERROR_COLOUR .. sentence(reason) .. "|r"
        end
        line:SetText(text)
        if StaticPopup_Resize then
            StaticPopup_Resize(dialog, POPUP_NEW)
        end
    end)
end

-- Create (button or Enter): true keeps the popup open (the name was refused; the reason is in chat and in the dialog).
local function tryCreate(dialog)
    local box = editBoxOf(dialog)
    local ok, reason = profiles().New(box and box:GetText() or "")
    if ok then
        return false
    end
    say(reason)
    showDialogError(dialog, reason)
    return true
end

local function registerPopups()
    if type(StaticPopupDialogs) ~= "table" then
        return false
    end
    StaticPopupDialogs[POPUP_NEW] = {
        text = NEW_TEXT,
        button1 = "Create",
        button2 = "Cancel",
        hasEditBox = 1,
        maxLetters = NAME_MAX,
        editBoxWidth = 240,
        OnShow = function(self)
            showDialogError(self, nil) -- a dialog shown again never keeps an old error
            local box = editBoxOf(self)
            if not box then
                return
            end
            -- the character's own key as a starting point, unless a profile of that name exists already
            local key = ns.CharacterKey and ns.CharacterKey()
            local text = ""
            if key then
                local taken = string.lower(key)
                text = key
                for _, existing in ipairs(profiles().List()) do
                    if string.lower(existing) == taken then
                        text = ""
                    end
                end
            end
            box:SetText(text)
            box:HighlightText()
        end,
        OnAccept = function(self)
            return tryCreate(self)
        end,
        EditBoxOnEnterPressed = function(editBox)
            local dialog = editBox:GetParent()
            if not tryCreate(dialog) then
                pcall(dialog.Hide, dialog)
            end
        end,
        EditBoxOnEscapePressed = function(editBox)
            local dialog = editBox:GetParent()
            pcall(dialog.Hide, dialog)
        end,
        timeout = 0,
        whileDead = true,
        hideOnEscape = true,
        preferredIndex = 3,
    }
    StaticPopupDialogs[POPUP_COPY] = {
        text = 'Overwrite profile "%s" with a copy of "%s"? Characters sharing it change too.',
        button1 = "Copy",
        button2 = "Cancel",
        OnAccept = function(self, data)
            data = data or self.data
            if type(data) ~= "table" then
                return
            end
            if profiles().Current() ~= data.current then
                say("the current profile changed, so nothing was copied")
            elseif not exists(data.source) then
                say("the profile to copy from no longer exists")
            else
                report(profiles().CopyFrom(data.source))
            end
        end,
        timeout = 0,
        whileDead = true,
        hideOnEscape = true,
        preferredIndex = 3,
    }
    StaticPopupDialogs[POPUP_DELETE] = {
        text = 'Delete the profile "%s"? Characters using it go back to Default.',
        button1 = "Delete",
        button2 = "Cancel",
        OnAccept = function(self, data)
            data = data or self.data
            if type(data) ~= "table" then
                return
            end
            if profiles().Current() ~= data.target then
                say("the current profile changed, so nothing was deleted")
            elseif not exists(data.target) then
                say("that profile no longer exists")
            else
                report(profiles().Delete(data.target))
            end
        end,
        timeout = 0,
        whileDead = true,
        hideOnEscape = true,
        preferredIndex = 3,
    }
    return true
end

local function switchTo(name)
    report(profiles().Switch(name))
    Options:Refresh()
end

-- The "Profile" row: a dropdown of every profile (radios), or - on a client with no dropdown template - a button that
-- shows the current profile and cycles through them. Returns the control and whether it is a real dropdown.
local function profileControl(row)
    local dropdown = newDropdown(row, function(_, root)
        for _, name in ipairs(profiles().List()) do
            root:CreateRadio(name, function()
                return profiles().Current() == name
            end, function()
                switchTo(name)
            end)
        end
    end)
    if dropdown then
        local setHandler = dropdown.HookScript or dropdown.SetScript
        pcall(setHandler, dropdown, "OnEnter", function(self)
            showTip2(self, profiles().Current(), TIP)
        end)
        pcall(setHandler, dropdown, "OnLeave", hideTip)
        refreshers[#refreshers + 1] = function()
            if dropdown.GenerateMenu then
                dropdown:GenerateMenu()
            end
            if dropdown.OverrideText then
                pcall(dropdown.OverrideText, dropdown, shortName(profiles().Current()))
            end
        end
        return dropdown, true
    end
    local btn
    btn = button(row, shortName(profiles().Current()), CTRL_X, kit.DROPDOWN_SIZE.W, function()
        local list, current = profiles().List(), profiles().Current()
        for i, name in ipairs(list) do
            if name == current then
                switchTo(list[i % #list + 1])
                return
            end
        end
    end)
    btn:SetScript("OnEnter", function(self)
        showTip2(self, profiles().Current(), TIP)
    end)
    btn:SetScript("OnLeave", hideTip)
    refreshers[#refreshers + 1] = function()
        btn:SetText(shortName(profiles().Current()))
    end
    return btn, false
end

-- "Copy from...": a menu button listing every other profile; nil when this client has no dropdown template.
local function copyMenu(row, x)
    local made, dropdown = pcall(CreateFrame, "DropdownButton", nil, row, "WowStyle1DropdownTemplate")
    if not (made and dropdown) then
        return nil
    end
    dropdown:SetPoint("LEFT", row, "LEFT", x, 0)
    dropdown:SetSize(COPY_W, 22)
    local setup = pcall(dropdown.SetupMenu, dropdown, function(_, root)
        local current = profiles().Current()
        for _, name in ipairs(profiles().List()) do
            if name ~= current then
                root:CreateButton(name, function()
                    showPopup(POPUP_COPY, current, name, { source = name, current = current })
                end)
            end
        end
    end)
    if not setup then
        pcall(dropdown.Hide, dropdown)
        return nil
    end
    local function keepText()
        if dropdown.SetDefaultText then
            pcall(dropdown.SetDefaultText, dropdown, COPY_TEXT)
        end
        if dropdown.OverrideText then
            pcall(dropdown.OverrideText, dropdown, COPY_TEXT)
        end
    end
    keepText()
    if dropdown.SetMotionScriptsWhileDisabled then
        pcall(dropdown.SetMotionScriptsWhileDisabled, dropdown, true) -- the "why" tooltip shows while disabled
    end
    local setHandler = dropdown.HookScript or dropdown.SetScript
    pcall(setHandler, dropdown, "OnEnter", function(self)
        showTip(self, #profiles().List() > 1 and COPY_TIP or COPY_TIP_NONE)
    end)
    pcall(setHandler, dropdown, "OnLeave", hideTip)
    refreshers[#refreshers + 1] = function()
        if dropdown.GenerateMenu then
            dropdown:GenerateMenu()
        end
        keepText()
        enable(dropdown, #profiles().List() > 1)
    end
    return dropdown
end

-- A faint rule across the page at y (the width of the footer rule) that sets a group of rows off; kept in
-- Options.rules.
function kit.rule(y, key)
    local rule = kit.child:CreateTexture(nil, "ARTWORK")
    rule:SetPoint("TOPLEFT", kit.child, "TOPLEFT", kit.HEADER_X, -y)
    rule:SetSize(kit.RULE_W, 1)
    rule:SetColorTexture(1, 1, 1, 0.15)
    Options.rules = Options.rules or {}
    Options.rules[key] = rule
    return rule
end

-- A grey caption row (CAPTION_H tall) at y with its text at x; returns the row and the text.
function kit.caption(y, key, str, x)
    local row = newRow(y, CAPTION_H)
    Options.rows[key] = row
    local text = label(row, str, x)
    text:SetTextColor(CAPTION_GREY, CAPTION_GREY, CAPTION_GREY)
    Options.captions = Options.captions or {}
    Options.captions[key] = text
    return row, text
end

-- Builds the profile rows at y: the dropdown, the buttons, the caption and the rule under them. Returns the y of the
-- first row of the next group (6 px under the rule).
function kit.profileRows(y)
    registerPopups()
    local row = newRow(y, ROW_H)
    Options.rows.profile = row
    label(row, "Profile", LABEL_X)
    local control, isDropdown = profileControl(row)
    Options.controls.profile = control

    local buttonsRow = newRow(y + BUTTON_ROW_DY, BUTTON_ROW_H)
    Options.rows.profileButtons = buttonsRow
    local newButton = button(buttonsRow, "New", CTRL_X, NEW_W, function()
        showPopup(POPUP_NEW)
    end)
    Options.controls.profileNew = newButton
    local copyX = CTRL_X + NEW_W + GAP
    if isDropdown then
        Options.controls.profileCopy = copyMenu(buttonsRow, copyX)
    end
    local deleteButton = button(buttonsRow, "Delete", copyX + COPY_W + GAP, DELETE_W, function()
        local current = profiles().Current()
        if current ~= ns.DEFAULT_PROFILE then
            showPopup(POPUP_DELETE, current, nil, { target = current })
        end
    end)
    if deleteButton.SetMotionScriptsWhileDisabled then
        pcall(deleteButton.SetMotionScriptsWhileDisabled, deleteButton, true) -- the tooltip must show while disabled
    end
    deleteButton:SetScript("OnEnter", function(self)
        if profiles().Current() == ns.DEFAULT_PROFILE then
            showTip(self, DEFAULT_TIP)
        end
    end)
    deleteButton:SetScript("OnLeave", hideTip)
    Options.controls.profileDelete = deleteButton
    local captionY = y + BUTTON_ROW_DY + BUTTON_ROW_H
    local _, caption = kit.caption(captionY, "profileCaption", CAPTION_DEFAULT, CTRL_X)
    refreshers[#refreshers + 1] = function()
        enable(deleteButton, profiles().Current() ~= ns.DEFAULT_PROFILE)
        caption:SetText(profiles().Current() == ns.DEFAULT_PROFILE and CAPTION_DEFAULT or CAPTION_OWN)
    end
    local ruleY = captionY + CAPTION_H + RULE_GAP
    kit.rule(ruleY, "profile")
    return ruleY + 6
end
