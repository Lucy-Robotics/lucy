#!/data/data/com.termux/files/usr/bin/sh
link="$PREFIX/var/lib/proot-distro/containers/ubuntu/rootfs/tmp/lucy_serial"
while :; do
  device=$(termux-usb -l | grep -o '/dev/bus/usb/[0-9/]*' | head -n 1)
  [ -n "$device" ] && termux-usb -r -e "usb_serial_bridge $link 1000000" "$device"
  sleep 2
done
