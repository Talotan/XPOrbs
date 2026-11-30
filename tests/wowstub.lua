-- Minimal WoW API stub for loading addon files outside the game.
-- Called as a chunk with (ns): installs globals and adds test helpers to ns.stub / ns.fire.
local ns = ...

local stub = { time = 0, xp = 0, xpMax = 1000, chat = {}, frames = {} }
ns.stub = stub

function GetTime()
    return stub.time
end
function UnitXP()
    return stub.xp
end
function UnitXPMax()
    return stub.xpMax
end
-- Profiling / memory APIs (deterministic: every debugprofilestop() call advances the clock by 0.25 ms; the memory
-- functions report 123.4 KB and count their calls).
stub.prof, stub.memUpdates = 0, 0
function debugprofilestop()
    stub.prof = stub.prof + 0.25
    return stub.prof
end
function UpdateAddOnMemoryUsage()
    stub.memUpdates = stub.memUpdates + 1
end
function GetAddOnMemoryUsage()
    return 123.4
end

stub.exh = nil -- rested pool: nil (not rested), a number, or stub.SECRET (stubs_m3); stub.exhError makes the call raise
function GetXPExhaustion()
    if stub.exhError then
        error("GetXPExhaustion unavailable")
    end
    return stub.exh
end

local frameMethods = {}
frameMethods.__index = frameMethods

function frameMethods:RegisterEvent(event)
    self.events[event] = true
end
function frameMethods:RegisterUnitEvent(event)
    return self:RegisterEvent(event) -- the unit filter is not emulated: tests fire the event with the unit token
end
function frameMethods:UnregisterEvent(event)
    self.events[event] = nil
end
function frameMethods:SetScript(name, fn)
    self.scripts[name] = fn
end
function frameMethods:GetScript(name)
    return self.scripts[name]
end
function frameMethods:SetPoint(...)
    self.points[#self.points + 1] = { ... }
end
function frameMethods:ClearAllPoints()
    self.points = {}
end
function frameMethods:SetSize(w, h)
    self.width, self.height = w, h
end
function frameMethods:SetWidth(w)
    self.width = w
end
function frameMethods:GetWidth()
    return self.width
end
function frameMethods:CreateTexture()
    return CreateFrame("Texture")
end
function frameMethods:Show()
    self.shown = true
end
function frameMethods:Hide()
    self.shown = false
end
function frameMethods:IsShown()
    return self.shown
end
function frameMethods:GetCenter()
    return self.cx, self.cy
end
function frameMethods:GetEffectiveScale()
    return self.scale
end

function CreateFrame(kind)
    local f = setmetatable({
        kind = kind,
        events = {},
        scripts = {},
        points = {},
        width = 0,
        height = 0,
        shown = true,
        cx = 0,
        cy = 0,
        scale = 1,
    }, frameMethods)
    stub.frames[#stub.frames + 1] = f
    return f
end

UIParent = CreateFrame("Frame")
issecretvalue = nil

-- The player's identity for the per-character profile key (Core.lua ns.CharacterKey). Configurable per test:
-- stub.playerName / playerSurname (UnitNameUnmodified's two returns), stub.regional (RegionalUniqueNamesEnabled),
-- stub.realm (GetRealmName). Invented names only.
stub.playerName, stub.playerSurname, stub.regional, stub.realm = "Aria", "Stormvale", true, "Testrealm"
function UnitNameUnmodified()
    return stub.playerName, stub.playerSurname
end
function RegionalUniqueNamesEnabled()
    return stub.regional
end
function GetRealmName()
    return stub.realm
end
SlashCmdList = {}
DEFAULT_CHAT_FRAME = {
    AddMessage = function(_, msg)
        stub.chat[#stub.chat + 1] = msg
    end,
}

-- Real Blizzard enUS XP-gain globals (authoritative; shared with the tests). ns.fixtureDir is set by conftest.
do
    local f = assert(io.open(ns.fixtureDir .. "/xpgain_enUS.lua", "r"))
    local src = f:read("*a")
    f:close()
    assert(loadstring(src, "@xpgain_enUS.lua"))()
end

-- Exploration XP system message. NOT from the Ketho dump above: the enUS text is as quoted by JourneyTracker and
-- QuestieTrace (installed addons); Spoken_Places notes the sentence may end with a period. Not confirmed against
-- Blizzard's own GlobalStrings, so the reader under test tolerates a trailing period.
ERR_ZONE_EXPLORED_XP = "Discovered %s: %d experience gained"

-- Dispatch an event to every frame that registered it and has an OnEvent script.
function ns.fire(event, ...)
    for _, f in ipairs(stub.frames) do
        local handler = f.scripts.OnEvent
        if f.events[event] and handler then
            handler(f, event, ...)
        end
    end
end
