#!/data/data/com.termux/files/usr/bin/sh
set -e

main() {
  profile=minimal
  if [ "$1" = "--hardware" ]; then
    profile=default
  elif [ -z "$1" ]; then
    printf "Drive a real SO-101 plugged into this phone? [y/N] "
    read -r answer
    case $answer in [yY]*) profile=default ;; esac
  fi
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
      (cd ~/lucy; python3 installer/local_environment.py restore; git pull --ff-only) || echo 'Could not update ~/lucy, installing it as it is.'
    else
      git clone $branch https://github.com/Lucy-Robotics/lucy ~/lucy
    fi
    cd ~/lucy && python3 install.py --profile $profile
    grep -qs '.local/bin' ~/.bashrc || echo 'export PATH=\$HOME/.local/bin:\$PATH' >> ~/.bashrc
  "
  install -m755 "$android/lucy.sh" "$PREFIX/bin/lucy"

  if [ "$profile" = default ]; then
    pkg install -y termux-api libusb clang
    clang -O2 -o "$PREFIX/bin/usb_serial_bridge" "$android/usb_serial_bridge.c" -lusb-1.0
    install -m755 "$android/lucy_usb_bridge.sh" "$PREFIX/bin/lucy_usb_bridge"
  fi

  echo "Lucy is installed. Run: lucy"
}

main "$@" </dev/tty
