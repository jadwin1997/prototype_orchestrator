# Publish Prototype Orchestrator with GitHub Desktop

## 1. Add the existing local repository

In GitHub Desktop, choose **File → Add local repository**, then select the `prototype_orchestrator` folder. If you are working from an uninitialized copy, use Desktop's offered **create a repository here** option with this exact folder; do not create a second nested project folder.

This workflow is separate from running the Linux CAD/rendering toolchain. If the sources live on a different machine, first copy the source folder to the machine where you use Desktop, preserving hidden files such as `.gitignore`, `.gitattributes`, and `.opencode/`.

## 2. Review the initial commit

Use Desktop's **Changes** tab to inspect every included file. Expected content:

- Python toolchain scripts, examples, and documentation.
- `AGENTS.md`, `opencode.json`, and `.opencode/` agent/skill definitions.
- `.gitignore`, `.gitattributes`, the lightweight GitHub Actions workflow, and curated `docs/media/` assets.

Generated `workspaces/` files must **not** appear. Neither should API keys, provider authentication, private device briefs, `.env` files, Python caches, or local dependency environments. Ignore rules are a guardrail, not a secret scanner: inspect file contents too.

The README's demo assets are intentionally copied into `docs/media/`; it does not depend on ignored workspace files. Keep large projects, render frame sequences, and delivery ZIPs out of normal commits. Use GitHub Releases or separate artifact storage if you later decide to distribute those outputs publicly. Review their contents and licensing first.

Before committing, optional local source checks are:

```sh
python3 -m compileall -q studio.py tools
python3 -m json.tool opencode.json
python3 -m json.tool examples/wireless-lighting.json
```

These checks do not build or validate a device. The GitHub Actions workflow runs the same class of source checks without installing CAD tools or accessing model providers.

## 3. Commit, then publish

1. Create the initial commit in Desktop, for example **Prepare prototype pipeline and product B-roll documentation**.
2. Click **Publish repository**.
3. Choose the GitHub account/organization, repository name, and visibility. Start private if you have not finished reviewing the source or chosen a license.
4. Publish. Later edits use **Commit to main**, followed by **Push origin**.

No remote, commit, GitHub account, or public visibility needs to be selected by the build tools. Check `.gitignore` again if you add new output locations.

## License and attribution

No `LICENSE` has been chosen. Select one deliberately before inviting others to reuse the software. Do not assume this repository's future license automatically covers third-party tools, hardware designs, product names, fonts, or externally sourced assets. The included showcase is a generated digital-prototype illustration, not a claim of Arduino endorsement, physical testing, or certification.
