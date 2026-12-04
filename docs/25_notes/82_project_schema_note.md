# The project file has a generated JSON Schema, and every field a class (design note 82; #348)

**Owner:** @Sean074 · **Reviewers:** — *(design note 28 MD-6)*

**Status: SHIPPED 2026-12-05 (#348).** AGREED 2026-12-04: the owner ruled in session, under the solo profile
(rule 1's working-alone branch): every recommendation in §4 is agreed as written. PROPOSED the
same day, drafted from #348 (which absorbed #355), a prototype generator, and sconfig's current
seed files.

**Scope.** A tool that writes a sloads project has nothing to check its file against. The format
is defined by the `models/` dataclasses and `io.py`, and the loader drops a key it does not know
without saying so. This note adds a JSON Schema generated from the dataclasses, gives every
field a class taken from the owners that already exist, and closes two gaps in loading that the
measurement found.

**The requester has moved on.** #348 was filed for sconfig. On 2026-11-30 sconfig dropped its
dependency on #348 and #351 (sconfig #8, decision #178 D3) and now writes its seed over a sloads
project read as plain JSON. It still asks for #349 (accept a seed project). So the item is cut to
what is cheap and useful without sconfig waiting on it (Q1).

Out of scope:
- accepting a partial project and deriving the rest (#349), and migrating seeds (#350);
- a valid range per field: no owner holds one, and `validation.py`'s rules compare fields;
- checking a file against the schema at load: the loader stays tolerant (M2R-7);
- any change to the project format. `SCHEMA_VERSION` does not move.

Conventions: [`CONVENTIONS.md`](../10_standard/CONVENTIONS.md) §1 (frame), §2 (stored values are
always Imperial), §7 (one owner and a drift guard).

## 1. What was measured

| # | Finding | Extent |
|---|---|---|
| **M-1** | **The dataclasses are enough to generate the schema.** A 40-line prototype, refusing unknown keys, validates every example and every released file. | 0 errors: the 6 example projects, and the 6 released-schema fixtures after migration. |
| **M-2** | **It finds a live error in sconfig's seed.** sconfig writes `geometry.empennage.airplane_length_in`, which moved to `geometry.fuselage` at schema v77. sloads drops it silently. | 3 of the 6 current-schema sconfig files checked. No value is lost today: the template's fuselage length is the same 892.8 in. |
| **M-3** | **A stored `mass` slice is used as read, even when it disagrees with the weight rows.** Only the GUI form refreshes it. | sconfig's ATR seed: aft-gross CG 406.8 in stored, 391.0 in derived; tip-back angle 3.1° reported, 10.1° correct. The 0.8.7, 0.8.8 and 0.8.9 fixtures are stale too. Of the 23 modules only `configuration` changes; seeded CG cases do not. |
| **M-4** | **"Optional with default" is not a safe class.** A declared default is often 0 meaning "not entered". Each field was reset to its default and every module re-run. | `ga6_normal`: 82 fields move results and no module stops; 18 stop one. `atr42_100`: 87 and 27. |
| **M-5** | **"Required to initiate" is not a property of a field.** `cylinders` is needed on a piston engine, `cruise_torque` on a turboprop, `chosen_n` in category C. | The two lists of stopping fields differ between the two airplanes. |
| **M-6** | **Units already have a complete owner**, `units.field_unit`. The data dictionary does not use it; it prints source comments and guesses from name suffixes. | Every numeric field but `loading.fractions`, a map of item fractions, which the build adds. |

## 2. Decisions

| # | Decision | Rationale |
|---|---|---|
| **D-82.1** | **One generator, `sloads/project_schema.py`**, walks `Project`'s types and returns the JSON Schema (draft 2020-12). Unknown keys are refused. `schema_version` is required and fixed at the current version. | M-1. Pure, and no new runtime dependency. |
| **D-82.2** | **The output is committed at `schema/project.schema.json`**, one file, never hand-edited. The version is inside it; the tag fixes which release it belongs to. | A path that does not move. Same pattern as `DATA_DICTIONARY.md`. |
| **D-82.3** | **Five classes, all derived, no new table:** <ul><li>**required**: the dataclass declares no default (27 fields);</li><li>**override**: blank takes the owner's value, an entry governs (36);</li><li>**ignored**: the owner's value always governs (1);</li><li>**input**: everything else (254);</li><li>**read-only**: the result slices `envelope`, `mass` and `loads`.</li></ul> | `field_registry` and the dataclasses already hold these facts. A second hand-kept list of 318 rows would drift. |
| **D-82.4** | **An input's default is stated as a default, never as "safe to omit".** The schema's header says that 0 or blank often means "not entered". | M-4. |
| **D-82.5** | **Each field in the schema carries its unit and class** (`x-unit`, `x-class`, and `x-owner` on an override). The frame is stated once, by link to `CONVENTIONS.md` §1. Record types are written out at each place they are used. | One field, `neg_stall_cl`, has a different class in its two places. |
| **D-82.6** | **`DATA_DICTIONARY.md` gains Unit and Class columns from the same owners. There is no `PROJECT_SCHEMA.md`** (Q2). Its suffix-guess table is deleted. | Two generated lists of the same 318 fields is a duplicate. |
| **D-82.7** | **`mass` is rebuilt on load** from the weight rows, by the existing `derived.refresh_derived` (Q4). | M-3. This is what "read-only" means: a value supplied in a file is replaced. |
| **D-82.8** | **Loading warns once, naming every key it dropped** (Q5). The file still loads. | M-2. It reaches a writer that never checks the schema. The walk is D-82.1's. |
| **D-82.9** | **The result slices are typed as plain objects in the schema.** | They are sloads' own output; their shape is not part of the contract. |

## 3. Gates

| Gate | Statement | Expected numbers |
|---|---|---|
| **G-82.1** | **No drift.** The committed schema equals a fresh render. | Equal text. |
| **G-82.2** | **Real files validate.** Every `examples/*.project.json`, each again after load and save, and every released-schema fixture after migration. | 0 errors. |
| **G-82.3** | **It refuses.** An unknown key, text in a number field, a missing required field, a wrong `schema_version`, and a copy of the sconfig key in M-2. | Each gives an error naming the path. |
| **G-82.4** | **Every registry field is in the schema with one class and a unit answer**, and every input path in the schema is in the registry. | Both differences empty. |
| **G-82.5** | **A stale `mass` is replaced on load.** A fixture with a displaced CG reports the derived one; the shipped examples do not change. | Examples: results and saved bytes identical. |
| **G-82.6** | **Dropped keys are named.** One warning for a file with two unknown keys; none for any file in G-82.2. | 1 and 0. |
| **G-82.7** | **No load moves.** Digests and every Appendix A oracle are unchanged. | Byte-identical. |

Closure (tier L): `PROGRAM_SPEC.md` (project file), `PROJECT_GUIDE.md` (where the schema lives, and
the contract section of Q6), `RELEASE_PROCESS.md` §4, the data dictionary regenerated, `jsonschema`
named in the `dev` extra (it is installed today only through Streamlit), and this note flipped.

As built: every gate is in `tests/test_project_schema.py`; `docs/generate_data_dict.py` writes the
schema with the dictionary. `units.stored_unit` gives the unit of a field that never converts
(`deg`, `s`, `rev/min`), which `field_unit` does not. A weight row holding text derives no `mass`:
the file still opens, with the stored copy dropped.

## 4. Questions

| # | Question | Recommendation |
|---|---|---|
| **Q1** — ruled **now, as cut here** | **Build this now, though sconfig no longer waits for it?** The alternative is to move #348 and #351 to 1.0.0, beside #349. | **Now, as cut here.** The generator is small, it found a live error on its first run (M-2), and #349 needs the classes. If you would rather defer, do D-82.7 and D-82.8 now as a tier-M fix. |
| **Q2** — ruled **two columns** | **A new `PROJECT_SCHEMA.md`, or two columns in the data dictionary?** The issue names the new document. | **Two columns.** |
| **Q3** — ruled **in #349** | **Where is "required to initiate" decided?** The issue wants it as a class. | **In #349.** It depends on the airplane (M-5), so it is a check on a project, not a label on a field. |
| **Q4** — ruled **here** | **Rebuild `mass` on load here, or as its own issue?** | **Here.** The class "read-only" is untrue without it. |
| **Q5** — ruled **yes** | **Warn about dropped keys on load?** | **Yes.** It uses the channel that already reports text read as numbers. |
| **Q6** — ruled **yes** | **Does #351 fold into this item?** What is left of it is a release-checklist line and the section naming what an outside tool may rely on. | **Yes.** The tagged tree already publishes D-82.2's file, which #351 allows. #351 is closed as absorbed. |
