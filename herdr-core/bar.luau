--!nonstrict
local Protocol = require("./lib/protocol.luau")
local tr = noctalia.tr
local trp = noctalia.trp
local status = { view = { feed = "loading", attention = {}, tone = "neutral" } }

local colors = { offline = "error", urgent = "error", done = "primary", working = "tertiary", neutral = "on_surface" }
local glyphs = { offline = "wifi-off", urgent = "alert-triangle", done = "circle-check", working = "loader", neutral = "terminal" }
local animationGlyphs = { "loader", "loader-2", "loader-3", "loader-quarter" }
local animationFrame = 1
local pulseBright = false
local workingTick = false
local lastTone = nil
noctalia.setUpdateInterval(250)
local function render()
  local view = status.view or {}
  local count = #(view.attention or {})
  local tone = view.tone or "neutral"
  if tone ~= lastTone then
    lastTone = tone
    animationFrame = 1
    pulseBright = true
    workingTick = false
    barWidget.setGlyph(glyphs[tone] or glyphs.neutral)
    barWidget.setGlyphColor(colors[tone] or colors.neutral)
  end
  barWidget.setColor("on_surface")
  barWidget.setText(count > 0 and tostring(count) or "")
  local description = view.feed == "stale" and tr("bar.offline") or trp("bar.attention", count)
  barWidget.setTooltip({ { tr("bar.summary"), description } })
end
noctalia.state.watch(Protocol.STATUS_KEY, function(value)
  if type(value) == "table" then status = value; render() end
end)
status = noctalia.state.get(Protocol.STATUS_KEY) or status
render()

function update()
  local view = status.view or {}
  local tone = view.tone or "neutral"
  local count = #(view.attention or {})
  if view.feed == "stale" or tone == "offline" then return end
  if count > 0 and tone == "urgent" then
    pulseBright = not pulseBright
    barWidget.setGlyphColor(pulseBright and colors.urgent or "on_surface", "script")
  elseif tone == "working" then
    workingTick = not workingTick
    if workingTick then return end
    animationFrame = animationFrame % #animationGlyphs + 1
    barWidget.setGlyph(animationGlyphs[animationFrame])
  end
end

function onClick() noctalia.togglePanel(Protocol.PANEL_ID) end
