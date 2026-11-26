# Layer map

Direct-ownership map for the root [AGENTS.md](AGENTS.md); it leaves out every path a nearer `AGENTS.md` governs.

| Path | Responsibility |
| --- | --- |
| `src/doskeep/` | The Python package |
| `tests/unit/` | The pytest unit suite |
| `scripts/` | Repository scripts the mise tasks run: `changelog` (writes `CHANGELOG.md` at a release) with its template `changelog.tera`, `check-changelog` (the changelog gate), `check-signoff` (the sign-off half of the commit gate) and `shell-files` (the shell scripts to lint) |
| `docs/` | Documents for people: decision records in `adr/`, what doskeep does now in `reference/` |
| `changes/` | Working material, one folder per change, finished ones in `done/` |
| `mise.toml` | Exact tool pins and every task; the single entry point for the gates |
| `mise.lock` | Downloads and checksums for each pin, written by `mise lock` |
| `pyproject.toml` | Package metadata, the `doskeep-run` entry point, dependency bounds, basedpyright and pytest settings; one of the version homes |
| `uv.lock` | Locked Python dependencies, written by `uv lock` |
| `ruff.toml` | Lint and format rules; the scoped `T201` ignore for the launcher's adapter must not widen |
| `cog.toml` | Commit check, version bump hooks and the hooks that make the release commit |
| `lefthook.yml` | The optional git hooks; lefthook is the only owner of `.git/hooks` |
| `.rumdl.toml` | Markdown lint and format: one sentence per line, `CHANGELOG.md` excluded |
| `lychee.toml` | Link check settings: a heading a link names must exist, hidden paths count, `CHANGELOG.md` is skipped; the self-link exclusion goes once the repository is public |
| `.gitleaks.toml` | Secrets scan settings; an exemption is narrow and says why |
| `.shellcheckrc` | shellcheck reads every script as bash at style severity, with each optional check enabled by name |
| `.editorconfig` | Encoding, indentation and the shfmt dialect |
| `.gitattributes` | LF line endings and binary markers |
| `.gitignore` | Build output, caches, game media and local overrides stay out of git |
| `CHANGELOG.md` | Release notes in the Keep a Changelog form, written by `scripts/changelog` from the commits at each release; created by the first release, never edited by hand, and it is left out of the Markdown checks |
| `README.md` | What doskeep is and its status |
| `CONTRIBUTING.md` | How people and agents set up, run the gates, write, commit, release, file issues, open pull requests and propose recipes |
| `LICENSE` | MIT |
