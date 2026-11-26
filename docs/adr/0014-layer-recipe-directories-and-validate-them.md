# 14. Layer recipe directories, and validate them

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep ships a few recipes, and people will write their own: for a game nobody else has, for a release that differs from the shipped recipe's, or while drafting one to contribute.
A recipe can be checked only by someone holding the media, so the realistic collection is a small, trusted set in the repository plus whatever each person keeps for themselves.
Keeping a recipe of your own must not cost you the packaged ones, or the only way to add a game becomes a fork of the repository.

A search path has a classic failure: if a setting adds directories and one of them is mistyped, the typo contributes nothing, and the tool carries on with the packaged recipes.
Someone who believes they are testing their own recipe would be testing the shipped one.
Two directories can also define the same id, so which one wins must be obvious.

## Decision

1. **`DOSKEEP_RECIPE_DIR` adds directories to the packaged ones,** searched before them.
   It may name several, separated by `:`, searched in the order given.
2. **Each recipe is a folder named after its id,** `<id>/recipe.yaml`, with its optional icon beside it as `<id>/icon.svg`, and doskeep refuses a recipe whose folder name differs from its `id`.
   A game's files stay together, every recipe file has the same fixed name, and a game can gain more files later without a new naming rule.
   So the id names one folder in each directory, and `RECIPE` on the command line is an id or a path to a recipe.
   The first directory that holds the folder wins, so your recipe overrides a packaged one by having the same id, and so the same folder name.
   `doskeep list` reports a folder with no `recipe.yaml`, and a loose `.yaml` file, rather than skipping them in silence.
3. **A path that is not a directory is an error.**
   doskeep stops and names the path rather than falling back to the packaged recipes.
4. **`doskeep list` shows every recipe it can see, grouped by directory in precedence order,** so a reader can see which definition `build` would use.
5. The setting is machine configuration, so it is an environment variable, not a command-line option.

## Consequences

- A private recipe directory adds to the shipped recipes, with yours winning on a collision.
- Finding a recipe by id needs no recipe to be loaded, and a recipe that claims an id other than its folder's name never hides another recipe.
- A mistyped path fails at once, with the path quoted.
- `doskeep list` can show the same id twice, from different directories; the first one listed is the one that counts.
- The setting affects only commands that read recipes; launching an installed game reads none, so the launcher ignores it.

## Options considered

- **The setting replaces the packaged directories:** a wrong path is impossible to miss, but keeping one private recipe hides every shipped one.
- **Copy the packaged recipes into your own directory:** every person's copy becomes a fork that never receives a fix.
- **Layer, and accept the silent typo:** the failure the replacing option prevented comes back.
- **Find a recipe by the `id` inside it, whatever the file is called:** every lookup must load every file, and two files in one directory could claim the same id.
- **One file per recipe, `<id>.yaml`, with its icon as `<id>.svg` beside it:** a game's files are spread across a shared directory by name, two suffixes must be checked, and each new kind of file needs its own naming rule.
- **Two settings, one to add and one to replace:** two spellings of one idea, where the difference is invisible where they are used and the wrong one is silently wrong.
- **A command-line option for each run:** every build and list would need it, and forgetting it once tests the wrong recipe.
