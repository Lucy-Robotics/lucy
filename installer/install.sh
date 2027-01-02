#!/bin/sh
# Installs Lucy on Linux or macOS:
#   curl -fsSL https://lucy-robotics.com/install | sh
#
# It clones the latest release and downloads its packages, already built. To compile all of Lucy instead:
#   ... | sh -s -- --dev [arguments of install.py]
#
# LUCY_YES=1     install the missing system tools without asking
# LUCY_DIR       folder to install in (default: lucy, in the current folder)
# LUCY_RELEASE   address of the packages (default: the latest release)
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

# A light clone of Lucy, with its packages, already built.
install_with_packages() {
  if [ -d "$dir/.lucy/packages" ]; then
    echo "Lucy is already in $dir, updating it."
    packages=.lucy/packages
    cd "$dir"
    install_pixi
    pixi install --locked --manifest-path $packages/pixi.toml
    ./lucy update </dev/null
  else
    clone_with_packages
    cd "$dir"
    pixi install --locked --manifest-path .lucy/packages/pixi.toml
    ./lucy install </dev/null
    [ "$os" != Darwin ] || pixi run --quiet --locked --manifest-path .lucy/packages/pixi.toml python installer/prebuilt/warm_up.py </dev/null || true
  fi
  pixi run --quiet --locked --manifest-path .lucy/packages/pixi.toml python installer/shell_startup.py </dev/null || true
  add_lucy_command
  say_installed
}

say_installed() {
  green= bold= button= end= button_end=
  if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    esc=$(printf '\033')
    green="$esc[1;32m" bold="$esc[1m" button="$esc[1;38;5;16;48;5;47m " end="$esc[0m" button_end=" $esc[0m"
  fi
  printf '\n%s\n\n' "${green}✔ Lucy is installed$end in $PWD"
  printf '  %s\n' "To start it: $button$start$button_end$where"
  [ "$os" != Linux ] || printf '  %s\n' "Real arm? Run once: $bold$start allow-usb$end"
  echo
}

clone_with_packages() {
  if [ -f "$dir/installer/lucy_cli.py" ]; then
    die "$dir holds a Lucy that was compiled: run 'lucy update', or set LUCY_DIR to another folder."
  fi
  if [ -d "$dir" ] && [ "$(ls -A "$dir")" ]; then
    die "$dir holds other files. Set LUCY_DIR to another folder."
  fi
  release=${LUCY_RELEASE:-https://github.com/Lucy-Robotics/lucy/releases/latest/download}
  mkdir -p "$dir"
  dir=$(cd "$dir" && pwd)
  download=$(mktemp -d "$dir.XXXXXX")
  trap 'rm -rf "$download"' EXIT
  trap 'exit 130' INT TERM
  chmod 755 "$download"
  packages=$download/.lucy/packages
  mkdir -p "$packages"
  curl -fsSL "$release/lucy-prebuilt.tar.gz" -o "$packages/archive" && tar -xzf "$packages/archive" -C "$packages" ||
    die "could not download $release/lucy-prebuilt.tar.gz"
  rm "$packages/archive"
  install_pixi
  # The sources the packages were built from.
  git_of_pixi init --quiet --initial-branch master
  git_of_pixi remote add origin https://github.com/Lucy-Robotics/lucy
  git_of_pixi config branch.master.remote origin
  git_of_pixi config branch.master.merge refs/heads/master
  git_of_pixi fetch --quiet --depth 1 origin "$(cat "$packages/commit"):refs/remotes/release/packages"
  git_of_pixi reset --quiet --hard FETCH_HEAD
  rmdir "$dir"
  mv "$download" "$dir"
  trap - EXIT INT TERM
}

install_pixi() {
  PATH="${PIXI_HOME:-$HOME/.pixi}/bin:$PATH"
  pixi_is_recent || curl -fsSL https://pixi.sh/install.sh | PIXI_VERSION=0.86.0 bash
}

git_of_pixi() {
  pixi exec --spec git git -C "$download" "$@" </dev/null
}

pixi_is_recent() {
  has pixi || return 1
  oldest=$(sed -n 's/^requires-pixi = ">=\(.*\)"/\1/p' "$packages/pixi.toml")
  [ "$(printf '%s\n' "$oldest" "$(pixi --version | sed 's/^pixi //')" | sort -V | head -n 1)" = "$oldest" ]
}

add_lucy_command() {
  bin=${LUCY_BIN_DIR:-$HOME/.local/bin}
  mkdir -p "$bin"
  rm -f "$bin/lucy"
  launcher=$(printf '%s\n' "$PWD/lucy" | sed "s/'/'\\\\''/g")
  printf "#!/bin/sh\nexec '%s' \"\$@\"\n" "$launcher" >"$bin/lucy"
  chmod +x "$bin/lucy"
  start=lucy where=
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
    start=lucy where=" in a new terminal"
  fi
}

install_from_source() {
  if [ -f "$dir/installer/lucy_cli.py" ]; then
    echo "Lucy is already in $dir."
    if [ -e "$dir/.git" ]; then
      git -C "$dir" pull --ff-only <"$input" || echo "Could not update $dir, installing it as it is."
    fi
  else
    git clone ${LUCY_BRANCH:+-b "$LUCY_BRANCH"} https://github.com/Lucy-Robotics/lucy "$dir" <"$input"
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
  install_with_packages
}

main "$@"
