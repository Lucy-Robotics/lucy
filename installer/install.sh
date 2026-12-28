#!/bin/sh
# Installs Lucy on Linux or macOS:
#   curl -fsSL https://raw.githubusercontent.com/Lucy-Robotics/lucy/master/installer/install.sh | sh
#
# It downloads the prebuilt Lucy. To work on Lucy itself, clone and build it instead:
#   ... | sh -s -- --dev [arguments of install.py]
#
# LUCY_YES=1     install the missing system tools without asking
# LUCY_DIR       folder to install in (default: lucy, in the current folder)
# LUCY_RELEASE   address of the prebuilt files (default: the latest release)
# LUCY_BRANCH    branch to clone, with --dev
# LUCY_BIN_DIR   folder of the lucy command (default: ~/.local/bin)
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
  for tool in "$@"; do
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

install_prebuilt() {
  if [ -f "$dir/install.py" ]; then
    die "$dir is a clone of Lucy: run 'lucy update' in it, or set LUCY_DIR to another folder."
  fi
  if [ -d "$dir" ] && [ "$(ls -A "$dir" | grep -vx .download)" ] && ! is_prebuilt; then
    die "$dir holds other files. Set LUCY_DIR to another folder."
  fi
  release=${LUCY_RELEASE:-https://github.com/Lucy-Robotics/lucy/releases/latest/download}
  mkdir -p "$dir"
  cd "$dir"
  rm -rf .download
  mkdir .download
  if ! curl -fsSL "$release/lucy-prebuilt.tar.gz" -o .download/archive || ! tar -xzf .download/archive -C .download; then
    rm -rf .download
    die "could not download $release/lucy-prebuilt.tar.gz"
  fi
  added=$(added_modules)
  rm .download/archive
  mv -f .download/* .
  rmdir .download
  PATH="${PIXI_HOME:-$HOME/.pixi}/bin:$PATH"
  pixi_is_recent || curl -fsSL https://pixi.sh/install.sh | PIXI_VERSION=0.86.0 bash
  pixi install --locked
  # An update replaces pixi.toml, which names them.
  [ -z "$added" ] || ./lucy add $added </dev/null || echo "To add them again: lucy add $added"
  [ "$os" != Darwin ] || pixi run --quiet --locked sh -c 'python "$LUCY_ROOT/installer/prebuilt/warm_up.py"' </dev/null || true
  add_lucy_command
  echo "Lucy is installed in $PWD. To start it: $start"
  echo "To change the code of Lucy itself: ${start%, in a new terminal} install --dev"
  [ "$os" != Linux ] || echo "Real arm? Run once: ${start%, in a new terminal} allow-usb"
}

is_prebuilt() {
  [ -f "$dir/lucy" ] && [ ! -f "$dir/install.py" ] && grep -qsx 'name = "lucy"' "$dir/pixi.toml"
}

added_modules() {
  [ -f pixi.toml ] || return 0
  sed -n '/^default = { features = \[/{s/.*\[\(.*\)\].*/\1/;s/[",]//g;p;}' pixi.toml
}

pixi_is_recent() {
  has pixi || return 1
  oldest=$(sed -n 's/^requires-pixi = ">=\(.*\)"/\1/p' pixi.toml)
  [ "$(printf '%s\n' "$oldest" "$(pixi --version | sed 's/^pixi //')" | sort -V | head -n 1)" = "$oldest" ]
}

add_lucy_command() {
  bin=${LUCY_BIN_DIR:-$HOME/.local/bin}
  mkdir -p "$bin"
  rm -f "$bin/lucy"
  launcher=$(printf '%s\n' "$PWD/lucy" | sed "s/'/'\\\\''/g")
  printf "#!/bin/sh\nexec '%s' \"\$@\"\n" "$launcher" >"$bin/lucy"
  chmod +x "$bin/lucy"
  start=lucy
  case ":$PATH:" in *":$bin:"*) return ;; esac
  start=$bin/lucy
  [ -z "${LUCY_BIN_DIR:-}" ] || return 0
  case "$os $(basename "${SHELL:-none}")" in
    *" zsh") startup=${ZDOTDIR:-$HOME}/.zshrc ;;
    "Linux bash") startup=$HOME/.bashrc ;;
    *) return 0 ;;
  esac
  line="export PATH=\"$bin:\$PATH\""
  if grep -qsxF "$line" "$startup" || printf '\n# Lucy\n%s\n' "$line" >>"$startup"; then
    start="lucy, in a new terminal"
  fi
}

clone() {
  git clone ${LUCY_BRANCH:+-b "$LUCY_BRANCH"} https://github.com/Lucy-Robotics/lucy "$1" <"$input"
}

# The modules of the user stay. Until the clone is complete, so does the prebuilt Lucy.
replace_prebuilt() {
  dir=$(cd "$dir" && pwd)
  PATH="${PIXI_HOME:-$HOME/.pixi}/bin:$PATH"
  # A real robot may run: anything but a clear answer stops here.
  case $(cd "$dir" && pixi run --quiet --locked sh -c 'python "$LUCY_ROOT/installer/running_lucy.py" state' </dev/null) in
    stopped) ;;
    running) die "Lucy is running. Quit it or run 'lucy stop', then run this again." ;;
    *) die "could not check that Lucy is stopped. Repair it with its install command, then run this again." ;;
  esac
  [ ! -e "$dir.old" ] || die "$dir.old is in the way. Move it, then run this again."
  echo "Replacing the prebuilt Lucy in $dir by its source code. Your modules stay."
  added=$(cd "$dir" && added_modules)
  source=$(mktemp -d "$dir.XXXXXX")
  trap 'rm -rf "$source"' EXIT
  trap 'exit 130' INT TERM
  chmod 755 "$source"
  clone "$source"
  [ ! -d "$dir/modules" ] || cp -R "$dir/modules/." "$source/modules/"
  mv "$dir" "$dir.old"
  mv "$source" "$dir"
  trap - EXIT INT TERM
  (cd "$dir.old" && rm -rf .pixi .download .DS_Store lucy lucy.cmd pixi.toml pixi.lock modules)
  rmdir "$dir.old" 2>/dev/null || echo "Your other files are in $dir.old."
}

install_from_source() {
  if [ -f "$dir/installer/lucy_cli.py" ]; then
    echo "Lucy is already in $dir."
    if [ -e "$dir/.git" ]; then
      git -C "$dir" pull --ff-only <"$input" || echo "Could not update $dir, installing it as it is."
    fi
  else
    if is_prebuilt; then
      replace_prebuilt
      [ -z "$added" ] || set -- --profile default --modules "$(echo $added | sed 's/ /,/g')" "$@"
    else
      clone "$dir"
    fi
  fi
  cd "$dir"
  # Both go to ~/.pixi without sudo, so running this script is the consent.
  export LUCY_PIXI_AUTO_UPGRADE=1 LUCY_TMUX_AUTO_INSTALL=1
  exec python3 install.py "$@" <"$input"
}

main() {
  dir=${LUCY_DIR:-lucy}
  check_platform
  pick_input
  if [ "${1:-}" = --dev ]; then
    shift
    install_missing_tools git python3 curl
    install_from_source "$@"
  fi
  [ $# = 0 ] || die "unknown argument $1. To build Lucy from its sources: --dev"
  install_missing_tools curl tar bash
  install_prebuilt
}

main "$@"
