-- SPDX-License-Identifier: GPL-3.0-or-later
local _, ns = ...

-- The "Show Target Anchor" orb (the Arrival tab's button): one idle Starlight orb parked where orbs would land right
-- now, so the XP bar frame, shape and the landing offsets can be judged by eye. Own frame above the Settings window, no
-- flight, no pulse, full alpha; the sparkle spins like the options preview's. The landing point is re-read ten times a
-- second, so dragging an offset slider, changing the target shape or picking another frame moves it live. It stays
-- until the button toggles it off or the options panel hides, and the picker hides it while it runs
-- (Options.PickXPBar).

local Anchor = {}
ns.Anchor = Anchor

local TWO_PI = math.pi * 2
local READ_STEP = 0.1 -- seconds between re-reads of the landing point and the look (the sparkle turns every frame)
local FALLBACK_SIZE = 14 -- only if the defaults table is somehow unreadable

local frame, under, body, spark
local shown = false
local spotShown = nil -- whether the three textures are showing (nil: not drawn yet)
local readElapsed, spin, spinStart = 0, 0, 0
local lastRed, lastGreen, lastBlue
local errSeen = false

-- The Options button's label follows the anchor however it ends (button, panel hide, the picker).
local function notify()
    local Options = ns.Options
    if Options and Options.SyncAnchorButton then
        pcall(Options.SyncAnchorButton)
    end
end

local function orbSize()
    local size = ns.GetShapeLook("starlight", "size")
    if type(size) ~= "number" then
        size = ns.defaults.shapeLook.starlight.size
    end
    return type(size) == "number" and size or FALLBACK_SIZE
end

-- Centres one texture on the screen point (x, y), in UIParent px from the bottom-left (what Target:GetDestination
-- returns; the orbs' own overlay is the same space).
local function put(tex, x, y, size, alpha)
    tex:ClearAllPoints()
    tex:SetPoint("CENTER", frame, "BOTTOMLEFT", x, y)
    tex:SetSize(size, size)
    tex:SetAlpha(alpha)
end

local function setTexturesShown(on)
    if spotShown == on then
        return
    end
    spotShown = on
    for _, tex in ipairs({ under, body, spark }) do
        if on then
            tex:Show()
        else
            tex:Hide()
        end
    end
end

-- Where a burst would aim, asked the way a burst asks (Orbs.lua): once for the portrait decision, then the destination.
-- Re-reads the colour too, and sets the textures up again when it changed (class colour toggled, swatch dragged).
local function read()
    local db = ns.db
    local Target = ns.Target
    local portrait = Target:PortraitMode() == true
    local centre = portrait or db.glowShape == "round"
    local x, y = Target:GetDestination(centre, portrait)
    if type(x) ~= "number" or type(y) ~= "number" then
        setTexturesShown(false)
        return
    end
    local red, green, blue = ns.Orbs.NormalRGB(db)
    if red ~= lastRed or green ~= lastGreen or blue ~= lastBlue then
        lastRed, lastGreen, lastBlue = red, green, blue
        ns.OrbShapes.host.starlightSetup(under, body, spark, red, green, blue)
    end
    local k = ns.OrbShapes.k
    local size = orbSize()
    local bodySize = size * k.glow
    put(under, x, y, bodySize * k.underSize, k.underAlpha)
    put(body, x, y, bodySize, 1)
    put(spark, x, y, size * k.sparkle, k.sparkleAlpha)
    setTexturesShown(true)
end

local function guarded(fn, ...)
    local ok, err = pcall(fn, ...)
    if not ok and not errSeen then
        errSeen = true
        ns:Log("ANCHOR_ERR %s", string.sub(tostring(err), 1, 120))
    end
    return ok
end

local function onUpdate(_, dt)
    dt = type(dt) == "number" and dt or 0
    readElapsed = readElapsed + dt
    if readElapsed >= READ_STEP then
        readElapsed = 0
        guarded(read)
    end
    if spotShown then
        spin = spin + dt
        pcall(spark.SetRotation, spark, spinStart + TWO_PI * spin)
    end
end

local function build()
    local f = CreateFrame("Frame", nil, UIParent)
    f:Hide() -- a half-built frame must never be left showing
    f:SetFrameStrata("FULLSCREEN_DIALOG") -- above the Settings window
    f:EnableMouse(false)
    f:SetAllPoints(UIParent)
    local underTex = f:CreateTexture(nil, "ARTWORK")
    local bodyTex = f:CreateTexture(nil, "ARTWORK")
    local sparkTex = f:CreateTexture(nil, "ARTWORK")
    frame, under, body, spark = f, underTex, bodyTex, sparkTex
    Anchor.frame, Anchor.textures = f, { underTex, bodyTex, sparkTex }
    spinStart = math.random() * TWO_PI
    lastRed, lastGreen, lastBlue, spotShown = nil, nil, nil, nil
end

-- Shows the orb (made on first use). Returns true when it is up. Never throws.
function Anchor:Show()
    if shown then
        return true
    end
    if not (ns.db and ns.Target and ns.Orbs and ns.OrbShapes and ns.OrbShapes.host) then
        return false
    end
    if not frame then
        local ok, err = pcall(build)
        if not ok then
            frame = nil
            if not errSeen then
                errSeen = true
                ns:Log("ANCHOR_ERR %s", string.sub(tostring(err), 1, 120))
            end
            return false
        end
    end
    shown, readElapsed = true, 0
    guarded(read)
    pcall(frame.Show, frame)
    frame:SetScript("OnUpdate", onUpdate)
    notify()
    return true
end

function Anchor:Hide()
    if not shown then
        return
    end
    shown = false
    if frame then
        frame:SetScript("OnUpdate", nil)
        pcall(frame.Hide, frame)
    end
    notify()
end

function Anchor:Toggle()
    if shown then
        self:Hide()
    else
        self:Show()
    end
    return shown
end

function Anchor:IsShown()
    return shown
end
