# 16. Take runtime dependencies from the distributions

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep ships as Fedora and Debian packages ([ADR 8](0008-build-distribution-packages-rather-than-extend-game-data-packager.md)), built from its own `doskeep.spec` and `debian/` files.
A distribution package takes its Python dependencies from the distribution, at the versions the distribution ships, not from PyPI.
The packaging tools read the dependencies declared in `pyproject.toml`: if a declared requirement is newer than what the distribution has, the package's dependencies cannot be met, and it does not install.

[ADR 5](0005-gates-and-tool-pins.md) pins every tool that builds or checks doskeep exactly, but a runtime dependency is not a tool: it is whatever the person's distribution provides.
Tests that run against newer versions than any supported distribution ships can pass while the packaged tool fails.

Checked on 2026-11-26: both Fedora 43 and Debian 13 package PyYAML 6.0.2 and Click 8.1 (8.1.7 and 8.1.8); Debian 13 packages Typer 0.15.2, and Fedora 43 a newer Typer.
Typer 0.15 predates Click 8.2.
Checked on 2026-12-03: for the optional `icons` extra, Fedora 43 packages Pillow 11.3.0 as `python3-pillow`, and Debian 13 packages Pillow 11.1.0 as `python3-pil`.

## Decision

1. **Each runtime dependency is one both Fedora and Debian package,** and the doskeep packages depend on the distribution's package of it.
2. **`pyproject.toml` gives each a lower bound that both distributions meet,** and no upper bound: PyYAML 6.0.2, Typer 0.15.2, and Click 8.1.7, which doskeep imports directly as well as through Typer, and, for the optional `icons` extra, Pillow 11.1.0.
3. **The development lockfile pins the runtime dependencies at those bounds,** so the unit tests run against the oldest versions a supported distribution ships.
4. **The container suites install doskeep's own packages with the distributions' own dependencies,** so a use of a newer feature fails there.
5. **A new runtime dependency needs both distributions to package it,** at a version the bound names; optional extras, such as an image library for icons, are recommended rather than required, and doskeep works without them.
6. Raising a bound waits until both supported distributions ship the new version.

## Consequences

- doskeep's packages install from the distributions' own repositories, with nothing from PyPI.
- doskeep cannot use a feature newer than the oldest supported distribution's version of a dependency.
- An installation from PyPI may get newer versions than the ones tested; the lower bounds say what doskeep needs, not what it was tested with last.
- Adding a dependency is a heavier change than in a project that installs from PyPI.

## Options considered

- **Exact pins, as for the tools:** the distribution packages would be uninstallable whenever a distribution's version differs from the pin, which is always on one of the two.
- **Vendor the dependencies inside doskeep's package:** both distributions' packaging guidelines discourage bundling libraries they already ship, and security fixes would no longer reach doskeep through the distribution.
- **Lower bounds, with the lockfile at the newest versions:** the tests would pass against versions no supported distribution ships.
- **No third-party dependencies, only the standard library:** a YAML parser and a command-line layer of doskeep's own would be more code to maintain than the two dependencies save.
