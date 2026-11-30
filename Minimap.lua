-- SPDX-License-Identifier: GPL-3.0-or-later
local ADDON, ns = ...

-- Minimap button (LibDataBroker + LibDBIcon, bundled in Libs/) and the Addon Compartment entry (declared in the .toc).
-- Every library call is wrapped in pcall: if a library is missing or errors, the button is simply unavailable and the
-- rest of the addon, including the compartment entry, keeps working.

local Btn = {}
ns.Minimap = Btn

local NAME = "XPOrbs"
local ICON = "Interface\\AddOns\\XPOrbs\\media\\icon"
local ICON_OFF = "Interface\\AddOns\\XPOrbs\\media\\icon-off" -- the same art in grey, shown while orbs are off
local GREY = 0.7

local ldb, ldbi -- LibDataBroker and LibDBIcon, when they loaded
local dataObject
local registered = false
Btn.err = nil

local function settings()
    if not ns.db then
        ns:InitDB()
    end
    return ns.db
end

-- the minimap button is an account setting: the same whichever profile is active
local function account()
    if not ns.account then
        ns:InitDB()
    end
    return ns.account
end

local function fail(msg)
    if Btn.err then
        return -- logged once
    end
    Btn.err = tostring(msg)
    ns:Log("MINIMAP_ERR %s", Btn.err)
end

local function stateText()
    return settings().enabled and "orbs on" or "orbs off"
end

-- Points the button at the coloured icon while orbs are on and the grey one while they are off. LibDBIcon re-applies
-- dataObject.icon itself when it changes, so only the attribute is written (and only when it differs). Safe to call at
-- any time: it does nothing until the button is registered, and when a library is missing. It is called wherever
-- enabled or the active profile can change: the right-click, register(), ns.ActivateProfile (every profile operation
-- and reset goes through it) and the options kit's changed() (every checkbox, reset button and Refresh).
function Btn.RefreshIcon()
    if not (registered and dataObject) then
        return
    end
    local want = settings().enabled and ICON or ICON_OFF
    if dataObject.icon ~= want then
        local ok, err = pcall(function()
            dataObject.icon = want
        end)
        if not ok then
            fail(err)
        end
    end
end

-- True when the Settings window is open on our own category; closing it lives in Options.lua (the picker uses both).
local function optionsOpen()
    return ns.Options ~= nil and ns.Options.IsPanelOpen() == true
end

local function closeOptions()
    if ns.Options then
        ns.Options.ClosePanel()
    end
end

local function shiftHeld()
    return IsShiftKeyDown ~= nil and IsShiftKeyDown() and true or false
end

local function refreshOpenOptions()
    local panel = ns.Options and ns.Options.panel
    if panel and panel:IsShown() then
        ns.Options:Refresh()
    end
end

-- Left-click (or anything but right-click): toggle the settings panel. Right-click: orbs on/off. Shift + right-click:
-- hide this button (the same as /xporbs minimap off) and say how to bring it back.
local function click(button)
    if button == "RightButton" and shiftHeld() then
        Btn.SetShown(false)
        refreshOpenOptions()
        ns.Print("minimap button hidden. Bring it back with /xporbs minimap on, or tick \"Show minimap button\" in "
            .. "the General options.")
    elseif button == "RightButton" then
        local saved = settings()
        saved.enabled = not saved.enabled
        Btn.RefreshIcon()
        ns.Print(stateText())
        refreshOpenOptions()
    elseif optionsOpen() then
        closeOptions()
    else
        ns.commands.options() -- also switches over when the window is open on another addon's category
    end
end

local function fillTooltip(tt)
    tt:SetText("XP Orbs", 1, 1, 1)
    tt:AddLine(stateText())
    tt:AddLine("Left-click: options", GREY, GREY, GREY)
    tt:AddLine("Right-click: turn orbs on/off", GREY, GREY, GREY)
    tt:AddLine("Shift + right-click: hide this button", GREY, GREY, GREY)
end

-- Applies db.minimap.hide to the button (a no-op when LibDBIcon isn't registered).
local function applyVisibility()
    if not (registered and ldbi) then
        return
    end
    local hidden = account().minimap.hide
    local ok, err = pcall(hidden and ldbi.Hide or ldbi.Show, ldbi, NAME)
    if not ok then
        fail(err)
    end
end

-- Show or hide the button (saved in db.minimap.hide).
function Btn.SetShown(shown)
    account().minimap.hide = not shown
    applyVisibility()
end

-- Lets LibDBIcon re-read position and visibility from the saved table (/xporbs reset no longer touches it: the minimap
-- button is an account setting; kept for callers that change the table in place).
function Btn.Reapply()
    if registered and ldbi and ldbi.Refresh then
        local ok, err = pcall(ldbi.Refresh, ldbi, NAME, account().minimap)
        if not ok then
            fail(err)
        end
    end
    applyVisibility()
end

function ns.commands.minimap(arg)
    if arg == "on" or arg == "off" then
        Btn.SetShown(arg == "on")
        if ns.Options and ns.Options.panel and ns.Options.panel:IsShown() then
            ns.Options:Refresh()
        end
    elseif arg ~= "" then
        ns.Print("usage: /xporbs minimap on|off")
        return
    end
    local note = Btn.err and (" (button unavailable: " .. Btn.err .. ")") or ""
    ns.Print("minimap button " .. (account().minimap.hide and "hidden" or "shown") .. note)
end

local function register()
    local saved = account()
    local ok, err = pcall(function()
        if type(LibStub) ~= "function" and type(LibStub) ~= "table" then
            error("LibStub is missing", 0)
        end
        ldb = LibStub("LibDataBroker-1.1", true)
        if not ldb then
            error("LibDataBroker-1.1 is missing", 0)
        end
        ldbi = LibStub("LibDBIcon-1.0", true)
        if not ldbi then
            error("LibDBIcon-1.0 is missing", 0)
        end
        dataObject = ldb:NewDataObject(NAME, {
            type = "launcher",
            icon = ICON,
            label = "XP Orbs",
            text = "XP Orbs",
            OnClick = function(_, button)
                click(button)
            end,
            OnTooltipShow = fillTooltip,
        })
        if not dataObject then
            error("LibDataBroker refused the data object", 0)
        end
        ldbi:Register(NAME, dataObject, saved.minimap)
        registered = true
        Btn.RefreshIcon() -- the saved state: a character that logs in with orbs off gets the grey icon
    end)
    if not ok then
        ldbi = nil
        fail(err)
    end
end

Btn.dataObject = function()
    return dataObject
end

local frame = CreateFrame("Frame")
frame:RegisterEvent("ADDON_LOADED")
frame:SetScript("OnEvent", function(_, event, name)
    if event == "ADDON_LOADED" and name == ADDON then
        register()
    end
end)

-- Addon Compartment (the entry in the minimap's addon list), wired from the .toc. These need no library.
function XPOrbs_OnAddonCompartmentClick(_, buttonName)
    click(buttonName)
end

function XPOrbs_OnAddonCompartmentEnter(_, menuButtonFrame)
    GameTooltip:SetOwner(menuButtonFrame, "ANCHOR_LEFT")
    fillTooltip(GameTooltip)
    GameTooltip:Show()
end

function XPOrbs_OnAddonCompartmentLeave()
    GameTooltip:Hide()
end

table.insert(ns.statusProviders, function()
    if Btn.err then
        return "minimap button: unavailable (" .. Btn.err .. ")"
    end
    return "minimap button: " .. (account().minimap.hide and "hidden" or "shown")
end)
