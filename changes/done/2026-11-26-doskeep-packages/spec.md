# doskeep's own packages

Implemented 2026-11-26; not maintained: the code and its tests are current.

doskeep itself ships as an RPM for Fedora and a deb for Debian and Ubuntu, built with `make rpm` and `make deb`, taking each runtime dependency from the distribution ([ADR 16](../../../docs/adr/0016-take-runtime-dependencies-from-the-distributions.md)).
It is split in two, so a machine that only plays games needs only the runtime, and the version that each package states is kept in step with the one in `pyproject.toml`.

The pull request that builds it adds `doskeep.spec`, `debian/`, the `Makefile` and `scripts/bump-version`, and edits [Releases](../../../CONTRIBUTING.md#releases) in the contributing guide.

## Acceptance criteria

### The packages

1. `doskeep` is the build kit: the `doskeep` command, the recipes and the profiles; `doskeep-runtime` holds the Python package, `doskeep-run` and `base.conf`, and makes `/usr/share/doskeep/games`.
   `doskeep` depends on the `doskeep-runtime` of the same version.
   Test: by hand: `make rpm` on Fedora 43 and `make deb` on Debian 13, then list each package's files and dependencies.
2. `doskeep-runtime` depends on the distribution's own Click, PyYAML and Typer, and on DOSBox Staging 0.82 or later, the first with the `cpu_cycles` setting the shipped recipes use: a requirement in the RPM, and a recommendation in the deb, since Debian 13 packages no DOSBox Staging.
   `doskeep` recommends Pillow and `7z`.
   Test: by hand: read `doskeep.spec` and `debian/control`.
3. The packages name Michał Bogusław Bożek, with the address the commits are authored with, as maintainer in `debian/control` and `debian/copyright`, and in the `%changelog` entry of `doskeep.spec`, which has no `Packager:` tag, as Fedora's packaging guidelines ask.
   Test: by hand: read the three files.
4. `make rpm` writes the RPMs to `build/RPMS/noarch/`, `make deb` writes the debs to `build/DEBS/`, `make clean` removes `build/`, and `make help` lists the targets.
   Test: by hand: run each target.

### Version and licence

5. The version is the same in its four homes: `pyproject.toml`, `doskeep.spec`, the `Makefile` and `debian/changelog`.
   Test: `tests/unit/test_release_metadata.py` `test_every_version_home_states_the_same_version`
6. WHEN cog bumps the version, THEN its pre-bump hook `scripts/bump-version` writes it into all four homes and dates the newest entries of `debian/changelog` and the spec's `%changelog`.
   Test: `tests/unit/test_release_metadata.py` `test_a_bump_updates_every_version_home`
7. IF the version is missing or not a plain `X.Y.Z`, GNU sed is missing, a home is missing, or a home's version line does not take the new version, THEN `scripts/bump-version` fails, and in the first three cases writes no home.
   Test: `tests/unit/test_release_metadata.py` `test_a_bump_refuses_a_missing_or_not_plain_version`, `test_a_bump_writes_no_home_without_gnu_sed`, `test_a_bump_writes_no_home_when_one_is_missing`, `test_a_bump_fails_when_a_version_line_does_not_take_the_version`
8. The licence is MIT in each place a packaging tool reads it, and the installed distribution is `doskeep` under MIT.
   Test: `tests/unit/test_release_metadata.py` `test_every_licence_home_states_mit`, `test_the_installed_distribution_is_doskeep_under_mit`, `test_the_licence_file_is_the_mit_licence`

## Out of scope

- Installing and running the packages in a clean system, which the container suites do.
- `NOTICE` and the icons' stanza in `debian/copyright`, which come later.
