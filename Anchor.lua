-- SPDX-License-Identifier: GPL-3.0-or-later
local _, ns = ...

-- The "Set Landing Point" orb (the Arrival tab's button): one idle Starlight orb parked where orbs would land right
-- now, so the XP bar frame, shape and the landing offsets can be judged by eye. Own frame above the Settings window, no
-- flight, no pulse; drawn larger and brighter than a flying orb (a second additive body pass) and a little see-through,
-- so it reads at a glance and the bar beneath it can still be judged. The sparkle spins like the options preview's. The
-- landing point is re-read ten times a second, so dragging an offset slider, changing the target shape or picking
-- another frame moves it live. Each time it appears it pops (small, past full size, then settles). It stays until the
-- button toggles it off or the options panel hides, and the picker hides it while it runs (Options.PickXPBar).

local Anchor = {}
ns.Anchor = Anchor

local TWO_PI = math.pi * 2
local READ_STEP = 0.1 -- seconds between re-reads of the landing point and the look (the sparkle turns every frame)
local FALLBACK_SIZE = 14 -- only if the defaults table is somehow unreadable
local SIZE_SCALE = 1.4 -- drawn at this multiple of the saved Starlight size
local ALPHA_SCALE = 0.85 -- every layer's alpha is multiplied by this
-- the pop on appearing: scale POP_FROM -> POP_PEAK (ease-out) -> 1 (ease-in-out), then steady
local POP_FROM, POP_PEAK = 0.2, 1.6
local POP_UP_TIME, POP_SETTLE_TIME = 0.18, 0.22

local frame, under, body, body2, spark
local shown = false
local spotShown = nil -- whether the textures are showing (nil: not drawn yet)
local readElapsed, spin, spinStart = 0, 0, 0
local lastRed, lastGreen, lastBlue
local errSeen = false
local landX, landY, landSize -- the last landing point and base orb size read (nil: none yet)
local popAge, popScale = nil, 1 -- seconds into the pop (nil: not popping) and the scale now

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
    for _, tex in ipairs({ under, body, body2, spark }) do
        if on then
            tex:Show()
        else
            tex:Hide()
        end
    end
end

-- Draws every layer at the last landing point, scaled by the pop. Does nothing before the first read.
local function place()
    if not landX then
        return
    end
    local k = ns.OrbShapes.k
    local bodySize = landSize * k.glow * SIZE_SCALE * popScale
    put(under, landX, landY, bodySize * k.underSize, k.underAlpha * ALPHA_SCALE)
    put(body, landX, landY, bodySize, ALPHA_SCALE)
    put(body2, landX, landY, bodySize, ALPHA_SCALE)
    put(spark, landX, landY, landSize * k.sparkle * SIZE_SCALE * popScale, k.sparkleAlpha * ALPHA_SCALE)
end

-- The pop's scale `age` seconds in: POP_FROM up to POP_PEAK (ease-out), down to 1 (ease-in-out), then 1.
local function popScaleAt(age)
    if age < POP_UP_TIME then
        local u = age / POP_UP_TIME
        return POP_FROM + (POP_PEAK - POP_FROM) * (1 - (1 - u) * (1 - u))
    end
    age = age - POP_UP_TIME
    if age < POP_SETTLE_TIME then
        local u = age / POP_SETTLE_TIME
        return POP_PEAK + (1 - POP_PEAK) * (u * u * (3 - 2 * u))
    end
    return 1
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
        -- the second body pass is set up exactly like the first (it sits right above it, below the sparkle)
        body2:SetTexture(ns.Orbs.ORB_TEX)
        body2:SetBlendMode("ADD")
        body2:SetDrawLayer("ARTWORK", 0)
        body2:SetVertexColor(red, green, blue)
    end
    landX, landY, landSize = x, y, orbSize()
    place()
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
    if popAge then
        popAge = popAge + dt
        if popAge >= POP_UP_TIME + POP_SETTLE_TIME then
            popAge, popScale = nil, 1
        else
            popScale = popScaleAt(popAge)
        end
        guarded(place) -- the size work only; the 10 Hz re-read above already draws at the current scale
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
    local bodyTex2 = f:CreateTexture(nil, "ARTWORK") -- made after the body: drawn above it at the same sublevel
    local sparkTex = f:CreateTexture(nil, "ARTWORK")
    frame, under, body, body2, spark = f, underTex, bodyTex, bodyTex2, sparkTex
    Anchor.frame, Anchor.textures = f, { underTex, bodyTex, bodyTex2, sparkTex }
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
    popAge, popScale = 0, POP_FROM -- the very first frame is already at the small size
    landX = nil -- nothing drawn yet: read() lays the layers out at the pop's starting scale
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
