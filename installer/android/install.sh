#!/data/data/com.termux/files/usr/bin/sh
set -e

main() {
  hardware=
  if [ "$1" = "--hardware" ]; then
    hardware=1
  elif [ -z "$1" ]; then
    printf "Drive a real SO-101 plugged into this phone? [y/N] "
    read -r answer
    case $answer in [yY]*) hardware=1 ;; esac
  fi
  modules="--profile minimal"
  # Not the default profile: its simulator does not run on a phone.
  [ -z "$hardware" ] || modules="--modules control_panel,emulator,so_arm101_urdf,hardware,cli,poses,random,reset,sensors,teleop_hand"
  branch=${LUCY_BRANCH:+-b $LUCY_BRANCH}
  rootfs=$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs
  android=$rootfs/root/lucy/modules/backends/hardware/android

  pkg update -y
  pkg install -y proot-distro
  termux-wake-lock
  [ -d "$rootfs" ] || proot-distro install ubuntu:24.04
  proot-distro login ubuntu -- bash -c "
    set -e
    apt update && apt install -y git curl python3
    export PATH=\$HOME/.local/bin:\$PATH
    if [ -d ~/lucy ]; then
      git -C ~/lucy pull --ff-only || echo 'Could not update ~/lucy, installing it as it is.'
    else
      git clone $branch https://github.com/Lucy-Robotics/lucy ~/lucy
    fi
    cd ~/lucy && python3 install.py $modules
    grep -qs '.local/bin' ~/.bashrc || echo 'export PATH=\$HOME/.local/bin:\$PATH' >> ~/.bashrc
  "
  install -m755 "$android/lucy.sh" "$PREFIX/bin/lucy"

  if [ -n "$hardware" ]; then
    pkg install -y termux-api libusb clang
    clang -O2 -o "$PREFIX/bin/usb_serial_bridge" "$android/usb_serial_bridge.c" -lusb-1.0
    install -m755 "$android/lucy_usb_bridge.sh" "$PREFIX/bin/lucy_usb_bridge"
  fi

  echo "Lucy is installed. Run: lucy"
}

main "$@" </dev/tty
