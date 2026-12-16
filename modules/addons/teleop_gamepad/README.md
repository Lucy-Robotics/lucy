# teleop_gamepad

Drives a car-like robot on `/drive` from a gamepad on `/joy`, while Control Robot is ON and gamepad drive is switched on in the wheel drive card.

## Controllers and rebinding

The GAMEPAD page of the control panel picks the controller: Xbox (also the Logitech F710 in X mode), PlayStation, or any other gamepad with numbered buttons.
Its drawing lights up live with the buttons and sticks pressed on the gamepad plugged into the robot.
To rebind an action, click Rebind and press the button, or move the axis, within 5 s: Esc or Cancel keeps the old binding.
A button already used by another action is swapped with it, like in games, and the deadman can never be left unbound.
Throttle and steering each have an invert switch and a deadzone.
Save applies the mapping on the robot and keeps it in `~/.local/state/lucy/teleop_gamepad.json` across restarts, and Reset to defaults restores the controller's defaults.
Saving switches gamepad drive off while it is on, so switch it on again in the wheel drive card.

## Actions

- Deadman (RB by default): hold it to drive. It also publishes the mux lock `drive_enable`, so nothing else on `/drive` or `/nav_drive` moves the robot while it is released.
- Throttle and steering (left stick vertical and right stick horizontal by default).
- Stop (B by default): stops the car and switches gamepad drive and navigation off.
- Speed up and speed down (Y and X by default): change the max speed by 10 %.
- Navigation on/off (unbound by default): switches the `navigation` addon's bridge on or off.

Every action but the deadman and stop works only while gamepad drive is on.
