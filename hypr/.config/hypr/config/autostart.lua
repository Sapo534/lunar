hl.on("hyprland.start", function()
	hl.exec_cmd("qs -p ~/.config/quickshell/lunar")
	hl.exec_cmd("dunst")
	hl.exec_cmd([[sh -c 'config="${XDG_CONFIG_HOME:-$HOME/.config}/lunar/hyprpaper.conf"
if [ -f "$config" ]; then exec hyprpaper --config "$config"; fi
exec hyprpaper']])
	hl.exec_cmd("systemctl --user start hyprpolkitagent.service")
	hl.exec_cmd([[wl-paste --type text --watch "$HOME/.local/bin/lunar-clipboard" store text]])
	hl.exec_cmd([[wl-paste --type image --watch "$HOME/.local/bin/lunar-clipboard" store image]])
end)
