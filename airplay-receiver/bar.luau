--!nonstrict
local tr = noctalia.tr
local colors = { connected = "tertiary", inactive = "on_surface_variant" }

local function render(status)
  local phase = status and status.phase or "inactive"
  barWidget.setGlyph(if phase == "inactive" then "cast-off" else "cast")
  barWidget.setGlyphColor(colors[phase] or "primary")
  barWidget.setTooltip(tr("title") .. " · " .. tr("status." .. phase))
end

noctalia.state.watch("status", render)
render(noctalia.state.get("status"))

function onClick()
  noctalia.togglePanel("tuanbinhtran/airplay-receiver:panel")
end

function onRightClick()
  noctalia.state.set("command", "toggle")
end
