# Container suites

Implemented 2026-11-26; not maintained: the code and its tests are current.

The unit tests cannot show that doskeep's packages install, or that the games they build run, so two end-to-end suites do it for real under rootless podman, in a fresh Fedora 43 or Debian 13 container.
They need podman, the network and minutes, so `mise run check` leaves them out, and two tasks of their own run them ([ADR 5](../../../docs/adr/0005-gates-and-tool-pins.md)).

The pull request that builds it adds `tests/AGENTS.md`, whose rules for the suites the criteria point to, and [Container suites](../../../CONTRIBUTING.md#container-suites) to `CONTRIBUTING.md`.

## Acceptance criteria

### Running the suites

1. `mise run test:container` runs the Fedora suite in a container from `fedora:43`, and `mise run test:container:deb` the Debian suite from `debian:13`, each image pulled with `--pull=newer` so the suites test the current release; `DOSKEEP_FEDORA_IMAGE` and `DOSKEEP_DEBIAN_IMAGE` override the images.
   Test: `mise run test:container`, `mise run test:container:deb`
2. `mise run test` runs only the unit suite, and `mise run check` runs neither container suite.
   Test: by hand: read the `test` and `check` tasks in `mise.toml`.
3. The container sees a read-only copy of the checkout, builds inside it, and copies no package or build output back; the suites use no real game data, only synthetic media made inside the container.
   Test: by hand: read `tests/container/run` and step 6, which makes the synthetic media.
4. A suite exits 0 when every check passed, 65 when doskeep produced a wrong result, and 69 when the environment could not be prepared; Ctrl+C or SIGTERM stops it at once and removes the container and the copy.
   Test: by hand: read the header of `tests/container/run` and the traps in `tests/container/lib.sh`.
5. The two suites are twins with the same numbered steps, and a step one of them skips says why, as [`tests/AGENTS.md`](../../../tests/AGENTS.md) says.
   Test: by hand: compare the step lines of `tests/container/in-fedora` and `tests/container/in-debian`.

### What they check

6. Each suite builds doskeep's own packages with `make rpm` or `make deb`, installs them with the distribution's own dependencies, PyYAML and Typer included, and checks that the build kit and the runtime hold the files their split says.
   Test: `mise run test:container` and `mise run test:container:deb`, steps 1 to 5.
7. Each suite builds a synthetic tree game and a synthetic disc game with the installed `doskeep`, installs them, and checks the packages' metadata, the desktop entry, the AppStream file, the man page and the game command.
   Test: `mise run test:container` and `mise run test:container:deb`, steps 6 to 11.
8. Each suite builds a game from a recipe in the installed recipes folder, whose package declares the shipped icon MIT, through `LICENSE.icon` in the RPM and the copyright stanza in the deb, and a game whose packager name holds RPM macros, which reach the package unexpanded.
   Test: `mise run test:container` and `mise run test:container:deb`, step 9.
9. Each suite checks the `doskeep-run --dry-run` command lines, first-run seeding into `~/.local/share/doskeep/<id>/c/`, and that an installer that leaves no marker is reported.
   Test: `mise run test:container` and `mise run test:container:deb`, steps 12 to 14.
10. The Fedora suite runs DOSBox Staging headless under `SDL_VIDEODRIVER=offscreen`, in sessions that run the tree game and install and play the disc game, and reads back what they wrote on C:.
    A session passes only when DOSBox reports no invalid setting and no missing shader.
    Test: `mise run test:container`, steps 15 and 16.
11. WHEN the DOSBox sessions end, THEN nothing has been written under the test home folder outside each game's own folder and the player configs the suite wrote, except DOSBox's command history, the Mesa shader cache and PulseAudio's runtime link.
    Test: `mise run test:container`, step 16.
12. The Fedora suite runs `doskeep validate` against the real DOSBox; Debian 13 packages no DOSBox Staging, so the Debian suite skips the sessions, saying so, and checks that `validate` says the DOSBox settings went unchecked.
    Test: `mise run test:container` and `mise run test:container:deb`, steps 15 to 17.
13. IF a suite asks for the other package format, THEN `doskeep build` says what to install.
    Test: `mise run test:container` and `mise run test:container:deb`, step 18.

## Out of scope

- Running the suites in CI, which comes with the CI workflow.
- Whether a game plays: a headless session reads back no frame, so a person checks that on a desktop.
