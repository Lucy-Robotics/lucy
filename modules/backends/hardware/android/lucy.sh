#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
pgrep -f '[l]ucy_usb_bridge' >/dev/null || setsid lucy_usb_bridge >"$PREFIX/tmp/lucy_usb_bridge.log" 2>&1 </dev/null &
exec proot-distro login ubuntu -- bash -ic lucy
