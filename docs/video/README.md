# Presentation film

Source of [`docs/assets/presentation.mp4`](../assets/presentation.mp4), made with [Remotion](https://www.remotion.dev/).
The film has music but no voice, and it reads fully with the sound off.

| File | Role |
| --- | --- |
| `src/film.tsx` | The ten scenes, their length and their transitions |
| `src/ui.tsx` | Text, framed clips, cursor, slider and logo |
| `src/robots.tsx` | The robots in 3D, loaded from their URDF |
| `music.py` | The music and the sound effects, computed with numpy |
| `media.py` | Fills `public/` with the robots, the fonts, the music and the clips |

## Render it again

The five source clips are not in the repository: ask the team for them, or record new ones with the same names
(`panel.mp4`, `real.mp4`, `feel.mp4`, `hand.mp4`, `leader.mp4`).

```bash
pixi run python docs/video/media.py <folder of the clips>
cd docs/video
npm install
npm run studio
npm run render
```

The render is large. This makes the light version that the repository keeps:

```bash
ffmpeg -i out/presentation.mp4 -vf "scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p" -c:v libx264 -preset slower -crf 30 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -c:a aac -b:a 112k -movflags +faststart ../assets/presentation.mp4
```

Commit only the final video: each version stays in the Git history for good.
Remotion has [its own licence](https://www.remotion.dev/docs/license), free for individuals and small teams.
