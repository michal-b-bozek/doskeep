# Shipped recipes

Implemented 2026-11-26; not maintained: the code and its tests are current.

doskeep ships its first three recipes: Dune, a CD-ROM game whose own installer runs on first launch, and Dune II and Polanie, games with no installer, given as directories.
Dune needs two OPL2 chips, which makes `dualopl2` the first named profile ([ADR 15](../../../docs/adr/0015-name-dosbox-profiles-composed-at-build-time.md)), and each recipe has its own icon, original artwork under doskeep's MIT licence ([ADR 3](../../../docs/adr/0003-licence-and-contributions.md)).

The pull request that builds it adds `recipes/AGENTS.md` and `data/profiles/README.md`, whose rules for profiles the criteria point to, and makes ADR 3 and `CONTRIBUTING.md` say that every installed source or data file carries an SPDX header.

## Acceptance criteria

### The recipes

1. doskeep ships exactly `dune`, `dune2` and `polanie`, each a folder `recipes/<id>/` holding `recipe.yaml` and `icon.svg`, and `recipes/` holds nothing else but `AGENTS.md`.
   Test: `tests/unit/test_shipped_recipes.py` `test_the_shipped_games_are_exactly_these`, `test_every_shipped_file_is_a_recipe_or_its_icon`
2. Dune is a `disc` game whose installer runs on first launch and which names the `dualopl2` profile; Dune II and Polanie are `tree` games.
   Each recipe's paths, installer and marker are checked against real media with `doskeep inspect`, never taken from memory.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_loads`; by hand: `doskeep inspect` on the maintainer's media for each game, recorded in a comment at the top of its recipe.
3. Each recipe loads, has a `source.hint`, and has the game's Wikipedia entry as its homepage: `https://en.wikipedia.org/wiki/Dune_(video_game)`, `https://en.wikipedia.org/wiki/Dune_II` and `https://en.wikipedia.org/wiki/Polanie_(video_game)`.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_loads`
4. Each recipe is marked `maturity: builds`: a package has been built from it, and none claims that anyone has played it.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_loads` for a maturity of at least `builds`; by hand: read the three recipes for `maturity: builds` and no `provenance`.

### DOSBox settings

5. Each recipe sets its CPU speed with `cpu_cycles` and `cpu_cycles_protected = auto`, never `cycles`, and no profile and not `base.conf` sets a CPU speed.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_sets_its_speed_with_cpu_cycles_not_cycles`, `test_no_shipped_profile_sets_a_cpu_speed`, `test_base_conf_is_clean_and_sets_no_cycles`
6. The profiles shipped are exactly the ones the shipped recipes name, and neither a recipe nor a profile repeats a `base.conf` setting with the same value, as [the profile rules](../../../data/profiles/README.md#rules) say.
   Test: `tests/unit/test_shipped_recipes.py` `test_the_shipped_profiles_are_exactly_the_named_ones`, `test_no_recipe_repeats_a_base_conf_setting`, `test_every_shipped_profile_is_a_clean_fragment`, `test_the_dualopl2_profile_keeps_the_value_it_was_chosen_for`
7. `base.conf`, each profile and each recipe's composed settings pass the text checks of `doskeep validate`.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_composes_cleanly`, `test_every_shipped_profile_is_a_clean_fragment`, `test_base_conf_is_clean_and_sets_no_cycles`

### Icons

8. Each recipe's icon is a self-contained 128 by 128 SVG that passes the builder's rules for a recipe's icon, and carries `LICENSE`'s copyright line after its SPDX line.
   Test: `tests/unit/test_shipped_recipes.py` `test_every_shipped_recipe_has_a_self_contained_icon`, `test_every_shipped_icon_carries_the_licences_copyright_line`
9. Each icon takes nothing from the game, no box art, logo, screenshot or sprite; its lettering uses letter outlines from fonts under the SIL Open Font License, each named in a comment in the file.
   Test: by hand: read each icon's source and comments.
10. WHEN a game package holds a shipped recipe's icon, THEN the icon is declared MIT; WHEN the icon is beside a recipe doskeep does not ship, THEN it is not.
    Test: `tests/unit/test_builder.py` `test_a_shipped_recipes_icon_is_declared_mit`, `test_an_icon_beside_a_recipe_doskeep_does_not_ship_is_not_declared_mit`, `test_a_shipped_recipe_without_its_icon_staged_declares_no_mit`

### Licence headers

11. Every installed source or data file, the recipes, their icons, `base.conf` and the profiles included, starts with its SPDX header.
    Test: `tests/unit/test_release_metadata.py` `test_every_installed_source_and_data_file_starts_with_the_spdx_header`

## Out of scope

- Playing each game through, which raises its maturity, and is recorded in the recipe when someone has done it.
- `NOTICE`, which ADR 3 asks for in the same change as the icons, since it lists the fonts their letters come from.
  It arrives later, with the security policy and issue forms, and the icons' stanza in doskeep's own `debian/copyright` arrives when doskeep's packages ship `NOTICE`.
