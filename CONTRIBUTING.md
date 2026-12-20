# Contributing to doskeep

doskeep is selfware: written for my own machines and shared as-is, with no support and no roadmap (see the [README](README.md)).
Ideas and recipes are welcome through the Proposal [issue form](https://github.com/michal-b-bozek/doskeep/issues/new/choose), and bugs through the Bug report form; they are read when there is time.
There is no form for questions: the [documentation](docs/README.md) is the support.
If you need it to work differently sooner, you are welcome to fork it, as the [MIT licence](LICENSE) allows.

This guide covers set-up, the gates, writing, commits, releases, issues, pull requests, proposing a recipe, and keeping doskeep vendor-neutral.
Report security problems privately, as [SECURITY.md](SECURITY.md) explains, not in an issue.

## Before you start

Read the [decision records](docs/adr/README.md) and the [reference pages](docs/reference/README.md) that a change touches before you design it.
A change that fits the accepted decisions needs no new one.
A new or reversed decision, or a new command, setting or file format, needs a new decision record or a change to an accepted one, as [ADR 1](docs/adr/0001-record-architecture-decisions.md) says.
A change's spec, test plan and research go in a folder under `changes/`, as [changes/README.md](changes/README.md) says.
For a larger change, open an issue first, so the approach can be agreed before you write the code.

By contributing, you agree that your work is licensed under the [MIT License](LICENSE), and you state it with a sign-off on every commit (see [Sign-off](#sign-off)).

## Set up

You need git and [mise](https://mise.jdx.dev/getting-started.html) 2026.10.3 or later.
mise installs the exact tool versions pinned in `mise.toml`, Python and uv included, and runs every gate as a task.

```sh
mise trust
mise install
mise run setup
```

`mise run setup` creates the virtual environment from `uv.lock`.

mise reads `mise.toml` only after `mise trust`.
With mise's `paranoid` setting, every change to `mise.toml` takes the trust away again.
So run `mise trust` after a pull or checkout that changes `mise.toml`.

## Run the gates

```sh
mise run check
```

This runs every gate, as CI does.
`mise run <gate>` runs one gate, and `mise tasks` lists every task.

| Task | Checks |
| --- | --- |
| `lint` | Python (ruff), shell scripts (shellcheck), Markdown (rumdl) and workflows (actionlint, zizmor) |
| `format:check` | the format of Python, shell scripts and Markdown |
| `typecheck` | basedpyright in strict mode |
| `test` | the unit tests |
| `docs:check` | links in the Markdown, YAML and TOML files; needs the network |
| `secrets` | gitleaks over the git history |
| `changelog:check` | the changelog's sections, Security included, and the **BREAKING:** marker and **Migration:** note, rendered from a throwaway repository |
| `commits` | commit headers, sign-off, and no fixup or merge commits |

`mise run format:fix` rewrites the files the format checks would change.

CI runs the gates and both container suites on every pull request and every push to `main`, on Linux.
A pull request merges only when CI passes.

### Container suites

```sh
mise run test:container
mise run test:container:deb
```

Each suite builds doskeep's own packages in a fresh Fedora 43 or Debian 13 container, with rootless podman, and installs them.
The Fedora task then installs those exact RPMs in a fresh Fedora 45 container too, to verify that they survive a Python minor-version upgrade.
It then builds and installs made-up games with the installed `doskeep`, and checks the result.
The Fedora suite also runs DOSBox Staging with no window, under `SDL_VIDEODRIVER=offscreen`.
The suites need the network and take a few minutes, so `check` leaves them out.
Run them after a change to packaging, the launcher or the DOSBox settings.

`tests/container/run fedora <dir>` and `tests/container/run debian <dir>`, given an empty directory, copy the two doskeep packages the suite built and installed into it once every step has passed; the release workflow publishes those.

Whether a game plays is checked by hand on a desktop, because nothing looks at what DOSBox draws.

### Optional git hooks

```sh
mise run hooks:install
```

lefthook then scans staged changes for secrets before a commit, checks each commit message, and runs `mise run check` before a push.
The hooks save a round trip to CI, but they are only a convenience.
CI is the authority, and no rule lives only in a hook.
lefthook is the only tool that writes `.git/hooks`, so do not also run `cog install-hook`.

cocogitto needs a git identity: `cog` stops with a panic, not an error message, when `user.name` or `user.email` is unset.

## Writing

- Markdown has one sentence per line, never wrapped.
  Shorten a long sentence rather than break it; `mise run format:fix` reflows it.
- Python follows the ruff and basedpyright settings in `ruff.toml` and `pyproject.toml`.
- Every source or data file that doskeep installs carries an `SPDX-License-Identifier: MIT` line near its top, as [ADR 3](docs/adr/0003-licence-and-contributions.md) says.
  That means the Python sources, the recipes and their icons, `data/base.conf` and the profiles.
- Shell scripts are bash, with `set -euo pipefail`, and pass shellcheck and shfmt.
- Examples use invented data, such as `example.com`.
  Recipes and tests never need real game data.

## Commits

Commits are the record of the project: reviewers read each one, and the reason for a change belongs in its message.

- Make each commit one logical change that leaves the gates passing.
- Write the header in the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) form `type(scope): summary`: at most 72 characters, in the imperative, with no full stop at the end.
  The types are `feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`, `chore` and `revert`.
  The scope is an area, such as `cli`, `loader`, `packaging`, `adr` or `ci`.
  Leave it out when a change spans areas.
- In the body, say why, wrapped at 72 characters.
- Give a change that users will notice the type `feat`, `fix` or `perf`.
- Mark a breaking change with `!` after the scope, and with a `BREAKING CHANGE:` footer saying how to migrate.
  The changelog prints that footer as the item's **Migration:** paragraph.
  A breaking change is one that makes something users, scripts or recipes rely on stop working as before.
  Removing a public surface, such as a flag or a recipe field, is a breaking change: type it `feat!`, as in `feat(cli)!: remove the --foo flag`.
- Give a fix for a security problem the scope `security`, as in `fix(security): refuse archive members that leave the game folder`.
- Add a `Co-authored-by:` trailer for each other author, human or tool.
- A commit that adds, changes or removes a public surface says so in footer lines in its trailer block, before any `Co-authored-by:` and `Signed-off-by:` lines.
  Each line starts `added:`, `changed:` or `removed:`, followed by what the commit touches.
  A public surface is anything that users, scripts or recipes rely on by name: commands, subcommands and flags, `DOSKEEP_*` settings, file formats and installed paths, package names, recipe ids, profiles and mise tasks.
  Every commit that touches one needs such a line, so that reviewers can check the diff against it.
  Keep each line under 72 characters, and write several lines rather than one long one.
- Link only to public pages that last.

The `commits` gate checks each header with cocogitto.
It checks each sign-off, and that there are no fixup or merge commits, with `scripts/check-signoff`.
Reviewers check the rest.

The gate checks every commit on `HEAD`.
To check only some commits, as CI does for a pull request, set `DOSKEEP_RANGE` to a revision range, such as `origin/main..HEAD`:

```sh
DOSKEEP_RANGE=origin/main..HEAD mise run commits
```

### Sign-off

Every commit carries a `Signed-off-by:` trailer, with your name and the email that git records as the commit's author.
It states that you may submit the work under its licence ([Developer Certificate of Origin](https://developercertificate.org/)).
`git commit -s` adds it.

## Releases

The maintainer makes a release on an up-to-date `main` with no uncommitted changes:

```sh
mise run release:dry-run
mise run release
git push --atomic origin main vX.Y.Z
```

`mise run release:dry-run` shows the next version and the changelog, with the new entries under Unreleased, and writes nothing.
`mise run release` runs every gate, then cocogitto picks the version from the commits since the last tag and writes it into its four files.
It also dates the newest entry of `debian/changelog` and of `doskeep.spec`'s `%changelog` with the release day.
It then runs `uv lock`, which refreshes the copy in `uv.lock`.
The hook that writes the version, `scripts/bump-version`, takes only a plain `X.Y.Z` version and needs GNU sed and date, so releases are made on Linux.
It stops the release before cocogitto commits when a file's version line did not take the new version.
Then `mise run release` writes `CHANGELOG.md`, through cog's post-bump hooks and `scripts/changelog`, and leaves a `chore(version): vX.Y.Z` commit with a sign-off and a tag `vX.Y.Z`.
It pushes nothing, so read the commit and the changelog before you push them together.
If it fails before cocogitto makes its commit, discard the version files its hooks changed with `git restore --staged --worktree -- pyproject.toml doskeep.spec Makefile debian/changelog uv.lock`, fix the cause, and run it again.
If it fails after cocogitto has made the commit, the commit has no sign-off: remove it and its tag with `git tag -d vX.Y.Z && git reset --hard HEAD~1`, fix the cause, and run it again.

### Publishing the packages

The pushed tag starts the release workflow, `.github/workflows/release.yml`, which publishes doskeep's own packages as [ADR 18](docs/adr/0018-publish-doskeeps-packages-as-release-files.md) decides.
It checks the tag: `vX.Y.Z`, on `main`, the version in `pyproject.toml`, and a section in `CHANGELOG.md`.
It then runs both container suites on the tag, each of which hands out the two packages it built, installed and tested.
The publish job then waits for the maintainer's approval in the `release` environment.
Approve it on the run's page in Actions, under Review deployments, once both suites have passed; `gh run watch` follows the run, and `gh run view <id>` gives its page.
Once approved, it writes `SHA256SUMS`, attests the four packages, and creates the Release for the tag with the changelog's section as its notes.

Only doskeep's own packages are published: never a game package, and never anything holding game data.

If a check or a suite fails, fix the cause; if the failure had nothing to do with the tag, such as the network, re-run the failed jobs from the run's page.
To publish a tag the workflow did not run for, such as one older than the workflow, start it by hand from `main`:

```sh
gh workflow run release.yml --ref main -f tag=vX.Y.Z
```

A published Release cannot change, and the workflow fails if one already exists for the tag.
So a Release that went out wrong is not edited or replaced: fix the cause and make a new patch release.

`CHANGELOG.md` is written from the commit headers, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) form, and never edited by hand.
A `feat` commit is listed under Added, `perf` under Changed, `fix` under Fixed, and `fix(security)` under Security alone; the other types are left out.
A breaking change, whatever its type or scope, is listed only under Changed, before the rest, marked **BREAKING:**.
Its `BREAKING CHANGE:` footer follows as a paragraph of its own, opened by **Migration:**.
The first release creates the file.

## Issues

An issue carries one status label at a time.
The labels say where an issue stands.
They promise no timetable.

| Label | Meaning |
| --- | --- |
| `triage` | New, and not looked at yet |
| `backlog` | Accepted, but not ready to start |
| `todo` | Ready: someone could start without more questions |
| `in progress` | Someone is working on it |

A new issue gets `triage`, and its kind, `bug` or `proposal`, from the form it was opened with.
A finished issue loses its status label, and is closed with a comment saying what was done.

## Pull requests

- Rebase your branch on the latest `main`, rather than merging `main` into it.
- Push each review fix as a fixup commit for the commit it fixes, with `git commit -s --fixup=<commit>`.
  Once the reviewers approve, fold the fixups in with `git rebase --autosquash origin/main`.
  The commit gate fails while a fixup commit remains.
- `main` takes rebase merges only.

## Proposing a recipe

New recipes are welcome, as an issue or a pull request.
A recipe proposed through the issue form must meet every rule in the list below except the last two, its own icon and the README row, which only a pull request needs.
[Write a recipe](docs/how-to/write-a-recipe.md) shows how to make one, and the [recipe reference](docs/reference/recipes.md) describes every field.

A recipe in the repository must:

- work with the game's media as it was sold, such as the original CD-ROM or the installed directory, with no change to the game's files;
- start with the line `# SPDX-License-Identifier: MIT`, then, in place of the draft's header comment, a comment that says which release it was checked against, and how `exec`, `workdir` and `marker` were checked, such as with `doskeep inspect`;
- have a `source.hint` that says what media to supply;
- have the game's Wikipedia entry as its `homepage`;
- be at least `builds`: someone has built a package from it;
- set `maturity` to what was actually tried: `plays` or `verified` only after a person has played the game, named in `provenance.verified-by`;
- have its own icon, as below;
- add a row for the game to the [Tested games](README.md#tested-games) table in the README, naming the media, the result and the distribution it was tested on.

The icon is `icon.svg`, in the recipe's folder beside `recipe.yaml`, and must:

- be original artwork under the MIT licence, with an `SPDX-License-Identifier: MIT` comment and, on the next line, `LICENSE`'s copyright line in an XML comment, as `recipes/dune/icon.svg` has it; a test compares the two;
- take nothing from the game: no box art, logo, screenshot or sprite, traced or copied;
- draw any lettering with letter outlines from a font under the SIL Open Font License, credited in [NOTICE](NOTICE): a new font needs an entry there, the two comments below, and its notice lines in the comment of the `recipes/*/icon.svg` stanza in `debian/copyright`, laid out as below;
- be an SVG of 128 by 128 pixels;
- meet the rules for a [recipe's own icon](docs/reference/recipes.md#icons).

To get letter outlines, set the text in the font in a vector editor, then convert it to paths, as Inkscape's Path → Object to Path does.
An icon with lettering names its font in a comment of exactly this form, with the font's name in place of `<Font>`.
On the next line, a second comment gives the font's notice lines from NOTICE, in order, joined by spaces, in place of `<notice lines>`:

```xml
<!-- Letter outlines from <Font>, SIL Open Font License 1.1. -->
<!-- <Font>: <notice lines> -->
```

A font's notice lines are its copyright notice, word for word from the font's licence.
`recipes/polanie/icon.svg` has `<!-- Kurale: Copyright 2013 The Kurale Project Authors (edu@tipo.net.ar) -->`, and a test compares the lines with NOTICE.

In NOTICE, lay out a new font as Kurale is, with its notice lines indented two spaces, and a continuation line, such as one starting `with Reserved`, indented four:

```text
- Kurale.
  Copyright 2013 The Kurale Project Authors (edu@tipo.net.ar)
```

In the Comment of `debian/copyright`'s `recipes/*/icon.svg` stanza, lay it out as Kurale is, with its notice lines indented one space, and a continuation line indented two:

```text
 .
 Kurale.
 Copyright 2013 The Kurale Project Authors (edu@tipo.net.ar)
```

A test compares that Comment's notice lines with NOTICE.

A purely pictorial icon has neither the comment nor an entry in NOTICE.
Lettering may echo the colours and kind of letters of the game's logo, but must not copy the logo's letter shapes.

Never include any of the game's files, and never link to a place to download the game.

To propose a recipe as a pull request, for a game with the id `mygame`:

1. Add `recipes/mygame/recipe.yaml` and `recipes/mygame/icon.svg`, a row for each in `recipes/AGENTS.md`'s ownership table, the README row and, for a new font, the NOTICE entry and its notice lines in the comment of the `recipes/*/icon.svg` stanza in `debian/copyright`.
   Add `mygame` to `test_the_shipped_games_are_exactly_these` in `tests/unit/test_shipped_recipes.py`.
2. Run `mise run check`.
3. Commit them together with `git commit -s`, with the header `feat(recipes): add mygame`.
   Put the footer line `added: recipe mygame` in the trailer block, before any `Co-authored-by:` and `Signed-off-by:` lines.

## Keep doskeep vendor-neutral

doskeep holds nothing specific to a private organisation: no internal names, hosts, emails, products or ids in files, commit messages, or branch and tag names.
Never copy text from private notes into the tree; write it again in your own words.
