# Python-ABI-independent Fedora RPMs

Implemented 2026-12-21; not maintained: the code and its tests are current.

Make doskeep's own Fedora RPMs (`doskeep` and `doskeep-runtime`) independent of Fedora's Python minor version so `dnf system-upgrade` does not erase `doskeep-runtime`, `doskeep` and every installed game package when Fedora upgrades Python (as happened on Fedora 44 to 45, Python 3.14 to 3.15).
Also keep the CLI and launcher working under Typer 0.29, which Fedora 45 ships.

## Acceptance criteria

### Packaging

1. `doskeep-runtime`'s RPM installs the `doskeep` Python package and its `.dist-info` metadata under `/usr/share/doskeep/lib/`, not under `/usr/lib/python*/` or `/usr/lib64/python*/`, as [docs/reference/layout-and-configuration.md](../../../docs/reference/layout-and-configuration.md#installed-layout) records and [ADR 18](../../../docs/adr/0018-publish-doskeeps-packages-as-release-files.md)'s 2026-12-20 amendment decides.
   Test: `mise run test:container`, step 4
2. Neither `doskeep` nor `doskeep-runtime` requires `python(abi)` or any minor-versioned `python3.<N>dist(...)` capability; `doskeep-runtime` requires `python3 >= 3.13`, `python3dist(click) >= 8.1.7`, `python3dist(pyyaml) >= 6.0.2`, `python3dist(typer) >= 0.15.2` and `dosbox-staging >= 0.82`, matching `pyproject.toml`.
   Test: `tests/unit/test_release_metadata.py` `test_doskeep_spec_declares_versionless_python_requirements_matching_pyproject`, and `mise run test:container`, step 4
3. `doskeep.spec` sets `Release: 1` with no `%{?dist}` tag, so `make rpm` produces `doskeep-<version>-1.noarch.rpm` and `doskeep-runtime-<version>-1.noarch.rpm`.
   Test: `tests/unit/test_release_metadata.py` `test_doskeep_spec_declares_versionless_python_requirements_matching_pyproject`, and `mise run test:container`, step 3
4. WHEN the RPMs built on Fedora 43 (Python 3.14) are installed on Fedora 45 (Python 3.15), THEN they install without dependency errors and pass the full Fedora end-to-end suite, including building, installing and running games.
   Test: `mise run test:container` (Fedora 43 build and suite, then Fedora 45 `--from` install suite), and by hand on 2026-12-20: local Fedora 45 host installed the rebuilt RPMs and reinstalled existing game packages with saves intact

### Typer 0.29 compatibility

5. `doskeep build --format` accepts `rpm` and `deb` and rejects any other value with exit status 2 under both Typer 0.15 (Debian 13) and Typer 0.29 (Fedora 45), without passing the removed `click_type` keyword to `typer.Option`.
   Test: `tests/unit/test_cli.py` `test_format_option_choices_match_supported_package_formats`, `test_a_usage_error_exits_2`, and `mise run test:container`, step 4 (Fedora 45)
6. IF a command receives an unknown option or invalid argument under Typer 0.29 (which bundles Click under `typer._click`) or Typer 0.15, THEN it prints Click's plain usage error and exits 2 rather than reporting an unexpected error with exit 1; IF an abort occurs, THEN it prints `<program>: aborted` and exits 1.
   Test: `tests/unit/test_command.py` `test_typers_bundled_click_exception_is_shown_and_returns_its_exit_code`, `test_typers_own_abort_class_reports_aborted`, and `mise run test:container`, step 4 (Fedora 45)
7. `doskeep --help` and `doskeep-run --help` render plain text without Rich markup or escaped `[required]` under both Typer 0.15 and Typer 0.29.
   Test: `mise run test:container`, step 4 (Fedora 43 and 45), and `mise run test:container:deb`, step 4

### Workflows and documentation

8. CI and the release workflow build doskeep's RPMs on Fedora 43, test them there, and also install and test those same RPMs on Fedora 45 before publishing `doskeep-<version>-1.noarch.rpm` and `doskeep-runtime-<version>-1.noarch.rpm`.
   Test: `mise run lint` (actionlint and `zizmor --pedantic`), and by hand on 2026-12-21: CI run 50735968561 passed on `main` (`02b484f`) and Release run 50735968569 built and tested `v0.1.1` on Fedora 43, Fedora 45 and Debian 13, then published `doskeep-0.1.1-1.noarch.rpm`, `doskeep-runtime-0.1.1-1.noarch.rpm`, `doskeep_0.1.1_all.deb`, `doskeep-runtime_0.1.1_all.deb` and `SHA256SUMS` with attestations
9. `README.md`, `docs/tutorials/getting-started.md`, `docs/reference/layout-and-configuration.md`, `CONTRIBUTING.md` and `tests/AGENTS.md` reflect the distro-independent RPM names, `/usr/share/doskeep/lib/`, and Fedora 43+ support.
   Test: by hand on 2026-12-20: read all five pages and ran `mise run docs:check` and `mise run lint`

## Out of scope

- Setting up a COPR or other RPM repository (still left to a possible later ADR, per [ADR 18](../../../docs/adr/0018-publish-doskeeps-packages-as-release-files.md)).
- Changing Debian packaging: `dh_python3` already installs into version-independent `/usr/lib/python3/dist-packages/`.
- Removing `%{?dist}` from locally built game RPMs (`src/doskeep/packaging/rpm.py`), which carry no Python ABI dependency and survive Fedora upgrades once `doskeep-runtime` does.
