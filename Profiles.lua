-- SPDX-License-Identifier: GPL-3.0-or-later
local _, ns = ...

-- Profiles: the operations on XPOrbsDB.profiles (the data layer is in Core.lua: ns.account is the root of XPOrbsDB,
-- ns.db the ACTIVE profile, XPOrbsDB.profileKeys maps a character to a non-Default profile). Every operation returns
-- true, or false plus a short reason for the player. Profile contents are always deep copies: two profiles never share
-- a table.
-- Players paste logs and status reports into public bug reports, so nothing here logs a profile name or the character.

local Profiles = {}
ns.Profiles = Profiles

local DEFAULT = ns.DEFAULT_PROFILE
local NAME_MAX = 32
local REASON_BENCH = "not while a bench run is active"
local REASON_NO_KEY = "this character can't be identified right now, so it can't pick a profile"
local REASON_NO_SUCH = "there is no such profile"

local function deepCopy(value)
    if type(value) ~= "table" then
        return value
    end
    local copy = {}
    for k, v in pairs(value) do
        copy[k] = deepCopy(v)
    end
    return copy
end

local function ready()
    if not ns.account then
        ns:InitDB()
    end
    return ns.account
end

-- dev/Bench.lua swaps the settings for a preset while it runs and restores them afterwards: nothing may change the
-- profiles meanwhile. (The bench is absent from release builds.)
local function benchRunning()
    local bench = ns.Bench
    return bench ~= nil and bench.IsRunning ~= nil and bench.IsRunning() == true
end

-- What changed when the active profile's contents (or which profile is active) did: the orb layer, the options panel,
-- the setup window. Everything else (Orbs, Shapes, Sound, Target, Anchor, the previews) reads ns.db afresh on use, and
-- the options panel's refresh also re-syncs the orb preview. Every module is optional.
local function apply()
    if ns.Orbs and ns.Orbs.ApplyStrata then
        pcall(ns.Orbs.ApplyStrata)
    end
    if ns.Setup and ns.Setup.Refresh then
        pcall(ns.Setup.Refresh, ns.Setup)
    end
    if ns.Options and ns.Options.Refresh then
        pcall(ns.Options.Refresh, ns.Options)
    end
end

-- Remembers that this character uses `name`; Default needs no entry.
local function remember(key, name)
    ns.account.profileKeys[key] = name ~= DEFAULT and name or nil
end

-- The trimmed name, or nil plus the reason it can't be used.
local function checkName(name)
    if type(name) ~= "string" then
        return nil, "enter a profile name"
    end
    name = string.match(name, "^%s*(.-)%s*$")
    if name == "" then
        return nil, "enter a profile name"
    end
    local length = #name
    if strlenutf8 then
        local ok, n = pcall(strlenutf8, name)
        if ok and type(n) == "number" then
            length = n
        end
    end
    if length > NAME_MAX then
        return nil, "a profile name can be up to " .. NAME_MAX .. " characters"
    end
    if string.find(name, "|", 1, true) then
        return nil, "a profile name can't contain |"
    end
    local lower = string.lower(name)
    for existing in pairs(ns.account.profiles) do
        if string.lower(existing) == lower then
            return nil, "a profile with that name already exists"
        end
    end
    return name
end

-- The active profile's name.
function Profiles.Current()
    ready()
    return ns.activeProfile or DEFAULT
end

-- A profile table is rewritten IN PLACE by Reset and CopyFrom, so a holder of the table (the colour picker) can't tell
-- by identity that its contents changed. Each rewrite bumps the table's epoch instead; weak keys let dropped tables go.
local epochs = setmetatable({}, { __mode = "k" })

-- How many times `profileTable` has been reset or overwritten (0 when never).
function Profiles.Epoch(profileTable)
    return epochs[profileTable] or 0
end

local function bumpEpoch(profileTable)
    epochs[profileTable] = (epochs[profileTable] or 0) + 1
end

-- Picks this character's profile again, for when the character wasn't identifiable (or only by its first name) at load
-- time. Never changes profileKeys. Returns true when the active profile changed.
function Profiles.Resolve()
    local account = ready()
    if benchRunning() then
        return false
    end
    local key = ns.CharacterKey()
    if not key then
        return false
    end
    local pick = account.profileKeys[key]
    local wanted = DEFAULT
    if type(pick) == "string" and account.profiles[pick] ~= nil then
        wanted = pick
    end
    if wanted == Profiles.Current() then
        return false
    end
    ns.ActivateProfile(wanted)
    ns:Log("PROFILE resolve")
    apply()
    return true
end

-- Every profile name: Default first, then the rest sorted (ignoring case).
function Profiles.List()
    local names = {}
    for name in pairs(ready().profiles) do
        if name ~= DEFAULT then
            names[#names + 1] = name
        end
    end
    table.sort(names, function(a, b)
        local la, lb = string.lower(a), string.lower(b)
        if la ~= lb then
            return la < lb
        end
        return a < b
    end)
    table.insert(names, 1, DEFAULT)
    return names
end

-- This character uses the existing profile `name` from now on.
function Profiles.Switch(name)
    local account = ready()
    if benchRunning() then
        return false, REASON_BENCH
    end
    if type(name) ~= "string" or account.profiles[name] == nil then
        return false, REASON_NO_SUCH
    end
    if name == Profiles.Current() then
        return true
    end
    local key = ns.CharacterKey()
    if not key then
        return false, REASON_NO_KEY
    end
    remember(key, name)
    ns.ActivateProfile(name)
    ns:Log("PROFILE switch")
    apply()
    return true
end

-- A new profile named `name`: a copy of the current one, which this character then uses.
function Profiles.New(name)
    local account = ready()
    if benchRunning() then
        return false, REASON_BENCH
    end
    local key = ns.CharacterKey()
    if not key then
        return false, REASON_NO_KEY
    end
    local clean, reason = checkName(name)
    if not clean then
        return false, reason
    end
    account.profiles[clean] = deepCopy(ns.db)
    remember(key, clean)
    ns.ActivateProfile(clean)
    ns:Log("PROFILE new")
    apply()
    return true
end

-- The current profile becomes a deep copy of `source` (the same table, so everything holding it stays valid).
function Profiles.CopyFrom(source)
    local account = ready()
    if benchRunning() then
        return false, REASON_BENCH
    end
    if type(source) ~= "string" or account.profiles[source] == nil then
        return false, REASON_NO_SUCH
    end
    if source == Profiles.Current() then
        return false, "that is the profile in use"
    end
    local current, from = ns.db, account.profiles[source]
    for k in pairs(current) do
        current[k] = nil
    end
    for k, v in pairs(from) do
        current[k] = deepCopy(v)
    end
    bumpEpoch(current)
    ns.ActivateProfile(ns.activeProfile) -- fill and sanitise it like a load does
    ns:Log("PROFILE copy")
    apply()
    return true
end

-- Deletes a profile (never Default). Every character that used it goes back to Default.
function Profiles.Delete(name)
    local account = ready()
    if benchRunning() then
        return false, REASON_BENCH
    end
    if name == DEFAULT then
        return false, "the Default profile can't be deleted"
    end
    if type(name) ~= "string" or account.profiles[name] == nil then
        return false, REASON_NO_SUCH
    end
    for key, pick in pairs(account.profileKeys) do
        if pick == name then
            account.profileKeys[key] = nil
        end
    end
    local wasCurrent = name == Profiles.Current()
    account.profiles[name] = nil
    ns:Log("PROFILE delete")
    if wasCurrent then
        ns.ActivateProfile(DEFAULT)
        apply()
    end
    return true
end

-- The current profile back to its defaults, in place. Nothing else is touched.
function Profiles.Reset()
    ready()
    if benchRunning() then
        return false, REASON_BENCH
    end
    for k in pairs(ns.db) do
        ns.db[k] = nil
    end
    bumpEpoch(ns.db)
    ns.ActivateProfile(ns.activeProfile) -- fills the defaults
    ns:Log("PROFILE reset")
    apply()
    return true
end
