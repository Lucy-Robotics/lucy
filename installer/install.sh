#!/bin/sh
# Installs Lucy on Linux or macOS:
#   curl -fsSL https://raw.githubusercontent.com/Lucy-Robotics/lucy/master/installer/install.sh | sh
#
# LUCY_YES=1     install the missing system tools without asking
# LUCY_DIR       folder to install in (default: lucy, in the current folder)
# LUCY_BRANCH    branch to clone
# Arguments go to install.py: ... | sh -s -- --profile minimal
set -eu

die() {
  printf 'lucy: %s\n' "$*" >&2
  exit 1
}

has() {
  found=$(command -v "$1") || return 1
  # Without the Command Line Tools, these two macOS commands only open their installer.
  if [ "$os $found" = "Darwin /usr/bin/git" ] || [ "$os $found" = "Darwin /usr/bin/python3" ]; then
    xcode-select -p >/dev/null 2>&1
  fi
}

check_platform() {
  os=$(uname -s)
  case "$os $(uname -m)" in
    "Linux x86_64" | "Linux aarch64" | "Darwin arm64") ;;
    "Darwin "*) die "Lucy needs a Mac with Apple Silicon." ;;
    MINGW* | MSYS* | CYGWIN*) die "on Windows, use Lucy.exe: https://github.com/Lucy-Robotics/lucy/releases" ;;
    *) die "$os $(uname -m) is not supported." ;;
  esac
  if [ "$(uname -o 2>/dev/null)" = Android ]; then
    die "on Android, use: curl -fsSL lucy-robotics.com/android | sh"
  fi
  if [ "$os" = Linux ] && ls /lib/ld-musl-* >/dev/null 2>&1 && ! ls /lib*/ld-linux-* >/dev/null 2>&1; then
    die "this Linux uses musl (Alpine). Lucy needs glibc: use Ubuntu, Debian, Fedora or Arch."
  fi
}

# stdout must be a terminal too: an AI agent or a log file cannot answer.
pick_input() {
  input=/dev/null
  if [ -t 1 ] && (: </dev/tty) 2>/dev/null; then
    input=/dev/tty
  fi
  case ${LUCY_YES:-} in
    1 | true | yes) yes=1 ;;
    *) yes= ;;
  esac
}

install_command() {
  if [ "$(id -u)" = 0 ]; then
    sudo=
  elif [ "$input" = /dev/null ] && [ "$yes" ]; then
    sudo="sudo -n "
  else
    sudo="sudo "
  fi
  if [ "$os" = Darwin ]; then
    echo "xcode-select --install"
  elif has apt-get; then
    echo "${sudo}apt-get update && ${sudo}env DEBIAN_FRONTEND=noninteractive apt-get install -y$missing"
  elif has dnf; then
    echo "${sudo}dnf install -y$missing"
  elif has pacman; then
    echo "${sudo}pacman -S --needed --noconfirm$missing"
  fi
}

install_missing_tools() {
  missing=
  for tool in git python3 curl; do
    has "$tool" || missing="$missing $tool"
  done
  [ "$missing" ] || return 0

  command=$(install_command)
  echo "Lucy needs$missing."
  [ "$command" ] || die "install$missing, then run this again."
  case $command in
    sudo*) has sudo || die "sudo is missing. Ask an administrator to run: $(echo "$command" | sed 's/sudo \(-n \)*//g')" ;;
  esac
  echo "To install: $command"
  if [ -z "$yes" ]; then
    [ "$input" = /dev/tty ] || die "run that command, then this again. Or set LUCY_YES=1 to let this script run it."
    printf 'Run it now? [Y/n] ' >/dev/tty
    read -r answer </dev/tty
    case $answer in [nN]*) die "run that command, then this again." ;; esac
  fi
  sh -c "$command" <"$input" || die "this failed, run it yourself: $(echo "$command" | sed 's/sudo -n/sudo/g')"
  [ "$os" != Darwin ] || die "finish the Command Line Tools install in its window, then run this again."
}

get_lucy() {
  dir=${LUCY_DIR:-lucy}
  if [ -f "$dir/installer/lucy_cli.py" ]; then
    echo "Lucy is already in $dir."
    if [ -e "$dir/.git" ]; then
      git -C "$dir" pull --ff-only <"$input" || echo "Could not update $dir, installing it as it is."
    fi
  else
    git clone ${LUCY_BRANCH:+-b "$LUCY_BRANCH"} https://github.com/Lucy-Robotics/lucy "$dir" <"$input"
  fi
}

main() {
  check_platform
  pick_input
  install_missing_tools
  get_lucy
  cd "$dir"
  # Both go to ~/.pixi without sudo, so running this script is the consent.
  export LUCY_PIXI_AUTO_UPGRADE=1 LUCY_TMUX_AUTO_INSTALL=1
  exec python3 install.py "$@" <"$input"
}

main "$@"
