--!nonstrict
local Protocol = require("./lib/protocol.luau")
local tr = noctalia.tr
local trp = noctalia.trp
local status = { view = { feed = "loading", attention = {}, tone = "neutral" } }

local colors = { offline = "error", urgent = "error", done = "primary", working = "tertiary" }
local glyphs = { offline = "wifi-off", urgent = "alert-triangle", done = "circle-check", neutral = "terminal" }
local rotation = 0
local pulseBright = true
local pulseTick = false
local lastTone = nil
noctalia.setUpdateInterval(125)

local function renderContent(tone, count)
  local indicator
  if tone == "working" then
    indicator = ui.ring({
      progress = 0.25, rotation = rotation, fill = colors.working,
      track = "#00000000", thickness = 2, width = 16, height = 16,
    })
  else
    local color = colors[tone]
    if tone == "urgent" and not pulseBright then color = "on_surface" end
    indicator = ui.glyph({ name = glyphs[tone] or glyphs.neutral, color = color })
  end
  local children = { indicator }
  if count > 0 then
    children[2] = ui.label({ text = tostring(count) })
  end
  local container = barWidget.isVertical() and ui.column or ui.row
  barWidget.render(container({ gap = 6, align = "center" }, children))
end

local function viewTone(view)
  return view.feed == "stale" and "offline" or view.tone or "neutral"
end

local function render()
  local view = status.view or {}
  local count = #(view.attention or {})
  local tone = viewTone(view)
  if tone ~= lastTone then
    lastTone = tone
    rotation = 0
    pulseBright = true
    pulseTick = false
  end
  renderContent(tone, count)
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
  local tone = viewTone(view)
  if tone == "working" then
    rotation = (rotation + 22.5) % 360
    renderContent(tone, #(view.attention or {}))
  elseif tone == "urgent" then
    local count = #(view.attention or {})
    if count == 0 then return end
    pulseTick = not pulseTick
    if pulseTick then return end
    pulseBright = not pulseBright
    renderContent(tone, count)
  end
end

function onClick() noctalia.togglePanel(Protocol.PANEL_ID) end
