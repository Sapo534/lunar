hl.config({
	general = {
		gaps_in = 3,
		gaps_out = 10,

		border_size = 2,

		col = {
			active_border = "rgba(ffffffff)",
			inactive_border = "rgba(000000aa)",
		},

		resize_on_border = false,
		allow_tearing = false,
	},

	decoration = {
		rounding = 5,
		rounding_power = 10,

		active_opacity = 1,
		inactive_opacity = 0.9,

		shadow = {
			enabled = true,
			range = 6,
			render_power = 4,
			color = "rgba(1a1a1aee)",
		},

		blur = {
			enabled = true,
			new_optimizations = true,
			size = 11,
			passes = 3,
			vibrancy = 0.1696,
		},
	},

	misc = {
		force_default_wallpaper = -1,
		disable_hyprland_logo = false,
	},
})
