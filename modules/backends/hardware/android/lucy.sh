#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
command -v lucy_usb_bridge >/dev/null && ! pgrep -f '[l]ucy_usb_bridge' >/dev/null && setsid lucy_usb_bridge >"$PREFIX/tmp/lucy_usb_bridge.log" 2>&1 </dev/null &
proot-distro login ubuntu -- bash -ic lucy
proot-distro login ubuntu -- tmux ls >/dev/null 2>&1 && exit
pkill -f '[l]ucy_usb_bridge'
pkill -f '[u]sb_serial_bridge /'
termux-wake-unlock
