# Sources

The sources sloads cites (process standard P1 §10.7). Bibliographic data, the
location of each copy and its PDF-to-printed page offset are in the sstandards
citation register, vendored unedited as
[`01_citation_register.md`](01_citation_register.md). This file holds keys, local
names and the pointer to the approved corrections only.

Cite as `[KEY]`, then section, equation and the **printed** page:
`[LOMAX-1996] Eq. 2.14 p. 21`. A source that is not in the register is added to
the register first, in sstandards. A local name mapped below is a valid
citation; existing code and tests are not rewritten to keys. What each source
is used *for* in the method, the oracle status and the citation rules for a
test are in the theory hub, [`00_theory_sources.md`](00_theory_sources.md).

## Keys cited

### The program and its documents

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `MCMASTER-1996` | *Reference 1* | Every FAR23 core equation and the Appendix A regression oracle |
| `DOT-FAA-AR-96-46` | *FAA User's Guide*; *Reference 2* | Module data flow (Table 2.2) |
| `FAR23LOADS-BROCHURE-2023` | *Brochure* | Product context |

### Regulations and advisory material

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `14CFR-23` | *14 CFR 23.nnn* | The governing conditions and the stated factor of safety (23.303) |
| `14CFR-25` | *14 CFR 25.nnn* | The Part 25 basis of concept mode |
| `AC-23-9` | *AC 23-9* | T-tail and unconventional empennage flight loads |
| `AC-23-19A` | *AC 23-19A* | Engine torque (engine-mount loads) |
| `CAM-3` | *CAM 3.nnn* | The control-surface and wing rules Reference 1 was written to |
| `CAR-3` | *CAR 3* | The same, where the regulation itself is cited |

### Books

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `ABBOTT-TWS` | *Abbott & von Doenhoff* | Flap-lift build-up of the flap and tab modules (Fig 98) |
| `DOMMASCH-AA` | *Dommasch* | Control effectiveness (Fig 12) for the vertical tail and one engine out |
| `LAMB-1916` | *Lamb* | Apparent-mass factors of the body |
| `LOMAX-1996` | *Lomax* | Transport loads practice: mass states, one engine out, design conditions |
| `PEERY-AS` | *Peery* | Spanwise air load |
| `PERKINS-1949` | *Perkins & Hage* | Tail downwash (Eq 5-23) |
| `POPE-1951` | *Pope* | The sweep term of the spanwise load |
| `RAYMER-2006` | *Raymer 4th ed.* | Landing-gear geometry checks of the configuration module |
| `ROSKAM-PT2` | *Roskam Pt II* | Landing-gear geometry checks of the configuration module |
| `ROSKAM-PT4` | *Roskam Pt IV* | Landing-gear geometry checks of the configuration module |
| `ROSKAM-PT7` | *Roskam Pt VII* | The h-tail lift-coefficient limit by stabiliser type (p. 44) |
| `TORENBEEK-1982` | *Torenbeek* | Configuration and feasibility values; engine-out drag; the ATR 42-300 landing section lift and drag (App. G) |
| `VESTPOCKET` | *Vestpocket Handbook* | The subsonic airspeed relation in `constants.py` |

### Reports

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `AFWAL-TR-83-3048` | *DATCOM §n.n.n.n* | The printed handbook methods behind the lateral body derivatives; the ATR 42-300 landing section moment (Eq. 6.1.2.1-a) |
| `NACA-R-184` | *Munk*; *NACA TR-184* | Body moment (apparent mass) |
| `NACA-TN-353` | *NACA TN 353* | Tab load |
| `NASA-RP-1046` | *NASA RP-1046* | The subsonic airspeed relation in `constants.py` |
| `POPE-1949` | *Pope & Haney* | Spanwise lift of swept wings |
| `USSA-1976` | *U.S. Standard Atmosphere 1976* | The atmosphere and airspeed relations |

### Software and standards

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `DIGITAL-DATCOM` | *Digital DATCOM* | The ported lateral body methods and their sample-output oracle |
| `ISO-80000-3` | *ISO 80000* | Standard gravity |
| `MSC-QRG-2024-1` | *QRG* | Bulk-data card formats of the exported deck |
| `OPENVSP-3-46-0` | *OpenVSP*; *VSPAERO* | The span-load benchmark |

### Fixture data

The example airplanes state their own sources, by letter, in
`examples/atr42_300.sources.md` and `examples/baron_58.sources.md`.

| Key | Local name, if one is kept | Used for |
|---|---|---|
| `AIRCRAFT-COMMERCE-49` | ATR fixture *[B]* | ATR 42-300 fixture |
| `ATR-42-300-FACTSHEET` | ATR fixture *[A]* | ATR 42-300 fixture |
| `ATR-FIRST-GEN-2011` | ATR fixture *[F]* | ATR 42-300 fixture |
| `BLAC-ATR42-AHM` | ATR fixture *[G]* | ATR 42-300 fixture |
| `JANES-ATR42` | ATR fixture *[C]* | ATR 42-300 fixture |
| `EASA-TCDS-IM-E-041` | *TCDS IM.E.041* | ATR 42-300 engine ratings |
| `NTSB-AAR-11-02` | ATR fixture *[H]* | ATR 42-300 landing flap angle (p. 9, footnote 16) |
| `BEECH-58-POH` | Baron fixture *[C]* | Baron 58 fixture |
| `BEECH-G58-SPEC-2016` | Baron fixture *[B]* | Baron 58 fixture |
| `FAA-SPEC-3A16` | Baron fixture *[A]* | Baron 58 fixture |
| `UIUC-AIRFOIL-USAGE` | *UIUC airfoil-usage guide* | Baron 58 airfoil |

The sstandards conventions standard is a repository of this tool chain and has
no key; the theory hub names the revision sloads complies with.

## Approved corrections

A place where the code departs from a printed source, agreed by the owner, is
recorded in [`02_approved_corrections.md`](02_approved_corrections.md), the
register of record.
