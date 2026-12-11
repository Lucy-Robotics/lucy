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
| `MediapipeHandTracker` | Hand-tracking overlay via MediaPipe |

## Optional features

Each `modules/features/<name>/panel/index.tsx` default-exports a `PanelFeature` (see `src/features/panelFeatures.ts`) and is in the build only when its folder is. It imports panel code as `@panel/...`; `src/` never imports a feature. Tests go in `panel/test/*.test.ts`. First feature: `video_stream`, the camera stream window.
