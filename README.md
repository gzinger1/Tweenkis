<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
    <img src="docs/logo-light.svg" alt="Tweenkis" width="420">
  </picture>
</h1>

Tweenkis is a free Blender add-on for character animators. It brings the tools you reach for while blocking and refining a shot, such as breakdowns, offsets, motion trails, onion skin and playblasts, into a single sidebar tab.

If you have used TweenMachine or animBot in Maya, you will feel at home.

![Blender with the Tweenkis panel open, showing a motion trail and onion skin ghosts](docs/tweenkis.png)

## Features

- **Tween:** create a breakdown between two keys with one click or a slider, including anticipation (below 0%) and overshoot (above 100%).
- **Smart Offset:** change a pose and blend that change smoothly into the surrounding keys.
- **Curve Sliders:** blend, ease, scale, smooth or time-offset keys from the viewport. Work on the current frame or on keys selected in the Graph Editor.
- **Smart Trail:** see a bone's arc and spacing, with keyframes marked and dots colored by speed.
- **Edit Trail:** drag keys directly on the trail, add new ones, or slide them along the path to change the timing.
- **Onion Skin:** show transparent copies of your character before and after the current frame.
- **Pose tools:** copy, paste and mirror poses, select opposite controls, or ease a pose back toward its default.
- **Timing tools:** nudge keys, add or remove frames, and line up key timing across controls.
- **Playblast:** export a viewport video, with an optional frame, time and file name overlay.

The [Feature Guide](FEATURE_GUIDE.md) explains each tool in detail.

## Installation

Tweenkis needs Blender 4.0 or later. It has been tested on 4.0, 4.2 LTS, 4.5 LTS, 5.0 and 5.2 LTS.

1. Download `Tweenkis.zip` from the [latest release](https://github.com/gzinger1/Tweenkis/releases/latest). Don't unzip it.
2. Install it in Blender:
   - **4.2 and later:** drag the ZIP into the Blender window.
   - **4.0 and 4.1:** open **Edit > Preferences > Add-ons**, click **Install**, choose the ZIP, then enable Tweenkis.
3. Select an armature, switch to Pose Mode, press **N** in the 3D Viewport and open the **Tweenkis** tab.

Please use the release file rather than GitHub's **Code > Download ZIP**, which is not packaged for Blender.

## Quick start

1. In Pose Mode, select one or more bones that already have keyframes.
2. Move the playhead between two keys.
3. Click **50** to create a halfway breakdown, or drag the **Tween** slider to find the pose you want. Tweenkis adds the key for you.
4. Click **Smart Trail** to check the arc, then **Edit Trail** to adjust it in the viewport.

Every action can be undone with Blender's normal undo.

## Good to know

- Tools work on the selected bones of the active armature.
- Edit Trail needs location keys, so it suits IK controls, root bones and props. Bones animated only with rotation can't be edited on the trail yet.
- Onion skin doesn't follow the playhead. Press the refresh button after changing frames.
- On heavy rigs, turn off **Auto Refresh** in the Smart Trail panel if editing feels slow.
- Blender can't be used while a playblast is rendering.

## Troubleshooting

| Problem | What to check |
|---|---|
| The Tweenkis tab is missing | Select an armature and switch to Pose Mode. |
| Buttons are grayed out | Select at least one bone. |
| Tween does nothing | The selected bones need a key on both sides of the current frame. |
| A curve slider jumps back to 0 | In *Current Frame* mode, there must be a key on the current frame. In *Selected Keys* mode, select keys in the Graph Editor first. |
| Ghosts look solid | In the viewport shading menu, set **Color** to Object or Material. |

If something else goes wrong, please [open an issue](https://github.com/gzinger1/Tweenkis/issues) with your Blender version and the steps to reproduce it.

## Development

Build the installable ZIP, which is written to `dist/Tweenkis.zip`:

```sh
python3 scripts/build_addon_zip.py
```

The tests run inside Blender. Keep the repository folder named `Tweenkis`, because the tests import it by that name:

```sh
blender --background --factory-startup --python tests/verify_headless.py
blender --background --factory-startup --python tests/verify_features.py
blender --background --factory-startup --python tests/verify_regressions.py
```

`tests/verify_interactive.py` covers mouse-driven tools in a real Blender window. The command is at the top of the file.

Code is linted and formatted with [Ruff](https://docs.astral.sh/ruff/): `ruff check .` and `ruff format .`

Bug reports and pull requests are welcome.

## License

Tweenkis is released under the [MIT License](LICENSE).

Tweenkis is an independent project, not affiliated with Blender.
