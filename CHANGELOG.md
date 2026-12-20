# Changelog

All notable changes to doskeep are listed here, newest first.
The format is [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
It is written from the commits at each release, and never edited by hand.

## [Unreleased]

## [0.1.1] - 2026-12-20

### Fixed

- **packaging:** Install doskeep outside site-packages in RPMs ([094d451](https://github.com/michal-b-bozek/doskeep/commit/094d451a5b7d6febae157f9132efb21c380de692))
- **cli:** Keep CLI and launcher working under Typer 0.29 ([92ba862](https://github.com/michal-b-bozek/doskeep/commit/92ba862dbfb9a9b3acdff5cc4590ef63a282fa63))
- **ci:** Refuse a released tag before building or attesting ([54cf4cf](https://github.com/michal-b-bozek/doskeep/commit/54cf4cfae695da408e1a89c1488c6933d543746d))

## [0.1.0] - 2026-12-04

### Added

- **recipes:** Mark Dune, Dune II and Polanie verified ([38ba99b](https://github.com/michal-b-bozek/doskeep/commit/38ba99b393e496a035df7f5bd3cd399d6b758529))
- **packaging:** Ship NOTICE in doskeep's own packages ([0ca91af](https://github.com/michal-b-bozek/doskeep/commit/0ca91affe58ac87e3796b3988e500d6f28aa6b49))
- **packaging:** Package doskeep itself as RPM and deb ([4ffc02e](https://github.com/michal-b-bozek/doskeep/commit/4ffc02eac5e83148a8641c0ca2c7e75b0cd5840e))
- **recipes:** Add Dune, Dune II and Polanie ([d1d9e72](https://github.com/michal-b-bozek/doskeep/commit/d1d9e7229c014e8ba800839c9bd2bbd6d1e63d93))
- **cli:** Add the doskeep command ([e1d8d36](https://github.com/michal-b-bozek/doskeep/commit/e1d8d366ea4cf4c794eb11d02d020415a5f1ba77))
- **runtime:** Launch an installed game under DOSBox ([037b6b9](https://github.com/michal-b-bozek/doskeep/commit/037b6b9a7e62e7ec165300373ca2b7930ac460a8))
- **packaging:** Build RPM and deb packages from a staged tree ([669c92a](https://github.com/michal-b-bozek/doskeep/commit/669c92a8559146acac8c90b2a7087bb474ddd55f))
- **builder:** Stage a game from a recipe and media ([397fc5f](https://github.com/michal-b-bozek/doskeep/commit/397fc5f38869a432faa9df2b15161b676cd877b8))
- **loader:** Load and validate recipes and settings ([2f70a12](https://github.com/michal-b-bozek/doskeep/commit/2f70a12899ae2063f44b0b29e6f96363a90b96f0))

[unreleased]: https://github.com/michal-b-bozek/doskeep/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/michal-b-bozek/doskeep/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/michal-b-bozek/doskeep/releases/tag/v0.1.0
