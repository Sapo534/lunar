-- Keep the clipboard out of workspace captures, including layer transitions.
hl.layer_rule({
	name = "protect-lunar-clipboard",
	match = { namespace = "^lunar-clipboard$" },
	no_screen_share = true,
	no_anim = true,
})

-- BarPopup animates its own contents. Avoid a second compositor fade.
hl.layer_rule({
	name = "lunar-popup-animation",
	match = { namespace = "^lunar-popup$" },
	no_anim = true,
})

hl.window_rule({
	name = "hypremoji-small",
	match = { class = "(?i).*hypremoji.*" },
	float = true,
	size = { 360, 420 },
	center = true,
})

hl.window_rule({
	match = { class = "com.gabm.satty" },
	float = true,
	size = { "monitor_w * 0.7", "monitor_h * 0.7" },
	center = true,
})

hl.window_rule({
	name = "suppress-maximize-events",
	match = { class = ".*" },
	suppress_event = "maximize",
})

hl.window_rule({
	name = "fix-xwayland-drags",
	match = {
		class = "^$",
		title = "^$",
		xwayland = true,
		float = true,
		fullscreen = false,
		pin = false,
	},
	no_focus = true,
})

hl.window_rule({
	name = "gnome-calculator-float",
	match = { class = "(?i)(org\\.gnome\\.Calculator|gnome-calculator|gcalctool)" },
	float = true,
	size = { 280, 420 },
	center = true,
})
