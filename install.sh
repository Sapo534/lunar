#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
dry_run=false
deps=true
remove=false
interactive=false
pacman_flags=()
targets=()

log() { printf '[lunar] %s\n' "$*"; }
die() { log "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: ./install.sh [options] [package ...]
       ./install.sh --tui
       ./uninstall.sh [--dry-run] [package ...]

Install missing Arch dependencies and link the selected Stow packages into HOME.
Without package names, use all packages in .packages. With no arguments in an
interactive terminal, open the interactive installer.

  -n, --dry-run    Show dependencies, backups and links without changing anything
  -y, --yes        Skip pacman's confirmation prompt
      --no-deps    Only link files; GNU Stow must already be installed
      --uninstall  Remove managed links only
      --tui        Open the interactive installer (requires a terminal)
      --cli        Use the command-line installer even in a terminal
  -h, --help       Show this help
EOF
}

run_tui() {
  local py
  [[ -t 0 && -t 1 ]] ||
    die "Interactive installer requires a terminal. Use ./install.sh --cli instead."
  [[ -f $root/installer/tui.py ]] || die "Missing interactive installer: $root/installer/tui.py"
  for py in python3 python; do
    if "$py" -IB -c 'import curses, sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      exec "$py" -IB "$root/installer/tui.py"
    fi
  done
  die "Python 3 with the curses module is required. Install with sudo pacman -S python or use ./install.sh --cli."
}

if [[ $# -eq 0 && -t 0 && -t 1 ]]; then interactive=true; fi
for arg in "$@"; do
  case "$arg" in
    -n|--dry-run) dry_run=true ;;
    -y|--yes) pacman_flags+=(--noconfirm) ;;
    --no-deps) deps=false ;;
    --uninstall) remove=true ;;
    --tui)
      (( $# == 1 )) || die "--tui cannot be combined with other options or package names."
      interactive=true
      ;;
    --cli) ;;
    -h|--help) usage; exit 0 ;;
    -*) die "Unknown option: $arg (see --help)" ;;
    *) targets+=("$arg") ;;
  esac
done

[[ ${HOME:-} == /* && -d $HOME && $HOME != / ]] || die "Expected an existing absolute HOME directory."
if (( EUID == 0 )) && ! "$dry_run"; then
  die "Run as the desktop user, without sudo. Only pacman needs sudo."
fi
if "$interactive"; then run_tui; fi

mapfile -t packages < <(awk 'NF && $1 !~ /^#/ {print $1}' "$root/.packages")
(( ${#packages[@]} )) || die "Missing or empty .packages manifest."
(( ${#targets[@]} )) || targets=("${packages[@]}")
declare -A selected=()
for pkg in "${targets[@]}"; do
  [[ $pkg =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ && " ${packages[*]} " == *" $pkg "* ]] ||
    die "Unknown package: $pkg. Available: ${packages[*]}"
  [[ -d $root/$pkg && ! -L $root/$pkg ]] || die "Missing package directory: $pkg"
  selected[$pkg]=1
done

# Keep manifest order and avoid passing duplicate package names to Stow.
targets=()
dependencies=(stow)
for pkg in "${packages[@]}"; do
  [[ ${selected[$pkg]:-} ]] || continue
  targets+=("$pkg")
  case "$pkg" in
    btop|dunst|fish|wofi) dependencies+=("$pkg") ;;
    fastfetch) dependencies+=(fastfetch ttf-jetbrains-mono-nerd) ;;
    kitty) dependencies+=(kitty fish ttf-jetbrains-mono-nerd) ;;
    hypr)
      dependencies+=(hyprland hyprpaper hyprpolkitagent quickshell dunst kitty thunar wofi
                     grim slurp satty wl-clipboard cliphist python python-pillow playerctl brightnessctl wireplumber)
      ;;
    quickshell)
      dependencies+=(quickshell python qt6-svg qt6ct qt6-imageformats pipewire-audio wireplumber libnotify sound-theme-freedesktop
                     brightnessctl upower networkmanager nm-connection-editor bluez
                     wl-clipboard cliphist noto-fonts-emoji ttf-jetbrains-mono-nerd)
      ;;
    vpn) dependencies+=(python python-cryptography libsecret curl wl-clipboard nftables iproute2) ;;
  esac
done

install_dependencies() {
  local missing status=0
  local -a required
  mapfile -t required < <(printf '%s\n' "${dependencies[@]}" | sort -u)
  if ! command -v pacman >/dev/null; then
    log "Arch dependencies: ${required[*]}"
    "$dry_run" && return 0
    die "pacman not found. Install dependencies manually, then use --no-deps."
  fi

  # Deptest also recognizes providers such as quickshell-git.
  missing=$(pacman -T "${required[@]}") || status=$?
  if (( status == 0 )); then
    log "All dependencies satisfied."
    return
  fi
  [[ $status == 127 && -n $missing ]] || die "pacman dependency check failed."
  mapfile -t required <<< "$missing"
  log "Missing Arch packages: ${required[*]}"
  if ! "$dry_run"; then
    command -v sudo >/dev/null || die "Install sudo or install the missing packages manually."
    sudo pacman -S --needed "${pacman_flags[@]}" "${required[@]}"
  fi
}

run_stow() {
  local action=$1 pkg
  local -a flags=(--dir="$root" --target="$HOME" --no-folding --ignore='(__pycache__|.*\.pyc|\.directory)$')
  if "$dry_run"; then flags+=(--simulate); fi
  # Stow 2.4 cannot unstow several packages in one pass when an older install
  # folded a shared parent into one of those packages.
  if [[ -L $HOME/.config || -L $HOME/.local || -L $HOME/.local/bin ]]; then
    for pkg in "${targets[@]}"; do
      stow "${flags[@]}" "$action" "$pkg"
    done
  else
    stow "${flags[@]}" "$action" "${targets[@]}"
  fi
}

if "$dry_run"; then log "Dry run: no packages or files will be changed."; fi
if "$remove"; then
  command -v stow >/dev/null || die "GNU Stow is required to uninstall."
  log "Unlink: ${targets[*]}"
  run_stow --delete
  exit 0
fi

declare -A conflicts=()
plan_package() {
  local pkg=$1 src rel target parent
  local -A skipped=()
  while IFS= read -r -d '' src; do
    rel=${src#"$root/$pkg/"}
    target="$HOME/$rel"
    parent=${rel%/*}
    [[ $rel != */.config ]] || die "Nested .config in $pkg: $rel"
    if [[ $parent != "$rel" && ${skipped[$parent]:-} ]]; then
      skipped[$rel]=1
      continue
    fi
    [[ -e $target || -L $target ]] || continue
    # An earlier Stow installation may link an entire directory. Never
    # traverse it for backups. Stow does not own absolute symlinks.
    if [[ $target -ef $src && -L $target && $(readlink -- "$target") != /* ]]; then
      skipped[$rel]=1
      continue
    fi
    if [[ -d $src && ! -L $src ]]; then
      if [[ -d $target && ! -L $target ]]; then continue; fi
      if [[ -L $target && $(readlink -- "$target") != /* && $(realpath -m -- "$target") == "$root/"*"/$rel" ]]; then
        # Stow owns this shared parent. Never move files out of the checkout.
        skipped[$rel]=1
        continue
      fi
      case "$rel" in
        .config|.local|.local/bin|.local/share|.local/lib|.local/share/applications)
          die "Cannot replace shared directory $target. Resolve it before installing." ;;
      esac
      # Back up a foreign directory link itself, never files behind it.
      skipped[$rel]=1
    fi
    conflicts[$rel]=1
  done < <(find "$root/$pkg" -mindepth 1 \
    \( -name __pycache__ -o -name '*.pyc' -o -name .directory \) -prune -o -print0)
}

for pkg in "${targets[@]}"; do plan_package "$pkg"; done
if "$deps"; then install_dependencies; fi
log "Link into $HOME: ${targets[*]}"
for rel in "${!conflicts[@]}"; do log "Back up: $HOME/$rel"; done

# Check before Stow creates the links. An older install may never have saved
# settings, and a legacy theme or hardware.lua is already a personal setup.
seed=false
profile="$root/defaults/appearance.json"
if [[ ${selected[quickshell]:-} && ( -e $profile || -L $profile ) ]]; then
  config="${XDG_CONFIG_HOME:-$HOME/.config}"
  [[ $config == /* ]] || die "Expected an absolute XDG_CONFIG_HOME."
  seed=true
  for existing in "$HOME/.config/quickshell/lunar" "$HOME/.local/bin/lunar-settings" "$config/lunar"; do
    if [[ -e $existing || -L $existing ]]; then seed=false; break; fi
  done
  if "$seed"; then
    log "Initialize Lunar appearance from $profile"
    if command -v python >/dev/null; then
      python -B "$root/defaults/install.py" --check
    elif "$dry_run"; then
      log "Python is required to validate the default profile."
    else
      die "Python is required to install the default profile."
    fi
  else
    log "Keep existing Lunar setup; skipping default profile."
  fi
fi

if "$dry_run"; then
  if (( ${#conflicts[@]} == 0 )) && command -v stow >/dev/null; then
    run_stow --restow
  fi
  exit 0
fi

command -v stow >/dev/null || die "GNU Stow is required to deploy dotfiles."
restore_conflicts() {
  local rel
  for rel in "${!conflicts[@]}"; do
    if [[ ! -e $HOME/$rel && ! -L $HOME/$rel && ( -e $backup/$rel || -L $backup/$rel ) ]]; then
      mv -T -- "$backup/$rel" "$HOME/$rel"
    fi
  done
}

if (( ${#conflicts[@]} )); then
  mkdir -p -- "$HOME/.dotfiles-backup"
  backup=$(mktemp -d "$HOME/.dotfiles-backup/$(date +%Y%m%d-%H%M%S)-XXXXXX")
  log "Backup directory: $backup"
  trap restore_conflicts EXIT
  for rel in "${!conflicts[@]}"; do
    mkdir -p -- "$(dirname "$backup/$rel")"
    mv -T -- "$HOME/$rel" "$backup/$rel"
  done
fi

run_stow --restow
trap - EXIT
if "$seed"; then
  python -B "$root/defaults/install.py" --install ||
    die "Packages linked, but the default profile was not applied. Import it in Lunar Settings to retry."
fi
log "Installation complete."
if [[ ${selected[quickshell]:-} ]]; then
  log "Open Lunar Settings with $HOME/.local/bin/lunar-settings."
fi
if [[ ${selected[hypr]:-} ]]; then
  log "Start a new Hyprland session to use Lunar."
fi
if [[ ${selected[vpn]:-} ]]; then
  log "Optional Xray service setup is separate: vpn-system/install-system.sh"
fi
