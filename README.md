# Prototype Orchestrator

**Turn an electronics concept into an editable digital prototype—and product B-roll.**

Prototype Orchestrator connects an AI-assisted design workflow to real engineering and rendering tools. Describe a small device in OpenCode, develop a shared project specification, and run KiCad, Arduino CLI, OpenSCAD, Blender, and FFmpeg to produce inspectable files—not just a design proposal.

It is a prototype studio for **hardware exploration, enclosure design, firmware experiments, and visual storytelling**. It is not a push-button manufacturing qualification service.

![Rendered shower timer with a ten-pixel countdown and compliant button enclosure](docs/media/shower-timer-hero.jpg)

**Product B-roll example:** [Watch the 1080p shower timer showcase](docs/media/shower-timer-broll.mp4) · [How the footage is made](#product-b-roll-from-the-design-itself)

*Rendered digital prototype, not a photograph or evidence of a tested physical product.*

## What it produces

| Discipline | Outputs |
| --- | --- |
| Electronics | Editable KiCad schematic and routed PCB, netlist, basic BOM CSV, Gerbers, drills, STEP/GLB board exports, and DRC report |
| Firmware | Arduino-compatible source staged for compilation, compiler logs, and target-specific flash files such as AVR HEX or ESP32 BIN |
| Mechanical | Editable parametric OpenSCAD source, base/lid STL files, and optional extra parts such as a diffuser |
| Visualization | Editable Blender scene and render script, PNG frame sequence, and encoded H.264 MP4; some styles also export a hero still |
| Coordination | Project specification, shared electrical/mechanical interfaces, build manifest, dependency hashes, and logs |

The AI-assisted workflow can also develop component selections, linked purchasing BOMs, assembly notes, and project-specific tests. These require design work; they are not automatically verified by the generic runner.

## Product B-roll from the design itself

The pipeline does more than generate CAD files. It turns the digital prototype into short product footage suitable for **demo reels, concept presentations, development updates, portfolio pages, and video editing**—before a physical unit exists.

1. **Generate engineering geometry.** PCB dimensions, mounting points, and enclosure meshes come from the project design.
2. **Build a Blender scene.** The renderer imports enclosure STLs, applies materials and studio lighting, and sets up animated cameras and assembly motion. Project-specific styles can import the actual KiCad PCB GLB as well.
3. **Animate a product story.** Available styles include assembled views, exploded assemblies, and conceptual interaction or indicator animations. New products may need scene-code changes rather than only a new prompt.
4. **Render and encode.** Blender writes PNG frames; FFmpeg creates an MP4; FFprobe checks that the result is readable. The editable `.blend` remains available for further shots and edits.

The included showcase is a **six-second, 1920×1080, 24 fps** shower-timer sequence: assembled hero, exploded enclosure/PCB, accelerated LED countdown, and completion flashes. Its enclosure and carrier use exported engineering meshes; the Nano and optical glow include explicitly cosmetic presentation geometry. The clip is silent, and its animation is not a recording of firmware or sensor behavior.

**Resolution depends on the scene style.** The generic renderer currently uses 480×270 at 12 fps for preview and 1920×1080 at 24 fps for standard. The shower-timer style uses 1080p in both modes. Use `--quality standard` for final 1080p work, and inspect the exported media rather than assuming all styles share the same duration or settings.

> Rendered motion communicates intended operation. It does not prove electrical correctness, mechanical fit, ingress protection, or physical performance. Generic scenes use simplified component and net representations; they are not full manufacturing assemblies.

## Good use cases

- **Hobby electronics:** explore timers, lighting controls, sensor accessories, and simple interactive devices.
- **Early product development:** review component placement, enclosure proportions, controls, and wiring interfaces before a bench build.
- **Hardware education:** follow one specification through schematic, board, firmware, enclosure, and rendered assembly.
- **Design communication:** explain how a product opens, where its electronics sit, and how its indicators are intended to behave.
- **Product B-roll:** create supporting footage and stills for a presentation without arranging a camera shoot.
- **Iterative concepts:** revise affected inputs and reuse cached build stages instead of rebuilding every artifact.

## How the workflow fits together

```text
Device brief → OpenCode design work → JSON specification + firmware source
                                         │
                                    studio.py build
                                         │
                 ┌────────────┬──────────┼────────────┐
               KiCad      Arduino CLI  OpenSCAD    Blender → FFmpeg
                 │            │          │             │
            PCB + exports  Flash files  Enclosure    Product B-roll
```

The repository configures a primary `prototype` agent and electrical, firmware, mechanical, and visualization subagents. Their coordination rules live in `AGENTS.md` and `.opencode/`. **`studio.py` itself does not call a model API**: it executes the specification with the installed tools. You can use it directly without an interactive AI session.

Each project lives in `workspaces/<project-id>/`. Builds record stage results in `project.json` and reuse outputs when recorded inputs and required artifacts are unchanged. Failed stages remain marked failed; output existence alone does not mean a design is ready to fabricate.

## Requirements

The current toolchain has been exercised on **Linux**. Publishing with GitHub Desktop does not require the full engineering toolchain, but building does. Native Windows/macOS toolchain support is not currently established; scripts include Linux paths such as `/usr/bin/python3`.

- Python 3, including the **KiCad-compatible `pcbnew` module** in the system interpreter.
- KiCad CLI 9 with schematic, PCB, Gerber, drill, STEP, and GLB export support.
- Arduino CLI, the target board core, and the sketch's libraries.
- OpenSCAD, Blender 5, FFmpeg, and FFprobe.
- [OpenCode V2](https://opencode.ai/v2/docs/) and a configured model provider for the conversational design workflow. Provider usage may incur costs.

On a compatible Debian/Ubuntu distribution, the system-tool installation may start with:

```sh
sudo apt install python3 kicad openscad blender ffmpeg
```

Check distribution versions before installing; package names and availability vary. Install [Arduino CLI](https://arduino.github.io/arduino-cli/) separately if it is not supplied by your distribution. A GPU is not required, but CPU/software rendering can be slow, especially for final-resolution B-roll.

### Board support and libraries

For the bundled **ESP32-C3 integration fixture**:

```sh
arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index
arduino-cli core install esp32:esp32
arduino-cli lib install "Adafruit NeoPixel"
```

For a classic Arduino Nano project, install `arduino:avr` instead of the ESP32 core. Other projects may require additional libraries or a different FQBN.

```sh
python3 studio.py doctor
```

`doctor` checks tool availability and whether the system Python can import `pcbnew`. It does **not** install dependencies, verify every tool version, or guarantee that a complete project will build. There is no general-purpose `pip install` that replaces the native CAD/rendering toolchain.

## Quick start

### Design conversationally

Open this repository in OpenCode V2:

```sh
opencode
```

Example brief:

> Create a USB-powered Arduino timer with a ten-pixel countdown, a humidity reminder, and a compliant-plunger button enclosure. Produce a schematic, routed PCB, firmware, linked BOM, printable enclosure, and 1080p product B-roll showing an exploded assembly and intended LED behavior. Clearly identify untested assumptions.

The agent should create or resume a project, establish its interfaces, adapt the design and sources, run the toolchain, and correct reported failures. Provider credentials belong in your own OpenCode setup, not in this repository.

### Run the integration fixture directly

```sh
python3 studio.py build examples/wireless-lighting.json --quality preview
python3 studio.py status wireless-lighting-controller
python3 tools/verify.py workspaces/wireless-lighting-controller
```

For final-resolution footage:

```sh
python3 studio.py build examples/wireless-lighting.json --quality standard
```

The fixture exercises two boards, two firmware targets, two enclosures, and two videos. **It is a toolchain example, not a universal circuit or production reference.** Its pin groups and supply assumptions must be reviewed before purchasing or assembling hardware; see the limitations in `examples/wireless-lighting.json`.

### Inspect before using outputs

- `project.json`: per-stage status and artifact paths.
- `electrical/<board>/drc.txt`: DRC results, including warnings the runner may not treat as fatal.
- `logs/build.log`: CAD/export stage logs.
- `firmware/<target>/compile.log`: compilation output.
- `visualization/<video>/render.log`: rendering, encoding, and media inspection output.

`tools/verify.py` checks artifact presence, selected severe DRC categories, schematic endpoint presence, fabrication exports, plausible firmware file size, and playable media. It is an integrity check—not full ERC, exact net-membership verification, physical validation, or safety certification. Add project-specific tests and inspect the native files.

## Repository layout

```text
AGENTS.md              Design/build coordination instructions
opencode.json          Project agent configuration (no credentials)
.opencode/             Discipline agents and reusable skills
studio.py              Resumable build runner and status/doctor commands
tools/                 Electrical, mechanical, rendering, and verification scripts
examples/              Small integration specification and firmware inputs
docs/media/            Curated README showcase assets
workspaces/            Local generated projects and renders (ignored by Git)
```

## Boundaries and engineering responsibility

- This is a **digital prototyping workflow**, not an autonomous PCB sign-off, compliance service, or factory-ready product generator.
- The electrical generator builds custom through-hole footprints from pad coordinates. It does not certify purchased-part dimensions or pinouts, and its two-layer routing approach has practical density limits.
- Check footprints, polarity, voltages, connector ratings, trace currents, clearances, power paths, and component availability before fabrication or powering a board.
- Enclosures require real print/fit checks, including tolerances, fasteners, switch travel, flexure fatigue, and component height. A good-looking render does not establish a waterproof rating.
- Compiled firmware is not tested hardware. Bench-test timing, peripherals, failure handling, and the chosen bootloader on the actual device.
- No regulatory certification, battery qualification, mains-voltage design approval, or physical performance validation is provided.

## Publish with GitHub Desktop

See [the publishing guide](docs/PUBLISHING.md) for adding this folder, reviewing the initial commit, and publishing it. Generated workspaces, caches, local credentials, and temporary build files are excluded; only deliberately curated media belongs in source control.

No software license has been selected yet. Choose an appropriate license before inviting reuse; publishing on GitHub alone does not make a project open source.
