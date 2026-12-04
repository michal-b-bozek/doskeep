# Security policy

Report a vulnerability privately through [Security → Report a vulnerability](https://github.com/michal-b-bozek/doskeep/security/advisories/new), not in a public issue, pull request or discussion.

doskeep is selfware with no support (see the [README](README.md)), and reports are read when there is time.
Earlier releases are not patched: a fix, if one is made, goes to `main` and the next release, with no deadline.

Say what is affected, how to reproduce it, and which commit you tested.
Do not attach game data, disc images or packages built from them.
Describe the media instead, or make a small file that shows the problem.

## Verify a download

Each release's packages of doskeep come with a `SHA256SUMS` file and a GitHub build provenance attestation for each package, made by the release workflow that built and tested them.
Before you install them, check them, beside the downloaded `SHA256SUMS`:

```sh
sha256sum -c --ignore-missing SHA256SUMS
gh attestation verify <file> --repo michal-b-bozek/doskeep
```

The packages carry no GPG signature.
A package that fails either check did not come from doskeep's release workflow: do not install it, and report it as above.
doskeep never publishes game packages: a game package offered for download did not come from this project.

## What runs where

- Building doskeep's own packages (`make rpm`, `make deb`) and building a game package (`doskeep build`) run as your user.
- Installing a package runs as root, through `dnf` or `apt`.
  The game packages doskeep builds only put files in place, and run no scripts of their own when they install.
- Playing a game (`doskeep-<id>`, `doskeep-run`) runs as your user.
  doskeep itself writes only to the game's own folder, `~/.local/share/doskeep/<id>/`, which holds the game's C: drive folder.
  DOSBox Staging also writes to its own folder, `~/.config/dosbox/`, even though doskeep keeps its settings out: a DOS command history, `shell_history.txt`, and empty folders for sound fonts, shaders and MT-32 ROMs.
  The Mesa graphics library may keep a shader cache in `~/.cache/mesa_shader_cache*/`, and the PulseAudio sound library a link to its runtime folder in `~/.config/pulse/`.
  The Fedora container suite checks that headless sessions write no other file under the player's home folder.
- doskeep downloads nothing, at any step.
