#!/usr/bin/env bash
# Lunar bootstrap for: curl -fsSL https://sapo534.github.io/lunar/install.sh | bash
# Keep main() last: a truncated download only defines functions and cannot run.

if [ -z "${BASH_VERSION:-}" ]; then
  printf '[lunar] error: this bootstrap requires bash.\n' >&2
  printf '[lunar] run: curl -fsSL https://sapo534.github.io/lunar/install.sh | bash\n' >&2
  exit 1
fi

set -euo pipefail

readonly REPO_URL='https://github.com/Sapo534/lunar.git'
readonly BRANCH='unstable'
readonly TTY='/dev/tty'

log() { printf '[lunar] %s\n' "$*"; }
die() { printf '[lunar] error: %s\n' "$*" >&2; exit 1; }

require_command() {
  command -v "$1" >/dev/null 2>&1 || die "Missing required command: $1"
}

require_tty() {
  if [[ ! -e $TTY || ! -r $TTY || ! -w $TTY ]] ||
    ! { true <"$TTY" >"$TTY"; } 2>/dev/null; then
    die "An interactive terminal is required ($TTY). Run this from a local terminal."
  fi
}

python_available() {
  command -v python3 >/dev/null 2>&1 || command -v python >/dev/null 2>&1
}

existing_path_help() {
  local checkout=$1
  printf '[lunar] error: %s already exists.\n' "$checkout" >&2
  printf '[lunar] The bootstrap will not overwrite, update or execute an existing checkout or path.\n' >&2
  printf '[lunar] Review it manually. If it is your Lunar checkout, update and run it yourself:\n' >&2
  printf '  cd %q\n  git pull --ff-only\n  ./install.sh --tui\n' "$checkout" >&2
  printf '[lunar] If the path is unrelated or incomplete, move or rename it, then rerun the bootstrap.\n' >&2
  exit 1
}

main() {
  (( EUID != 0 )) || die "Run as the desktop user, without root or sudo."
  [[ ${HOME:-} == /* && $HOME != / && -d $HOME && -w $HOME && -x $HOME ]] ||
    die "HOME must be an existing writable absolute directory other than /."

  local checkout=$HOME/Lunar
  if [[ -e $checkout || -L $checkout ]]; then
    existing_path_help "$checkout"
  fi

  require_command bash
  require_command git
  require_command pacman
  require_command sudo
  require_tty

  if ! python_available; then
    log "Python 3 is required for the interactive installer."
    printf '[lunar] Install python with "sudo pacman -S --needed python"? [y/N] ' >&2
    local answer=
    IFS= read -r answer <"$TTY" || die "Cancelled."
    answer=${answer,,}
    case $answer in
      y|yes)
        if ! sudo pacman -S --needed python <"$TTY"; then
          die "Python installation failed. Install it manually: sudo pacman -S --needed python"
        fi
        hash -r 2>/dev/null || true
        python_available || die "Python is still unavailable. Install the python package and retry."
        ;;
      *)
        die "Python 3 is required. Install it manually: sudo pacman -S --needed python"
        ;;
    esac
  fi

  log "Cloning Lunar into $checkout..."
  if ! git clone --branch "$BRANCH" --single-branch "$REPO_URL" "$checkout" <"$TTY"; then
    die "git clone failed. Move or remove any incomplete $checkout before retrying."
  fi
  [[ -f $checkout/install.sh && -x $checkout/install.sh ]] ||
    die "Cloned checkout is incomplete: missing executable install.sh in $checkout."

  log "Starting the Lunar installer..."
  (cd "$checkout" && ./install.sh --tui) <"$TTY"
}

main "$@"
