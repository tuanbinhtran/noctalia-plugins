--!nonstrict
local script = noctalia.pluginDir() .. "/receiver.py"
local session
local hostname = (noctalia.readFile("/proc/sys/kernel/hostname") or ""):gsub("%s+$", "")
while #hostname > 50 do
  hostname = hostname:sub(1, utf8.offset(hostname, -1) - 1)
end

local function config()
  return {
    receiver_name = noctalia.getConfig("receiver_name"),
    pin_auth = noctalia.getConfig("pin_auth"),
    password_compatibility = noctalia.getConfig("password_compatibility"),
    max_fps = noctalia.getConfig("max_fps"),
    resolution = noctalia.getConfig("resolution"),
    decoding = noctalia.getConfig("decoding"),
    audio = noctalia.getConfig("audio"),
    low_latency = noctalia.getConfig("low_latency"),
  }
end

local function configuredName()
  local name = (noctalia.getConfig("receiver_name") or ""):match("^%s*(.-)%s*$")
  if name ~= "" and #name <= 50 and not name:find("%c") then return name end
  return hostname ~= "" and hostname or nil
end

local function publish(error)
  if not session then
    noctalia.state.set("status", { phase = "inactive", name = configuredName(), error = error })
    return
  end
  local phase = session.phase
  if session.pending == "stop" then phase = "stopping" end
  if session.pending == "rotate" then phase = "rotating" end
  local ready = phase == "listening" or phase == "connected"
  noctalia.state.set("status", {
    phase = phase, name = session.name, error = error,
    pin = ready and session.pin or nil, password = session.password,
    device = phase == "connected" and session.device or nil,
  })
end

local function sendControl(current)
  if not current.address then return end
  local action = current.pending
  local function failed()
    if session == current and current.pending == action then
      current.pending = nil
      publish("control")
    end
  end
  local queued = noctalia.runAsync({ "python3", script, "send", current.address, action }, function(result)
    if result.exitCode ~= 0 then failed() end
  end, 3000)
  if not queued then failed() end
end

local function quote(text)
  return "'" .. text:gsub("'", "'\\''") .. "'"
end

local function start()
  if session then return end
  if not noctalia.commandExists("uxplay") then publish("uxplay"); return end
  if not noctalia.commandExists("python3") then publish("python"); return end
  local settings = config()
  local current = { phase = "starting", name = configuredName(), password = settings.password_compatibility == true }
  session = current
  publish()
  -- runStream only accepts a shell command. Pairing codes are generated inside the helper.
  local command = "python3 " .. quote(script) .. " serve " .. quote(noctalia.json.encode(settings))
    .. [[ || printf '%s\n' '{"event":"ended","error":"supervisor"}']]
  local queued = noctalia.runStream(command, function(line)
    if session ~= current then return end
    local ok, frame = pcall(noctalia.json.decode, line)
    if not ok or type(frame) ~= "table" then return end
    if frame.event == "ended" then
      session = nil
      publish(frame.error)
    elseif frame.event == "control" then
      current.name, current.address = frame.name, frame.address
      if current.pending then sendControl(current) end
    elseif frame.event == "pairing_failed" then
      if not current.pending then publish("pairing") end
    elseif frame.event == "starting" or frame.event == "listening" or frame.event == "connected" then
      if frame.event == "starting" and current.phase ~= "starting" and current.pending == "rotate" then
        current.pending = nil
      end
      current.phase, current.name = frame.event, frame.name
      current.pin, current.device = frame.pin, frame.device
      publish()
    end
  end)
  if not queued then
    session = nil
    publish("supervisor")
  end
end

function onIpc(action)
  if action == "toggle" then action = if session then "stop" else "start" end
  if action == "start" then start(); return end
  if not session or session.pending then return end
  if action ~= "stop" and (action ~= "rotate" or not session.pin) then return end
  session.pending = action
  publish()
  sendControl(session)
end

function onConfigChanged()
  if not session then publish() end
end

function onExit()
  noctalia.state.set("status", nil)
end

noctalia.state.watch("command", onIpc)
if noctalia.getConfig("auto_start") == true then
  start()
else
  publish()
end
