- **Design note 81 agreed: the exported decks become standard NASTRAN bulk data (#436, tier S, 2026-12-04).**
  No code. Payload cases become MSC mass combinations, `SUBCASE` ids ascend, `CONM2` inertias move to their continuation line, pyNastran reads every deck in CI, and the sbeam pin moves to v0.4.2.
