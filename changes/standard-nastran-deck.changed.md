- **Exported decks are standard NASTRAN bulk data (#436, tier L, 2026-12-04).**
  `SUBCASE` ids ascend, `CONM2` inertias sit in their own fields, payload cases are MSC mass combinations, and pyNastran reads every deck in CI. The sbeam pin moves to v0.4.2. No load, mass or case id changes.
