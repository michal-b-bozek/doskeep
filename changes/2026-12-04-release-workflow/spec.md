# Release workflow

Publish doskeep's own packages, `doskeep` and `doskeep-runtime`, as RPM and deb files on a GitHub Release for each release tag, once the maintainer approves, as [ADR 18](../../docs/adr/0018-publish-doskeeps-packages-as-release-files.md) decides.
The packages published are the ones the container suites built, installed and tested.

On GitHub, set up outside the repository: the `release` environment has the maintainer as its required reviewer and takes deployments only from `v*` tags and from `main`; only admins may create a `v*` tag, and nobody may move or delete one; Releases are immutable once published.

## Acceptance criteria

### The suites hand out what they tested

1. WHEN `tests/container/run <distro> <outdir>` is given an empty directory, THEN, once every step has passed, the suite's last step copies the two packages it built and installed there: `doskeep-<v>-1.fc43.noarch.rpm` and `doskeep-runtime-<v>-1.fc43.noarch.rpm` from Fedora, `doskeep_<v>_all.deb` and `doskeep-runtime_<v>_all.deb` from Debian.
   Test: by hand: run `tests/container/run fedora <dir>` and `tests/container/run debian <dir>` with an empty `<dir>` each, and list each directory.
2. WHEN no output directory is given, THEN the suites behave as before and nothing leaves the container; step 19 says so.
   Test: `mise run test:container` and `mise run test:container:deb`, step 19.
3. IF the output directory is missing, not a directory, not empty, or its path holds `:` or `,`, THEN the driver exits 2, names the directory, and starts no container.
   Test: by hand: run `tests/container/run fedora` with a missing path and with a non-empty directory, and check the status and message.
4. IF a step fails, THEN no package is copied to the output directory, since the copy is the last step.
   Test: by hand: read `main` in `tests/container/in-fedora` and `tests/container/in-debian`.
5. The output directory is the only writable mount, at `/out`, with the same private SELinux label as the checkout's copy.
   Test: by hand: read `tests/container/run`.

### Release notes

6. WHEN `scripts/release-notes <version>` runs, THEN it prints the body of `CHANGELOG.md`'s `## [<version>] - <date>` section, without its heading, the next section, or the reference links at the bottom.
   Test: `tests/unit/test_release_notes.py` `test_the_section_is_printed_without_its_heading`, `test_the_next_sections_heading_is_not_included`, `test_the_reference_links_are_not_included`
7. IF the changelog has no section for the version, or the section is empty, THEN it exits 65 and says which; IF the version is not plain `X.Y.Z` or the arguments are wrong, THEN it exits 2; IF the changelog cannot be read, THEN it exits 66.
   Test: `tests/unit/test_release_notes.py` `test_a_missing_version_fails`, `test_a_missing_version_names_the_version`, `test_an_empty_section_fails`, `test_a_wrong_argument_is_refused`, `test_a_missing_changelog_fails`
8. The changelog holds notes for the version `pyproject.toml` states.
   Test: `tests/unit/test_release_notes.py` `test_the_shipped_changelog_has_notes_for_the_current_version`

### The workflow

9. WHEN a tag `v*` is pushed, THEN `.github/workflows/release.yml` runs for that tag; WHEN it is started by hand from `main` with a `tag` input, THEN it runs for the named tag, and the suites check out that tag, not `main`.
   Test: by hand: run the workflow on v0.1.0 with `gh workflow run release.yml --ref main -f tag=v0.1.0`, and read the suite jobs' checkout step.
10. IF the tag is not `vX.Y.Z`, does not exist, is not on `main`, differs from the version in `pyproject.toml` at the tag, or has no notes in its changelog, THEN the check job fails and nothing else runs.
    Test: by hand: dispatch the workflow with the tag `v0.0.9`, which does not exist, and check that the check job fails and the suites do not start.
11. The publish job runs only once the check and both suites have passed and the maintainer has approved it in the `release` environment.
    Test: by hand: in the v0.1.0 run, check that publish waits for "Review deployments" until approved.
12. IF the downloaded files are not exactly the four packages for the tag's version, THEN publish fails before writing anything; a game package is never published.
    Test: by hand: read the publish job's packages step.
13. WHEN publish runs, THEN it creates the Release for the tag in one step, titled `doskeep <version>`, with the release notes, the four packages and `SHA256SUMS`, and each package carries a build provenance attestation.
    Test: by hand: run the workflow on v0.1.0 with `workflow_dispatch`, approve, and check the Release has the four packages, `SHA256SUMS` and passing `sha256sum -c SHA256SUMS` and `gh attestation verify <file> --repo michal-b-bozek/doskeep` for each package.
14. IF a Release for the tag already exists, THEN the check job fails and nothing else runs; publish checks again before it attests anything, so a refused run writes nothing.
    Test: by hand: after v0.1.0 is published, dispatch the workflow for v0.1.0 again, and check that the check job fails and no job after it runs.
15. The workflow's token has no permissions by default; only publish may write, with `contents`, `id-token` and `attestations`; every checkout sets `persist-credentials: false`, every action is pinned by commit, every job has a timeout, and runs for one tag never cancel each other.
    Test: `mise run lint` (actionlint and `zizmor --pedantic`), and by hand: read `release.yml`.

### Documentation

16. CONTRIBUTING.md's Releases says what happens after the push, how to approve, and what to do when publishing fails; the README and the tutorial give the install path from the Releases page and how to verify a download; SECURITY.md says how to verify one.
    Test: by hand: read the pages.

## Out of scope

- A package repository, such as COPR or apt, and GPG signatures (ADR 18).
- Packages for other distributions or releases than Fedora 43 and Debian 13.

## Open questions

- None; the folder moves to `done/` once v0.1.0 has been published and criteria 9 to 14 checked by hand.
