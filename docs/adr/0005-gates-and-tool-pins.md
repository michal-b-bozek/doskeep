# 5. Gates and tool pins

- Status: accepted; Last amended: 2026-12-04
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

The ADRs promise checks, such as the sign-off on every commit ([ADR 3](0003-licence-and-contributions.md)) and the secrets scan ([ADR 4](0004-vendor-neutrality.md)).
A check that runs only on some machines, or differently on each, lets breakage through.
Check tools differ between versions, so contributors and CI need the same ones.
A release only days old has had little use, and a fault in it reaches every run at once.

doskeep builds RPM and deb packages and runs games under a Linux DOSBox, so nothing it does runs on macOS or Windows.
Unit tests cannot show that a package installs: that needs the real package tools on the distributions doskeep supports.

Workflows run third-party actions with the repository's token, and anyone can open a pull request from a fork.
A movable action tag can change what runs without a change to the repository.

doskeep follows [CECH](https://github.com/TrialAndTemper/cech) ADR 5 here, narrowed to Linux.

## Decision

1. **One entry point: mise.**
   mise is the required task runner.
   Each gate is a mise task, and one task runs them all, so contributors and CI run the same thing.
   `make` exists only to assemble doskeep's own packages, never to run a gate.
2. **CI is the authority.**
   CI runs the gate tasks on every pull request and push to `main`, so a new gate needs no workflow change.
   A ruleset on `main` requires them to pass before merge.
   A rule CI cannot check is guidance in the contributing guide, not described as enforced.
3. **Linux only.**
   CI runs on one pinned Ubuntu runner image.
   Contributors on other systems work in a Linux container or virtual machine.
4. **Container suites prove the packages.**
   Suites in podman build doskeep's own packages on the current Fedora and Debian releases, install them, and build and install a game with the installed tool.
   Where the distribution packages DOSBox Staging, they also start DOSBox with no window.
   They run in CI as required checks on every pull request, outside the task that runs every other gate, since they need podman and take minutes.
5. **Hooks are a convenience.**
   Optional git hooks run some of the gates before a commit or a push; no rule exists only in a hook.
6. **Workflow safety.**
   Third-party actions are pinned by full commit SHA.
   Workflows have read-only permissions.
   Pull requests from forks run on `pull_request`, never `pull_request_target`, and no workflow uses a repository secret.
   > **Amendment (2026-12-04).**
   > One job is the exception to read-only permissions: the job that publishes doskeep's own packages on a release, which runs only once the maintainer approves it, and may create the Release and attest its files.
7. **No scheduled runs.**
   A check that matters runs on every change; one that does not is not run.
8. **Exact versions.**
   Every tool that builds or checks doskeep, Python included, is pinned to an exact version in `mise.toml`, and the lockfile records each download's checksum.
   The Python development tools are pinned exactly in `pyproject.toml` and locked in `uv.lock`.
   Runtime dependencies are the exception; a later ADR settles them.
9. **Locked installs.**
   CI installs an exact mise version, then the tools with `locked` set, and `mise.toml` names the oldest mise it accepts.
10. **Bumps wait a week.**
    Pins are added and bumped by letting mise resolve them under a week's `minimum_release_age`; review checks the release date of a version given by hand.

## Consequences

- A contributor runs exactly what CI runs with one command, after `mise trust` and `mise install`.
- Contributors on macOS or Windows cannot run the gates natively.
- A pull request waits for the container suites, which are the slowest checks.
- The container images follow the current releases, so a distribution update can fail a suite on a change that did not cause it.
- A bump is a visible change to the pin and the lockfile, reviewed like any other.

## Options considered

- **Hooks as the gate:** skipped with `--no-verify`, absent on web edits.
- **`make` as the entry point:** it would still need a second tool to install the pins.
- **CI steps written straight into workflow files:** local runs drift from CI.
- **Linux, macOS and Windows runners:** three times the cost to test a tool that builds and runs only on Linux.
- **Container suites on a schedule only:** a packaging fault would merge and be found days later.
- **Container images pinned by digest:** the suites exist to test the current releases, which a pin would hold back.
- **Version ranges, with exact versions only in the lockfile:** a lock refresh could change a tool's version with no visible change to its pin.
