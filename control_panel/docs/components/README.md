# Components

Shared UI components under `src/Components/`.

| Component | Description |
|---|---|
| `JointControl` | Slider + input for a single joint |
| `JointCategory` | Collapsible group of joint controls |
| `PoseManager` | Save / load / delete named poses |
| `Navigation` | Top nav bar and connection status |
| `Page` | Layout wrapper |
| `AuthForm` | Login form |
| `ToggleSwitch` | Reusable boolean toggle |
| `MovableModal` | Draggable modal container |

## Optional features

Each `modules/features/<name>/panel/index.tsx` default-exports a `PanelFeature` (see `src/features/panelFeatures.ts`) and is in the build only when its folder is. It imports panel code as `@panel/...` and the panel test helpers as `@panel-test/...`; `src/` never imports a feature. Tests go in `panel/test/*.test.ts`. Features: `video_stream`, the camera stream window; `teleop`, the HANDS webcam window that moves the joints from your hand; `poses`, saved poses and animations (POSES becomes STOP while one plays); `random`, the RANDOM pose button; `sensors`, the SENSORS page.
