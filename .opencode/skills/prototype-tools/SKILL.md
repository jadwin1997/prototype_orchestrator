---
name: prototype-tools
description: Build electronics prototypes using KiCad, Arduino CLI, OpenSCAD, Blender and FFmpeg
---

Run `python3 studio.py doctor` for installed dependencies. `python3 studio.py build examples/wireless-lighting.json --quality preview` executes the real toolchain; `status <slug>` checks outputs. Specs contain an unbounded `boards`, `enclosures`, and `videos` array. Each board has `id`, `size`, `parts` with pad positions, and `nets` mapping names to `reference.pad` endpoints. Each firmware target points to a `.ino` source file and FQBN. Model substitutions belong in normal OpenCode agent configuration, not in the generated project. For independent revisions change the relevant spec fields; build hashes stages and their actual dependencies.

KiCad: `kicad-cli sch export netlist`, `kicad-cli pcb drc`, `kicad-cli pcb export gerbers`, `kicad-cli pcb export drill`, `kicad-cli pcb export step`. Board scripting uses system `/usr/bin/python3` and `pcbnew` (not a virtualenv Python without the distro module). Arduino: `arduino-cli compile --fqbn esp32:esp32:esp32c3 <sketchdir>`. OpenSCAD: `openscad -o model.stl source.scad`. Blender: `blender -b -t 2 --python scene.py -- ...`; encode via FFmpeg, inspect using FFprobe. Render `preview` while iterating and `standard` when ready. Do not silently turn failures into success.
