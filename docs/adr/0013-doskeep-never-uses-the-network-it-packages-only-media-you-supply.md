# 13. doskeep never uses the network; it packages only media you supply

- Status: accepted
- Date: 2026-11-26
- Deciders: Michał Bogusław Bożek

## Context

doskeep packages games people own ([ADR 8](0008-build-distribution-packages-rather-than-extend-game-data-packager.md)).
The media is theirs: original diskettes or discs, an image they made of a disc, or a copy of an installation they kept.
Old media wears out, and a person whose disc no longer reads may be tempted to look for a copy online.

A tool that can download games is a downloader for games, whatever its documentation says it is for.
It cannot check that the person owns what it fetches, it ties each recipe to a host that may vanish or change, and it makes the project responsible for where those files come from.
A URL in a recipe also points at a site, which then becomes a recommendation.

A checksum in a recipe looks like a safeguard, but a person's own copy of a disc often differs from any image published elsewhere: another pressing, another release, an image made with another tool, a game patched or already installed.
Checking supplied media against one checksum would reject correct copies, and would only ever confirm that the copy matches a file someone else published.

## Decision

1. **doskeep never uses the network.**
   No module imports a network library, and a test checks this.
   Building, inspecting, validating and launching all work offline.
2. **The only way to give doskeep media is `--source`,** a directory, an archive or a disc image on the local machine; the build fails without it.
3. **Recipes hold no URLs to media and no checksums.**
   A recipe describes where a game's files sit and how to run them, and may hint at what media to supply.
   A recipe's homepage, which becomes the package's homepage, names a page about the game, such as its encyclopedia entry, never a place to get it.
4. **doskeep never checks supplied media against a published checksum.**
   It checks that the files a recipe needs are there, and reports clearly when they are not.

## Consequences

- doskeep cannot be used to fetch a game, so the project answers only for the packaging.
- A recipe stays valid as long as the game exists, whatever happens to any web site.
- A person whose media no longer reads must recover it themselves; doskeep does not help them find a copy.
- A wrong or incomplete copy is caught by missing files, or not until the game runs, rather than by a checksum.
- Adding any download path later needs a new ADR that supersedes this one.

## Options considered

- **An opt-in download, for media you own that no longer reads:** doskeep could not verify the ownership the option relies on, the recipe would name a download host, and the option would make doskeep a downloader for anyone who passes the flag.
- **Check supplied media against a published checksum:** rejects a person's correct copy whenever it differs from the published image, which is often, and confirms nothing about ownership.
- **Checksums as a warning only:** a warning that fires on most correct copies teaches people to ignore it.
- **URLs in recipes as information, never fetched:** each one still points readers at a host of game files, and goes stale.
