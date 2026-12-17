require("config.monitors")
require("config.autostart")
require("config.environment")
require("config.appearance")
require("config.animations")
require("config.layouts")
require("config.input")
require("config.keybindings")
require("config.window_rules")

-- Optional machine-specific settings live outside the Stow package.
local configHome = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local hardware = configHome .. "/lunar/hardware.lua"
local file = io.open(hardware, "r")
if file then
	file:close()
	dofile(hardware)
end
