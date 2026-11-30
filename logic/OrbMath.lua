-- SPDX-License-Identifier: GPL-3.0-or-later
local _, ns = ...

-- Pure logic: orb counts, curves and coordinate maths. Touches no WoW globals.

local OrbMath = {}
ns.OrbMath = OrbMath

local floor, sqrt, min, max = math.floor, math.sqrt, math.min, math.max

local function clamp(v, lo, hi)
    if v < lo then
        return lo
    elseif v > hi then
        return hi
    end
    return v
end

-- Orb count and size scale for a gain. 0, 1 when there is nothing to show.
-- density is an orb multiplier in percent (100 = normal). Square-root curve so small kills still read.
function OrbMath.Count(gain, xpMax, density, cap)
    if type(gain) ~= "number" or type(xpMax) ~= "number" or type(density) ~= "number" or type(cap) ~= "number" then
        return 0, 1
    end
    if gain <= 0 or xpMax <= 0 or cap < 1 then
        return 0, 1
    end
    local percentOfLevel = gain / xpMax * 100
    local raw = (3 + 5 * sqrt(percentOfLevel)) * density / 100
    local count = clamp(floor(raw + 0.5), 1, cap)
    local scale = 1
    if raw > cap then
        scale = min(1.5, sqrt(raw / cap))
    end
    return count, scale
end

-- Split n orbs into blue and purple by the rested share of the gain (rested = the bonus XP, amount = the whole gain).
-- Returns nBlue, nPurple.
function OrbMath.RestedSplit(n, amount, rested)
    if type(rested) ~= "number" or type(amount) ~= "number" or amount <= 0 then
        return n, 0
    end
    local nPurple = clamp(floor(n * rested / amount + 0.5), 0, n)
    return n - nPurple, nPurple
end

-- The optional second orb colour: how many of nNormal normal (non-rested) orbs take it. balance is the second
-- colour's share in percent (clamped to 0..100; anything that is not a number counts as 50); the count is
-- ceil(nNormal * balance / 100 - 0.5), so an exact half goes to the primary colour. Returns nPrimary, nSecondary
-- (0, 0 for nNormal <= 0).
function OrbMath.ColourSplit(nNormal, balance)
    if type(nNormal) ~= "number" or nNormal ~= nNormal or nNormal <= 0 then
        return 0, 0
    end
    if type(balance) ~= "number" or balance ~= balance then
        balance = 50
    end
    balance = clamp(balance, 0, 100)
    local nSecondary = clamp(math.ceil(nNormal * balance / 100 - 0.5), 0, nNormal)
    return nNormal - nSecondary, nSecondary
end

-- Does the j-th (1-based) of nNormal normal orbs take the second colour, when nSecondary of them do? The second colour
-- orbs are spread evenly along the sequence instead of grouped: floor(j * s / n) > floor((j - 1) * s / n), which is
-- true for exactly nSecondary of 1..nNormal. false for anything degenerate.
function OrbMath.IsSecondary(j, nNormal, nSecondary)
    if type(j) ~= "number" or type(nNormal) ~= "number" or type(nSecondary) ~= "number" then
        return false
    end
    if j ~= j or nNormal ~= nNormal or nSecondary ~= nSecondary or nNormal <= 0 or nSecondary <= 0 then
        return false
    end
    return floor(j * nSecondary / nNormal) > floor((j - 1) * nSecondary / nNormal)
end

-- The order the options preview gives the second colour to its nNormal normal orbs: the first nSecondary of the
-- returned list take it. Slot j is ranked by frac(j * golden ratio), so the picks of every prefix are spread along the
-- slots (a low-discrepancy sequence) and a higher share only ADDS orbs: one that took the colour at 20 % keeps it at
-- 30 %. (Bursts use IsSecondary: each burst is new, so nothing has to stay put.) Empty for anything degenerate.
local GOLDEN = (math.sqrt(5) - 1) / 2
function OrbMath.SecondaryOrder(nNormal)
    local order = {}
    if type(nNormal) ~= "number" or nNormal ~= nNormal or nNormal < 1 then
        return order
    end
    local key = {}
    for j = 1, floor(nNormal) do
        order[j] = j
        key[j] = (j * GOLDEN) % 1
    end
    table.sort(order, function(a, b)
        return key[a] < key[b]
    end)
    return order
end

-- Where a burst's rested bonus comes from. Chat wins; else a fresh exhaustion-pool drop for this kill; else an estimate
-- from the current pool; else nothing.
-- Forever drains the pool by the FULL gain of a kill, not just the bonus (in-game log, 2026-11-15: exhDrop == delta on
-- all seven kills), and rested doubles kill XP, so the bonus is half of the XP the pool covered: bonus = covered / 2.
--   pool:     covered = min(drop, amount)
--   estimate: covered = min(amount, pool now)  (no drop seen: assume the whole gain was rested, capped by the pool)
-- Both round half up. Returns rested|nil, source = "chat" | "pool" | "estimate" | "none".
function OrbMath.RestedFallback(amount, chatRested, exhDrop, exhNow)
    if type(chatRested) == "number" then
        return chatRested, "chat"
    end
    if type(amount) ~= "number" or amount <= 0 then
        return nil, "none"
    end
    if type(exhDrop) == "number" and exhDrop > 0 then
        return floor(min(exhDrop, amount) / 2 + 0.5), "pool"
    end
    if type(exhNow) == "number" and exhNow > 0 then
        return floor(min(amount, exhNow) / 2 + 0.5), "estimate"
    end
    return nil, "none"
end

-- Pop control point for orb i of n: stratified angle, radius 45..100, pushed out 2.2x and biased upward (y is up).
-- (x0, y0) is the burst origin, rand() a random source in [0, 1). Optional spread scales the radius (default 1) and
-- lift is the upward bias (default 0.35); the stream that follows a corpse pop uses a tight spread and little lift.
-- bowX, bowY (default 0, 1: straight up) is the unit direction the lift bows along (see BowVector); the default gives
-- the same numbers as before the bow existed.
-- Returns c1x, c1y (the first Bezier control point) and the radius.
function OrbMath.PopControl(i, n, x0, y0, rand, spread, lift, bowX, bowY)
    spread = spread or 1
    lift = lift or 0.35
    bowX, bowY = bowX or 0, bowY or 1
    local angle = ((i - 1) + rand() * 0.8) / n * 2 * math.pi
    local radius = (45 + rand() * 55) * spread
    -- (the operation order is the old one, so a bow of 0, 1 gives bit-identical numbers)
    return x0 + math.cos(angle) * radius * 2.2 + lift * bowX * radius * 2.2,
        y0 + (0.8 * math.sin(angle) + lift * bowY) * radius * 2.2, radius
end

-- Unit direction the pop orbs exit along: from the estimated pop point (px, py) towards the stream origin (sx, sy).
-- When those are closer than minDist (default 20) the stream starts at the pop, so use the direction from the pop
-- towards the destination (tx, ty). Fully degenerate -> straight up (0, 1).
function OrbMath.ExitVector(sx, sy, px, py, tx, ty, minDist)
    minDist = minDist or 20
    local vx, vy = sx - px, sy - py
    local distance = sqrt(vx * vx + vy * vy)
    if distance >= minDist and distance > 0 then
        return vx / distance, vy / distance
    end
    vx, vy = tx - px, ty - py
    distance = sqrt(vx * vx + vy * vy)
    if distance > 1e-6 then
        return vx / distance, vy / distance
    end
    return 0, 1
end

-- Second control point of the pop-then-home curve: sits 0.30 * dist0 from the destination along the bow direction
-- (bowX, bowY, default 0, 1: straight up, the layout of a bottom bar) and keeps 15 % of the first control point's
-- offset across that direction. (c1x, c1y) is the first control point, (dx, dy) the destination, dist0 the
-- pop-to-destination distance. With the default bow this is dx + (c1x - dx) * 0.15, dy + 0.30 * dist0.
function OrbMath.HomeControl(c1x, c1y, dx, dy, dist0, bowX, bowY)
    if bowX == nil or bowY == nil or (bowX == 0 and bowY == 1) then
        return dx + (c1x - dx) * 0.15, dy + 0.30 * dist0
    end
    local acrossX, acrossY = bowY, -bowX -- the bow direction turned a quarter clockwise
    local across = ((c1x - dx) * acrossX + (c1y - dy) * acrossY) * 0.15
    return dx + acrossX * across + bowX * 0.30 * dist0, dy + acrossY * across + bowY * 0.30 * dist0
end

-- The straight-line distance between two points.
local function segmentLength(ax, ay, bx, by)
    return sqrt((bx - ax) * (bx - ax) + (by - ay) * (by - ay))
end

-- Approximate length of an orb's flight curve (px): the mean of the chord and the control polygon, the usual cheap
-- estimate for a Bezier. Start (x0, y0), first control point (c1x, c1y), destination (dx, dy); the second control
-- point is HomeControl's, kept on screen like the renderer does (screen w x h, margin; both optional). dist0 is the
-- start-to-destination distance and (bowX, bowY) the bow direction (see HomeControl).
function OrbMath.ArcLength(x0, y0, c1x, c1y, dx, dy, dist0, bowX, bowY, w, h, margin)
    local c2x, c2y = OrbMath.HomeControl(c1x, c1y, dx, dy, dist0, bowX, bowY)
    c2x, c2y = OrbMath.ClampToScreen(c2x, c2y, w, h, margin or 0, dx, dy)
    local chord = segmentLength(x0, y0, dx, dy)
    return (chord + segmentLength(x0, y0, c1x, c1y) + segmentLength(c1x, c1y, c2x, c2y)
        + segmentLength(c2x, c2y, dx, dy)) / 2
end

-- Pop ease: fast start (ease-out half, weight w) blended with a slow-in finish (ease-in half, weight 1 - w).
-- p is progress 0..1 (clamped). w defaults to 0.5 (launch slope 1.5); crossfade uses a smaller w for a gentler launch.
function OrbMath.PopEase(p, w)
    p = clamp(p, 0, 1)
    w = w or 0.5
    return w * (1 - (1 - p) ^ 3) + (1 - w) * p ^ 2.2
end

-- Corpse-pop ring angle (radians) of orb i of n: golden-ratio interleave plus jitter, so the first k orbs (the rested
-- ones) are spread around the whole ring instead of taking one half. rand() is in [0, 1).
function OrbMath.RingAngle(i, n, rand)
    return ((((i - 1) * 0.618034) % 1) + rand() * 0.8 / n) * 2 * math.pi
end

-- Cubic Bezier point at t (0..1) through control points (x0, y0) .. (x3, y3); w0..w3 are the Bernstein weights.
function OrbMath.Cubic(t, x0, y0, x1, y1, x2, y2, x3, y3)
    local u = 1 - t
    local w0, w1, w2, w3 = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
    return w0 * x0 + w1 * x1 + w2 * x2 + w3 * x3, w0 * y0 + w1 * y1 + w2 * y2 + w3 * y3
end

-- Flight paths (db.flightPath): "smooth" is the plain curve above; "chaos" and "helix" displace the orb from it. Each
-- path is an offset applied at progress t (0..1): `perp` px sideways (perpendicular to the straight line from the
-- start to the destination), `warp` added to t before the curve is evaluated, and a size / alpha multiplier (the
-- helix's fake depth). Every offset is 0 at t = 0 and t = 1, so a flight starts and lands exactly where Smooth does.
local FLIGHT_PATHS = { smooth = true, chaos = true, helix = true }
local CHAOS_WARP = 0.08 -- largest progress warp of the chaos path (shrunk for a high frequency, see PathOffset)
local CHAOS_SECOND = 0.45 -- weight of the chaos wobble's second sine
local HELIX_SIZE_SWING = 0.40 -- the helix's depth swing: size +-40 %, alpha down to 50 % (both are 1 at the ends)
local HELIX_ALPHA_SWING = 0.25
local TWO_PI = math.pi * 2

-- The path name to use: kind when it is one of "smooth", "chaos", "helix", else "smooth".
function OrbMath.PathKind(kind)
    return FLIGHT_PATHS[kind] and kind or "smooth"
end

-- How a path reshapes the burst around it: returns controlScale, staggerScale, durationLow, durationSpan.
--   controlScale: factor on the per-orb sideways spread of the base curve's control point (Smooth 1, Chaos 0.6,
--                 Helix 0.10: the helix's strands share one spine).
--   staggerScale: factor on the launch stagger (Helix 2.0, launched in pairs so the two strands fill together).
--   durationLow, durationSpan: flight time multiplier range (Helix 0.97..1.03: a tight range, so the strands keep their
--                 spacing); nil = the caller's own range.
function OrbMath.PathShape(kind)
    if kind == "helix" then
        return 0.10, 2.0, 0.97, 0.06
    elseif kind == "chaos" then
        return 0.6, 1, nil, nil
    end
    return 1, 1, nil, nil
end

local function smoothstep(edgeLow, edgeHigh, v)
    local t = clamp((v - edgeLow) / (edgeHigh - edgeLow), 0, 1)
    return t * t * (3 - 2 * t)
end

-- Per-orb random parameters of a path, drawn once at spawn. strand is the orb's launch rank in its burst (1 = first),
-- distance the start-to-destination length in px, rand() a random source in [0, 1), handedness 1 or -1 (a helix
-- turns one way or the other; one value per burst, default 1).
-- Returns amp, freq1, freq2, freq3, phase1, phase2, phase3 (all 0 for Smooth, which draws nothing from rand).
--   chaos: amp = clamp(0.12 * distance, 20, 60) * (0.75..1.25) px, with a random sign (so orbs dart either way
--          first); freq1 1.1..2.0 and freq2 2.6..4.0 (the two wobble sines), freq3 0.9..1.5 (the progress warp); a
--          random phase each.
--   helix: amp = the radius clamp(0.12 * distance, 26, 50) px; freq1 = the turns clamp(distance / 190, 1.5, 3.0) times
--          handedness; phase1 = (strand mod 2) * pi (a double helix) +- 0.10 rad; the rest are 0.
function OrbMath.PathParams(kind, strand, distance, rand, handedness)
    if kind == "chaos" then
        local amp = clamp(0.12 * distance, 20, 60) * (0.75 + 0.5 * rand()) * (rand() < 0.5 and -1 or 1)
        local freq1, freq2, freq3 = 1.1 + 0.9 * rand(), 2.6 + 1.4 * rand(), 0.9 + 0.6 * rand()
        return amp, freq1, freq2, freq3, TWO_PI * rand(), TWO_PI * rand(), TWO_PI * rand()
    elseif kind == "helix" then
        local turns = clamp(distance / 190, 1.5, 3.0) * (handedness or 1)
        local phase = (strand % 2) * math.pi + (rand() * 2 - 1) * 0.10
        return clamp(0.12 * distance, 26, 50), turns, 0, 0, phase, 0, 0
    end
    return 0, 0, 0, 0, 0, 0, 0
end

-- The offset of a path at progress t (clamped to 0..1) for the parameters PathParams drew: returns perp, warp,
-- sizeMul, alphaMul. Smooth (or any unknown kind) is 0, 0, 1, 1.
--   chaos: perp = amp * env * (sin(2 pi freq1 t + phase1) + 0.45 sin(2 pi freq2 t + phase2)) / 1.45 and
--          warp = w * env * sin(2 pi freq3 t + phase3), env = sin(pi t)^1.5 (zero slope at both ends, so there is no
--          sideways or backward kick at launch). w is 0.08, shrunk where needed so that t + warp keeps a positive
--          slope (the orb never moves backwards along the curve); size and alpha stay 1.
--   helix: perp = amp * env * sin(2 pi freq1 t + phase1), env = smoothstep up over the first 20 % (a gentle ramp, no
--          corner at launch) and down over the last 20 %; the fake depth d = env * cos(2 pi freq1 t + phase1) scales
--          size by 1 + 0.40 d and alpha by 1 - 0.25 (env - d), which is 0.75 + 0.25 cos mid-flight (the orb is largest
--          and brightest "in front") and 1 at both ends; no warp.
function OrbMath.PathOffset(kind, t, amp, freq1, freq2, freq3, phase1, phase2, phase3)
    if kind == "chaos" then
        t = clamp(t, 0, 1)
        local env = math.sin(math.pi * t) ^ 1.5
        local wobble = (math.sin(TWO_PI * freq1 * t + phase1) + CHAOS_SECOND * math.sin(TWO_PI * freq2 * t + phase2))
            / (1 + CHAOS_SECOND)
        -- slope of env * sin(...) is at most 1.5 pi + 2 pi freq3, so this keeps 1 + warp' above 0.1
        local warpAmp = min(CHAOS_WARP, 0.9 / (1.5 * math.pi + TWO_PI * math.abs(freq3)))
        return amp * env * wobble, warpAmp * env * math.sin(TWO_PI * freq3 * t + phase3), 1, 1
    elseif kind == "helix" then
        t = clamp(t, 0, 1)
        local env = smoothstep(0, 0.20, t) * smoothstep(1, 0.80, t)
        local angle = TWO_PI * freq1 * t + phase1
        local depth = math.cos(angle) * env
        return amp * env * math.sin(angle), 0, 1 + HELIX_SIZE_SWING * depth, 1 - HELIX_ALPHA_SWING * (env - depth)
    end
    return 0, 0, 1, 1
end

-- Distance from (fromX, fromY) to the edge of a screenW x screenH rect along the direction (dirX, dirY).
local function roomAlong(fromX, fromY, dirX, dirY, screenW, screenH)
    local room = math.huge
    if dirX > 1e-6 then
        room = min(room, (screenW - fromX) / dirX)
    elseif dirX < -1e-6 then
        room = min(room, fromX / -dirX)
    end
    if dirY > 1e-6 then
        room = min(room, (screenH - fromY) / dirY)
    elseif dirY < -1e-6 then
        room = min(room, fromY / -dirY)
    end
    return room
end

-- Which way a burst's arcs bow sideways, as a continuous side s in [-1, 1]: how much more room the right-hand
-- perpendicular of the flight has than the left-hand one, measured from the flight's midpoint to the edge of a
-- screenW x screenH screen along that perpendicular itself (comparing horizontal room alone picks the side that
-- points up into the top edge on a diagonal climb). s = (right - left) / (|right| + |left|): +1 all the room is on
-- the right, -1 all on the left, 0 when they tie; 0 too for a flight with no length. Its sign is the old hard choice
-- (right >= left), but it fades through 0 instead of snapping where the two rooms cross (the screen centre, for a
-- flight to a top-centre bar). One value per burst, so every orb of it bows the same way.
function OrbMath.BowSide(startX, startY, destX, destY, screenW, screenH)
    local vx, vy = destX - startX, destY - startY
    local length = sqrt(vx * vx + vy * vy)
    if length < 1e-6 then
        return 0
    end
    vx, vy = vx / length, vy / length
    local midX, midY = (startX + destX) / 2, (startY + destY) / 2
    local right = roomAlong(midX, midY, vy, -vx, screenW, screenH)
    local left = roomAlong(midX, midY, -vy, vx, screenW, screenH)
    local total = math.abs(right) + math.abs(left)
    if total ~= total or total <= 0 or total == math.huge then
        return 0
    end
    return clamp((right - left) / total, -1, 1)
end

local TOP_LEAN = 0.5 -- sideways lean of the bow for a top bar, per unit of the continuous side

-- Direction (bowX, bowY) a flight bows along (a unit vector, or a shorter one in the top-bar blend): the second
-- control point of the curve sits 0.3 * distance from the destination along it (see HomeControl). `side` is
-- BowSide's continuous side (nil = ask BowSide); its sign (>= 0 right, < 0 left) picks the hard side the low-bar
-- rule below uses.
--
-- Low destinations (at or below half the screen height; u = 0): the layout the curve was designed for. The bow is
-- straight up (0, 1), and as the flight climbs it turns sideways onto the perpendicular of the flight on the hard side:
-- w = smoothstep(0, 0.5, vy) of the flight's unit direction (vx, vy), bow = normalise((1 - w) * (0, 1) + w * perp).
-- Level or downward flights give exactly (0, 1). Every such result is the same number as before the top-bar rule.
--
-- High destinations (a top bar): sideways-and-up would swing the second control point off the screen and the orb in
-- from the side at a right angle. Instead the bow turns DOWN: g = smoothstep(0, 0.4, vy) and the bow is
-- g * normalise(side * TOP_LEAN, -1) + (1 - g) * (0, 1), so the second control point sits below the bar and the orb
-- enters it from underneath, leaning slightly to the roomy side by the continuous side (no hard flip). Level and
-- downward flights (g = 0) keep (0, 1). u = smoothstep(0.5, 0.7, destY / screenH) blends the two rules over the band
-- between half and 0.7 of the screen height: result = (1 - u) * low + u * high. Not renormalised on purpose (a shorter
-- bow is a straighter approach; renormalising would bring a flip back); at u = 1 the hard sign has no influence.
-- A flight with no length is (0, 1).
function OrbMath.BowVector(startX, startY, destX, destY, screenW, screenH, side)
    local vx, vy = destX - startX, destY - startY
    local length = sqrt(vx * vx + vy * vy)
    if length < 1e-6 then
        return 0, 1
    end
    vx, vy = vx / length, vy / length
    side = side or OrbMath.BowSide(startX, startY, destX, destY, screenW, screenH)
    local height = type(screenH) == "number" and screenH > 0 and destY / screenH or 0
    local u = smoothstep(0.5, 0.7, height)
    -- the low-destination bow, with the hard side
    local oldX, oldY = 0, 1
    local weight = smoothstep(0, 0.5, vy)
    if weight > 0 then
        local perpX, perpY = vy, -vx -- the right-hand perpendicular: its x is positive for a climbing flight
        if side < 0 then
            perpX, perpY = -vy, vx
        end
        local bowX, bowY = weight * perpX, (1 - weight) + weight * perpY
        local bowLength = sqrt(bowX * bowX + bowY * bowY)
        if bowLength >= 1e-6 then
            oldX, oldY = bowX / bowLength, bowY / bowLength
        end
    end
    if u <= 0 then
        return oldX, oldY
    end
    -- the top-bar bow, with the continuous side
    local lean = side * TOP_LEAN
    local leanLength = sqrt(lean * lean + 1)
    local g = smoothstep(0, 0.4, vy)
    local newX, newY = g * (lean / leanLength), g * (-1 / leanLength) + (1 - g)
    return (1 - u) * oldX + u * newX, (1 - u) * oldY + u * newY
end

-- The point (x, y) pulled into the screen rect [margin, w - margin] x [margin, h - margin] (a screen of w x h). A
-- control point the path gets drawn towards must not sit off screen. Optional (keepX, keepY) is a point (the
-- destination) that is allowed to sit inside the margin band: on an axis where it does, the band is widened to it, so a
-- bar flush with the screen edge still gets the full curve. Allocates nothing.
function OrbMath.ClampToScreen(x, y, w, h, margin, keepX, keepY)
    if not (w and h) then
        return x, y
    end
    local lowX, highX, lowY, highY = margin, w - margin, margin, h - margin
    if keepX then
        lowX, highX = min(lowX, keepX), max(highX, keepX)
    end
    if keepY then
        lowY, highY = min(lowY, keepY), max(highY, keepY)
    end
    if lowX > highX then -- a screen narrower than twice the margin: the middle
        lowX, highX = w / 2, w / 2
    end
    if lowY > highY then
        lowY, highY = h / 2, h / 2
    end
    return clamp(x, lowX, highX), clamp(y, lowY, highY)
end

-- Screen-space point (frame effective scale) -> UIParent space.
function OrbMath.ToUIParent(x, y, frameScale, parentScale)
    local ratio = frameScale / parentScale
    return x * ratio, y * ratio
end

-- Point on the XP bar's fill edge: x at the xp fraction, y at the vertical middle.
function OrbMath.FillEdge(left, bottom, width, height, xp, xpMax)
    local frac = 0
    if type(xpMax) == "number" and xpMax > 0 and type(xp) == "number" then
        frac = clamp(xp / xpMax, 0, 1)
    end
    return left + width * frac, bottom + height / 2
end

-- One of nine points of a rect, by WoW anchor point name: TOPLEFT, TOP, TOPRIGHT, LEFT, CENTER, RIGHT, BOTTOMLEFT,
-- BOTTOM, BOTTOMRIGHT (anything else gives the centre). left / bottom is the rect's lower left corner.
function OrbMath.AnchorPoint(left, bottom, width, height, point)
    local x, y = left + width / 2, bottom + height / 2
    point = type(point) == "string" and point or "CENTER"
    if string.find(point, "LEFT", 1, true) then
        x = left
    elseif string.find(point, "RIGHT", 1, true) then
        x = left + width
    end
    if string.find(point, "TOP", 1, true) then
        y = bottom + height
    elseif string.find(point, "BOTTOM", 1, true) then
        y = bottom
    end
    return x, y
end

-- Landing point on a StatusBar fill edge, whichever way it fills. frac (0..1, clamped) is how full the bar is.
-- Horizontal: x = left + w * frac (right - w * frac when reversed), y at the vertical middle.
-- Vertical: y = bottom + h * frac (top - h * frac when reversed), x at the horizontal middle.
function OrbMath.StatusFill(left, bottom, width, height, frac, vertical, reverse)
    frac = clamp(frac, 0, 1)
    if vertical then
        local y = reverse and (bottom + height - height * frac) or (bottom + height * frac)
        return left + width / 2, y
    end
    local x = reverse and (left + width - width * frac) or (left + width * frac)
    return x, bottom + height / 2
end

-- Did the bar wrap between two readings? A level-up leaves less XP than before, or changes the maximum while the XP
-- moved. Reading it from the numbers means the answer doesn't depend on whether PLAYER_LEVEL_UP arrived before or after
-- the update. A new maximum with the same XP is the second half of a split level-up update (the wrap was already
-- counted), not another level.
function OrbMath.LeveledUp(oldXP, oldMax, newXP, newMax)
    return newXP < oldXP or (newMax ~= oldMax and newXP ~= oldXP)
end

-- XP gained between two PLAYER_XP_UPDATE readings; wraps across a level-up. Never negative.
function OrbMath.XPDelta(oldXP, oldMax, newXP, newMax)
    local delta
    if OrbMath.LeveledUp(oldXP, oldMax, newXP, newMax) then
        delta = (oldMax - oldXP) + newXP
    else
        delta = newXP - oldXP
    end
    return max(0, delta)
end

-- Nearest permitted slider value: clamped to [lo, hi], snapped to the step grid that starts at lo, float dust removed.
-- Returns nil for anything that is not a finite number (so callers can ignore bad input).
function OrbMath.Snap(v, lo, hi, step)
    if type(v) ~= "number" or v ~= v or v == math.huge or v == -math.huge then
        return nil
    end
    v = clamp(v, lo, hi)
    if type(step) == "number" and step > 0 then
        v = lo + floor((v - lo) / step + 0.5) * step
        v = tonumber(string.format("%.4f", v)) -- no float dust (0.15000000000000002)
    end
    return clamp(v, lo, hi)
end

-- Text typed into a value box -> number, or nil. Tolerates spaces and a trailing %, "px" or "s" unit.
function OrbMath.ParseNumber(text)
    if type(text) ~= "string" then
        return nil
    end
    text = text:gsub("%s+", ""):gsub("px$", ""):gsub("[%%s]+$", "")
    return tonumber(text)
end

-- Does value differ from its default? Numbers within 1e-4, colour tables per channel within 0.005, nil only equals
-- nil (so an unset default, like targetFrame, differs whenever a value is set).
function OrbMath.Differs(value, default)
    if value == nil or default == nil then
        return value ~= default
    end
    if type(value) == "number" and type(default) == "number" then
        return math.abs(value - default) > 1e-4
    end
    if type(value) == "table" and type(default) == "table" then
        for i = 1, max(#value, #default) do
            local valueChannel, defaultChannel = value[i], default[i]
            local bad = type(valueChannel) ~= "number" or type(defaultChannel) ~= "number"
            if bad or math.abs(valueChannel - defaultChannel) > 0.005 then
                return true
            end
        end
        return false
    end
    return value ~= default
end

-- Diameter of the round arrival glow: 1.3 x the smaller side of the destination frame, clamped to [32, 160]; without
-- a usable frame size, 6 x the orb size.
function OrbMath.GlowDiameter(w, h, orbSize)
    if type(w) == "number" and type(h) == "number" and w > 0 and h > 0 then
        return clamp(min(w, h) * 1.3, 32, 160)
    end
    return (type(orbSize) == "number" and orbSize or 14) * 6
end

-- Arrival glow intensity. percent (25-200, default 100) -> alpha multiplier k = percent / 100 and size multiplier
-- 0.8 + 0.2k. Anything that is not a finite number counts as 100%; the percent is clamped to [25, 200].
function OrbMath.GlowIntensity(percent)
    local k = 1
    if type(percent) == "number" and percent == percent and percent ~= math.huge and percent ~= -math.huge then
        k = clamp(percent, 25, 200) / 100
    end
    return k, 0.8 + 0.2 * k
end

local function isFinite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

-- The visible part of a span of width 2 * halfWidth centred at `centre`, cropped to [lo, hi]. Returns left, right and
-- the matching texcoords u0, u1 (0..1 across the uncropped width), or nil when nothing would be visible (an empty
-- window, a non-positive halfWidth, a span that misses the window or only touches its edge, or non-finite input).
function OrbMath.CropSpan(centre, halfWidth, lo, hi)
    if not (isFinite(centre) and isFinite(halfWidth) and isFinite(lo) and isFinite(hi)) then
        return nil
    end
    if halfWidth <= 0 or hi <= lo then
        return nil
    end
    local spanLeft = centre - halfWidth
    local left, right = max(spanLeft, lo), min(centre + halfWidth, hi)
    if right <= left then
        return nil
    end
    local width = 2 * halfWidth
    return left, right, (left - spanLeft) / width, (right - spanLeft) / width
end

-- Height of the horizontal arrival flash on an XP bar: a positive setting is used as is; 0 (Auto) is 1.75 x the bar's
-- height, clamped to [8, 64].
function OrbMath.GlowBarHeight(barH, setting)
    if type(setting) == "number" and setting > 0 then
        return setting
    end
    return clamp((type(barH) == "number" and barH or 0) * 1.75, 8, 64)
end

-- Landing point plus the user's offset (UIParent px). Non-numeric offsets count as 0.
local function finiteOr0(v)
    if type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge then
        return v
    end
    return 0
end

function OrbMath.ApplyOffset(x, y, ox, oy)
    return x + finiteOr0(ox), y + finiteOr0(oy)
end

-- Zoom-aware mob anchor. A mob's body sits below its nameplate by a distance that shrinks as the camera zooms out, so
-- the offset (px below the plate's BOTTOM) is modelled as a + b / zoom, with zoom floored at zMin so a camera pushed
-- into first person can't send the anchor off to infinity. nil when any input is not a finite number.
local function finite(v)
    return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge
end

function OrbMath.ZoomOffset(z, a, b, zMin)
    if not (finite(z) and finite(a) and finite(b) and finite(zMin)) then
        return nil
    end
    return a + b / max(z, zMin)
end

-- Least-squares fit of off = a + b * x with x = 1 / max(z, zMin) over calibration points { z = , off = } (entries
-- that aren't two finite numbers with z > 0 are skipped). Returns a, b, or nil with fewer than two usable points or
-- when every point shares one x (nothing to fit a slope to). A negative slope (zooming out would push the anchor
-- further down) is noise, so it falls back to the flat mean with b = 0.
function OrbMath.FitZoom(points, zMin)
    -- Running sums for the least-squares fit: n points, sx = sum x, sy = sum off, sxx = sum x^2, sxy = sum x * off.
    if type(points) ~= "table" or not finite(zMin) or zMin <= 0 then
        return nil
    end
    local n, sx, sy, sxx, sxy = 0, 0, 0, 0, 0
    local xs = {}
    for _, point in ipairs(points) do
        if type(point) == "table" and finite(point.z) and finite(point.off) and point.z > 0 then
            local x = 1 / max(point.z, zMin)
            n = n + 1
            xs[n] = x
            sx, sy, sxx, sxy = sx + x, sy + point.off, sxx + x * x, sxy + x * point.off
        end
    end
    if n < 2 then
        return nil
    end
    local det = n * sxx - sx * sx
    local lo, hi = xs[1], xs[1]
    for i = 2, n do
        lo, hi = min(lo, xs[i]), max(hi, xs[i])
    end
    if hi - lo < 1e-9 then
        return nil
    end
    local b = (n * sxy - sx * sy) / det
    if b < 0 then
        return sy / n, 0
    end
    return (sy - b * sx) / n, b
end
