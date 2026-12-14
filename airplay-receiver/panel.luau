--!nonstrict
local tr = noctalia.tr
local opened = false

local function render(status)
  if not opened then return end
  status = status or { phase = "inactive" }
  local phase = status.phase
  local connected = phase == "connected"
  local ready = connected or phase == "listening"
  local accent = if connected then "tertiary" elseif ready then "primary" else "on_surface_variant"
  local header = {
    ui.glyph({ name = "cast", color = accent, size = 22 }),
    ui.label({ text = tr("title"), fontSize = 16, fontWeight = "bold", flexGrow = 1 }),
    ui.button({ glyph = "settings", variant = "ghost", tooltip = tr("panel.settings"), onClick = function()
      noctalia.openSettings()
    end }),
  }
  if noctalia.getSetting("shell.show_close_buttons") ~= false then
    table.insert(header, ui.button({ glyph = "x", variant = "ghost", tooltip = tr("panel.close"), onClick = function()
      panel.close()
    end }))
  end

  local children = {
    ui.row({ align = "center", gap = 8 }, header),
    ui.row({ align = "center", gap = 12 }, {
      ui.column({ flexGrow = 1, gap = 4 }, {
        ui.label({ text = tr("panel.receiver"), color = "on_surface_variant", fontSize = 12 }),
        ui.label({ text = status.name or tr("panel.hostname"), fontWeight = "semibold", maxLines = 2 }),
        ui.label({ text = tr("status." .. phase), color = accent }),
      }),
      ui.toggle({ checked = phase ~= "inactive", enabled = phase ~= "stopping" and phase ~= "rotating",
        onChange = function(value)
          noctalia.state.set("command", if value == "true" then "start" else "stop")
        end }),
    }),
  }
  if ready and status.pin then
    table.insert(children, ui.row({ align = "center", gap = 12, padding = 12, radius = 12, fill = "primary/0.12" }, {
      ui.column({ flexGrow = 1, gap = 4 }, {
        ui.label({ text = tr(if status.password then "panel.password" else "panel.pin"),
          color = "on_surface_variant", fontSize = 12 }),
        ui.label({ text = status.pin, fontSize = 32, fontWeight = "bold", color = "primary" }),
      }),
      ui.button({ text = tr(if status.password then "panel.rotate_password" else "panel.rotate"),
        glyph = "refresh", controlSize = "sm", variant = "secondary",
        tooltip = tr(if connected then "panel.rotate_connected_hint" else "panel.rotate_hint"),
        onClick = function() noctalia.state.set("command", "rotate") end }),
    }))
  end
  if ready and not status.pin then
    table.insert(children, ui.label({ text = tr("panel.no_pin"), color = "on_surface_variant" }))
  end
  if status.error then
    table.insert(children, ui.label({ text = tr("error." .. status.error), color = "error", maxLines = 4 }))
  elseif connected then
    table.insert(children, ui.label({ text = status.device or tr("panel.unknown_device"), maxLines = 2 }))
  elseif phase == "listening" or phase == "inactive" then
    table.insert(children, ui.label({ text = tr(if ready then "panel.how_to_connect" else "panel.turn_on"),
      color = "on_surface_variant", maxLines = 3 }))
  end
  panel.render(ui.column({ gap = 14 }, children))
end

noctalia.state.watch("status", render)

function onOpen()
  opened = true
  render(noctalia.state.get("status"))
end

function onClose()
  opened = false
end

function onConfigChanged()
  render(noctalia.state.get("status"))
end
