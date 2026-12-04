# Layer map

Direct-ownership map for the root [AGENTS.md](AGENTS.md); it leaves out every path a nearer `AGENTS.md` governs.

| Path | Responsibility |
| --- | --- |
| `scripts/` | Repository scripts the mise tasks run: `bump-version` (the release's hook that writes the version into all four homes in one call and dates the newest changelog entries), `changelog` (writes `CHANGELOG.md` at a release) with its template `changelog.tera`, `check-changelog` (the changelog gate), `check-signoff` (the sign-off half of the commit gate), `release-notes` (prints a release's section of `CHANGELOG.md` for the release workflow) and `shell-files` (the shell scripts to lint) |
| `docs/` | Documents for people: the landing page `README.md`, `tutorials/`, `how-to/`, `explanation/`, decision records in `adr/`, and what doskeep does now in `reference/` |
| `changes/` | Working material, one folder per change, finished ones in `done/` |
| `mise.toml` | Exact tool pins and every task; the single entry point for the gates |
| `mise.lock` | Downloads and checksums for each pin, written by `mise lock` |
| `pyproject.toml` | Package metadata, entry points, dependency bounds, basedpyright and pytest settings |
| `uv.lock` | Locked Python dependencies, written by `uv lock` |
| `ruff.toml` | Lint and format rules; the scoped `T201` ignore for the two adapters and `command.py` must not widen |
| `cog.toml` | Commit check, version bump hooks and the hooks that make the release commit |
| `lefthook.yml` | The optional git hooks; lefthook is the only owner of `.git/hooks` |
| `.github/ISSUE_TEMPLATE/` | Issue forms; each starts an issue at `triage` |
| `.github/pull_request_template.md` | What a pull request author confirms: commit form and sign-off, passing gates, ADRs and reference pages kept current, no game data, honest recipe maturity, vendor neutrality |
| `.github/CODEOWNERS` | The maintainer reviews every path |
| `.github/workflows/ci.yml` | CI: the commit gate, the other gates and both container suites, on every pull request and push to `main`; actions pinned by commit |
| `.github/workflows/release.yml` | Release: on a `v*` tag, or by hand from `main` for a named tag, checks the tag, runs both container suites, and once the maintainer approves in the `release` environment publishes the four packages they tested, with `SHA256SUMS` and attestations; actions pinned by commit |
| `.rumdl.toml` | Markdown lint and format: one sentence per line, `CHANGELOG.md` excluded |
| `lychee.toml` | Link check settings: a heading a link names must exist, hidden paths count, `CHANGELOG.md` is skipped; the self-link exclusion goes once the repository is public |
| `.gitleaks.toml` | Secrets scan settings; an exemption is narrow and says why |
| `.shellcheckrc` | shellcheck reads every script as bash at style severity, with each optional check enabled by name |
| `.editorconfig` | Encoding, indentation and the shfmt dialect |
| `.gitattributes` | LF line endings and binary markers |
| `.gitignore` | Build output, caches, game media and local overrides stay out of git |
| `CHANGELOG.md` | Release notes in the Keep a Changelog form, written by `scripts/changelog` from the commits at each release; created by the first release, never edited by hand, and it is left out of the Markdown checks |
| `README.md` | What doskeep is, quick start and where to go next; links into `docs/` rather than repeating it |
| `CONTRIBUTING.md` | How people and agents set up, run the gates, write, commit, release, file issues, open pull requests and propose recipes |
| `doskeep.spec` | The RPM spec for doskeep itself; no `Packager:` tag |
| `debian/` | Debian packaging for doskeep itself (`doskeep`, `doskeep-runtime`) |
| `Makefile` | `make rpm` and `make deb` for doskeep's own packages only |
| `SECURITY.md` | How to report a vulnerability privately |
| `NOTICE` | Notices of third-party material, one entry per source of copied or adapted text or code, or of font outlines used in artwork; shipped in doskeep's own packages |
| `LICENSE` | The MIT licence for doskeep; third-party material listed in `NOTICE` keeps its own |
