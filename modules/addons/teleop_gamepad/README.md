# teleop_gamepad

Controls the robot with the gamepad actions its module describes in [`config/gamepad.yaml`](../../../docs/adding_robot_packages.md#35-gamepad). A robot without that file has no gamepad controls, and GAMEPAD says so.

A robot with a `drive` block drives on `/drive` from a gamepad on `/joy` or from the control panel, while a control panel holds Control Robot: taking control arms the drive, releasing it disarms it. A gamepad on the robot drives only then too.

The addon starts `game_controller_node` with Lucy, so a gamepad plugged into the machine running Lucy publishes `/joy` on any robot that takes the addon.
It reads every known gamepad in the same button order on Linux, macOS and Windows, and skips a gamepad SDL does not know with a warning.
Its parameters are in `ros/config/joy.yaml`.

## Controllers and rebinding

GAMEPAD in the left bar of the control page opens a window that picks the controller: Xbox (also the Logitech F710 in X mode), PlayStation, or any gamepad as raw values: each numbered button on or off, and a bar per axis.
You choose between the gamepad of the robot (host), the computer that runs Lucy, and the one of the web browser (this device): the click applies at once, without Save, and this browser remembers it.
Until you choose, the connected one is taken; a chosen one that is absent says so, and the other does not replace it.
A Sony or an Xbox gamepad that the web browser sees is drawn as itself, without changing what is saved.
The window asks for a gamepad until one sends, then its drawing lights up live, and hovering a button or a stick tells its action.
Its three parts are Input, what the gamepad sends, Effects, what you can send to it, and Controls, what each input does on the robot: a pressed one turns green there too.
While it is open, the control panel does not drive the car, except with the on-screen gamepad.
To rebind an action, click Rebind and press the button, or move the axis, within 5 s: Esc or Cancel keeps the old binding.
A button already used by another action is swapped with it, like in games, and the deadman can never be left unbound.
Throttle, reverse and steering each have an invert switch and a deadzone.
Save applies the mapping on the robot and keeps it in `~/.local/state/lucy/gamepad/<robot>.json` across restarts, and Reset to defaults restores the controller's defaults.
Saving stops the car: release the deadman before driving again.

## DualSense

Plug the DualSense into the device showing the panel, open GAMEPAD, then Connect the DualSense: next times it connects by itself.
The browser asks once per address, port included.
Its light bar is blue when it is connected, and green while this panel holds Control Robot, the window open or closed.
The window shows:

- the touchpad, with up to two fingers and its click,
- the tilt, from the accelerometer, and the rotation speed, from the gyroscope, both without the factory calibration.

It sets the light bar and the player lights, and tries each effect of L2 and R2 (formats and ranges: [Nielk1's trigger effect notes](https://gist.github.com/Nielk1/6d54cc2c00d2201ccb8c2720ad7538db) and [dualsensectl](https://github.com/nowrep/dualsensectl), byte offsets: `hid-playstation` of Linux):

- Stiff: resists from Start to the end of the travel,
- Click: resists from Start to End, then gives way,
- Bow: the same, and snaps back,
- Buzz: vibrates once the trigger is pulled past Start.

Marks on the L2 and R2 gauges of the drawing show where the effect starts and ends.
All this changes only when you pick a setting: closing the window frees the triggers and gives the light back.
The light can show another colour for a moment: every program that opens the gamepad, `game_controller_node` included, sets its own. The panel sets it again 12 s after a connection or a change, and when the page is shown again.
This uses WebHID: Chrome or Edge, on `localhost` or `https`, not `http://<ip>`.

Vibrate works with any gamepad the browser can vibrate, at the strength of its slider, until you click Stop, hide the page or close the window.
After a reload it stays grey until you press a button on the gamepad: the browser hides the gamepad until then.
A gamepad on a robot elsewhere gives only its buttons and axes: `game_controller_node` publishes nothing else.

## On-screen gamepad

GAMEPAD, "On-screen gamepad" draws a gamepad to move with the fingers, with the names of a real one; its "i" shows the robot's action on each control. It sends what a real one sends, so the same mapping and safety rules apply.
On a phone without a gamepad, GAMEPAD opens it at once on the whole screen, upright or in landscape as the phone is held. The button by its cross turns it and back, for a phone whose rotation is locked; turning the phone for real wins. Its cross goes back to the window.
`http://<ip>:4004/controller`, with the address of the robot's computer, opens straight on it: a link to send. The link alone never takes control: TAKE CONTROL, then RELEASE CONTROL, is at the top of the gamepad.
The first touch fills the screen, because a browser refuses it before one.
A finger on a stick, a trigger or a button that moves a joint holds the deadman; lifting the last one releases it, as does a rotation, a hidden page or a lost focus.
A trigger is not pulled where the finger lands, only by sliding up: half its height is a full pull, and it springs back when the finger lifts.
The one of a jaw (`released_at`) shows the goal of the jaw, and a line shows the finger: its whole height is the whole travel, and it stays where the finger leaves it, so the grip holds. Slide down to open.
The screen stays on by itself only on `https` or `localhost`.

## Driving from the control panel

The panel publishes `sensor_msgs/Joy` on `/lucy/teleop_gamepad/panel_joy` as soon as an input changes and at 20 Hz otherwise, in game_controller_node order, so the same mapping and safety rules apply.
The gamepad of the web browser (this device) is read with the Gamepad API: press a button once so the browser shows it.
The drive pad in the wheel drive card drives while pressed: up is forward, left steers left, and releasing it stops.
Its knob follows that gamepad and the keyboard too, gray until the deadman is held.
W or Up and S or Down drive, A or Left and D or Right steer, and Space stops.
Keys that a text field or a slider uses do not drive, but while a drive key is held, these keys and Space only act on the robot.
While GAMEPAD shows Robot (host), chosen or not, the panel does not send the gamepad of the web browser.
The gamepad of the robot (host) wins while its deadman is held, whatever the choice, otherwise the panel does.
A source silent for 0.2 s is ignored and stops the car, so a frozen tab or a dropped Wi-Fi link stops it too.
When the link comes back, the inputs it held back for over 0.2 s count as the deadman released: the car never replays them.
The panel sends one released message when the tab is hidden, the window loses focus or its gamepad disconnects.

## Actions of a robot that drives

- Deadman (LB or L1 by default): hold it to drive. It also publishes the mux lock `drive_enable`, so nothing else on `/drive` or `/nav_drive` moves the robot while it is released.
- Throttle and reverse (right and left triggers by default) and steering (left stick), as in Rocket League. With Reverse cleared, the throttle is a stick: up is forward, down is backward. The defaults of "Any gamepad" start that way.
- Boost (B or Circle by default): goes to `boost_speed` (4 m/s) as soon as the throttle is pressed, even lightly. It lasts until the throttle or the deadman is released, or reverse is pulled. On a DualSense connected by a click on the gamepad icon in the wheel drive card header, R2 pushes back while boost is held.
- Stop (A or Cross by default): stops the car and navigation; release the deadman to drive again.
- Speed up and speed down (Y and X by default): change the max speed by 0.4 m/s. The Max speed slider in the wheel drive card sets it from 0 to `max_speed` (4 m/s, the value at start). It limits the boost and reverse too, and reverse never exceeds 0.8 m/s.
- Navigation on/off (unbound by default): switches the `navigation` addon's bridge on or off.

Every action but the deadman and stop works only while Drive is on.

## Moving an arm

The control panel moves the joints, as its sliders do, from a gamepad plugged into the device showing it or into the robot.

- Hold the deadman and push a stick: the gripper of the SO-ARM101 moves in a straight line, or the joint turns, at the speed set in GAMEPAD (150 mm per second on the SO-ARM101, 225 at most, until Lucy restarts), slower near the center of the stick. Left, right and forward are those of the 3D view when the stick leaves its rest, not of where you stand next to the arm. The D-pad moves the gripper by 5 mm per press, in the same directions. The trigger of Slow divides it by up to five. Fine is a switch: a tenth of the speed until it is pressed again, or until control or the gamepad is lost.
- The jaw goes straight where its trigger is, at the full speed of its motor: released is open, fully pressed is closed. Slow, Fine and Speed do not change it. Releasing the deadman keeps its grip, and pressing it again with the trigger released opens the jaw at once.
- While the jaw presses on an object, a gamepad seen by the browser vibrates, in eight steps that follow the measured load of the jaw. On a robot that reports no load, they follow how far the trigger is pulled past the contact.
- No joint goes faster than 90 degrees per second to move the gripper. Near full reach and at a joint limit the gripper slows to a stop, up to 4 cm off its straight line.
- The tool point of the SO-ARM101 stays 15 mm above the base of the arm: its fingertip goes down to 9 mm when it points straight down. From about 9 cm up, it goes down more slowly the lower it is, and each joint that lowers it slows down, the wrist included. In MuJoCo, where the arm hangs a little under its target, it went down to 6 mm in 630 moves with every stick. The moving jaw and a table higher than the base are not taken into account.
- Except for the jaw, the target stays within 10 degrees of the measured joint and within its limits, so an arm against an obstacle does not build up a jump.
- While an animation plays, the gamepad waits; while the gamepad moves the arm, no animation starts.
- Only the gamepad chosen in GAMEPAD drives; Stop works from both. The one of the robot also drives while the page is hidden behind another window. The one of this device then stops the arm, because a browser does not read it in a hidden page.
- Releasing the deadman, Stop, and a gamepad that is unplugged or silent for 0.2 s stop the arm where it is. After the last three, after taking control and after a change of the mapping, from any page, release the deadman before moving again.
- The sliders are locked meanwhile, and the gamepad waits while the leader arm moves the robot. The gamepad on the whole screen does not wait: nothing else in that panel moves the robot.
