# Appendix C — When sloads stops

sloads does not return a number it cannot stand behind. Where an input is missing, is
not a value, or asks a method for more than it covers, it stops and says why, naming the
field. On the command line that is one `error:` line and status 1; in the app it is the
page's message in place of its results. Nothing is delivered from a stopped run.

The sections below are ordered by what you do next. The words in a *Message* line are the
part of the message that stays the same; the field's name and its value fill the rest.
`tests/test_when_sloads_stops.py` checks that each of them is still a message the program
gives.

## Fix the project file

The file does not open, so nothing runs. Edit the file, or rebuild the value in the app.

- **Not a project file.** A file that is missing, unreadable or not JSON is refused with
  the reader's own message (the line and column of the fault). Open it in a text editor,
  or start from **New from example**.
- **Written by a version this build does not read.** Rebuild the project on the current
  version. *Message:* `This file is not readable by this build`
- **Text where a number belongs.** *Message:* `which is not a number. Fix the value in the`
- **A `null` in a field that has no "not entered" state.** Give it a number, or delete the
  key to take the field's default. *Message:* `is null, and that field has no`
- **A field that has no default is missing.** Enter it (#515). *Message:*
  `is not in the project file, and it has no`
- **`NaN` or `Infinity` in the file.** JSON has no such numbers; each is named by its
  path. *Message:* `Enter a number in the project file.`

## Run the page it waits for

The page you are on uses what an earlier page produces. Go up the page list, complete the
named prerequisite and return; the chapter's *Before this page* section lists the pages.

- **An earlier page has not run.** The backticked name is the missing part of the project.
  *Message:* `run the pages before this one first`
- **This page's own form is not finished.** Nothing upstream helps: a required group or
  table of this page is still empty. *Message:* `entered on this very page: fill in the form above`

## Change the input it names

The inputs are there, but one cannot be computed with. The message names the field and
what is wrong with it: a planform that does not close, a zero that must be positive, a
name that matches no surface. These are entry errors, not faults of the program.

- **A page refuses an input.** The page shows the refusal in place of its results.
  *Message:* `cannot run yet`
- **The landing load factor does not exceed the wing lift factor.** `NLG = N − L` would
  leave no gear reaction. Enter a higher `N`, or a lower `L`.
  *Message:* `landing N must exceed the wing lift factor L`
- **The 23.473(g) floors, in a FAR 23 category.** Enter a higher landing `N`, or a stiffer
  gear if the energy value governs. In concept mode this is a warning.
  *Message:* `23.473(g) floor not met`

## Enter what a delivery needs

A page can show its results while the delivered files are refused: the issue package, the
LRA deck, the printed report and `sloads assess` each check the whole project first.

- **A zero that is never a value** (design note 93). A page shows this as a warning; a
  delivery refuses it. Enter the field. *Message:* `it holds 0, which is never a value of this`
- **A surface with no loads reference axis.** The deck's beam lies on it, so it is not
  guessed. Enter `ref_axis_pct` for the surface. *Message:* `has no entered loads reference axis`
- **No fuselage outline.** The fuselage beam's stations come from its sections. Enter them.
  *Message:* `no fuselage outline`
- **The side of body is at or outboard of the wing tip.** Check the joint's butt line
  against the planform. *Message:* `is at or outboard of the wing`
- **No balanced case.** The deck carries the balanced cases' loads, and none could be
  assembled: run the analysis pages first. *Message:* `no balanced case could be assembled`

## Check the weights against the mass model

The balance is solved, but the airplane it balances is not the one its masses describe.

- **A balanced case outside the force-residual acceptance** (#529). The weight a mass/CG
  case is balanced at disagrees with the mass its inertia set is built from. Check that
  case's weight against the weight items. The case is named, with its residual.
  *Message:* `force-residual acceptance`
- **A wing mass with no mirror image.** The wing models are half-span models of a
  symmetric wing. Enter the missing side, or make the item symmetric.
  *Message:* `the wing mass is not laterally symmetric`
- **No mass, or every mass on one line.** The rigid-body field cannot be solved.
  *Message:* `inertia tensor is singular`

## Ask less of the method

The inputs are valid, and the method does not cover them.

- **A certification rule sloads does not implement.** The acrobatic rolling condition is
  refused rather than given the normal category's rule (design note 52). Until it is
  implemented, an acrobatic project is not analysed. *Message:* `the acrobatic accelerated rolling condition`
- **An iteration that does not settle.** The message names the iteration and the case.
  No load is reported from an unconverged balance: look at the named case's inputs for a
  value outside the airplane's range. *Message:* `did not converge in`

## Report it: a fault of sloads

These should not happen on any input. File an issue with the project file and the message.

- **The program cannot place a joint and gives no reason.** *Message:* `this is an sloads defect`
- **A delivered cell is not a number.** Every input that is not a number is refused when
  the file is read, so a `NaN` or an infinity in a delivered file is a fault of the
  program. *Message:* `a delivered … cell is`

## Not a stop

What looks like a fault here is the program saying something on purpose.

- **A page that withholds its form.** Some conditions do not exist for some airplanes, and
  the page says so instead of taking inputs it would refuse. The first you will meet:
  **One Engine Out on a single-engine airplane**. With one centreline engine there is no
  asymmetric-thrust condition to analyse.
- **"produced no conditions".** The program ran and had nothing to report for this
  airplane. The chapter's *Results* section says what the page normally gives and which
  inputs give it something to select from.
- **"re-run SELECT" on the Tail Loads page.** A project saved by an older version carries
  the selected conditions without the aerodynamic state that produced each. Revisit the
  [Flight Envelope](05_flight_envelope.md) page so the selection is recomputed. Your loads
  are unchanged.

### Grid entry

The entry habits from [Getting started](01_getting_started.md), because they cause most
first-session confusion:

- **A value you typed vanished.** You pressed Enter. Enter leaves the cell's editor open
  and the next keystroke discards what you typed. Commit grid cells with **Tab**.
- **A row you added is gone after a reload.** It had an empty cell. Grid rows with any
  empty cell are not saved; fill every column to keep the row.
- **A blank row appeared and the page complains.** A **row counter** adds the row to the
  project the moment it appears, blank or not. Fill it in, or count back down to delete it.
- **I raised a row count and nothing happened.** An increase of more than 10 at once is
  held: a warning names it and a **Set … rows to N** button commits it. Set the count back
  instead to drop it. A counter stops at 500 rows (an LRA mesh count at 200), and it always
  shows the rows the project actually holds.
- **The fields I need are not on the page.** An optional section is off the page until you
  add it: look for the caption naming the missing fields and the **➕ Add** button above
  it. Sections your airplane does not have stay absent.
- **A section I do not want is on the page.** Open the **🗑 Remove** control at the foot
  of that block. It names what it removes and takes everything entered in it; the section
  can be added again, blank.

### The unit toggle

- **A number didn't change when you toggled.** Airspeeds (KEAS) and altitudes (ft) are the
  same in both systems.
- **You entered SI but the file "looks Imperial".** The stored project is always Imperial;
  the toggle is a display boundary. Reopen the file in either system and it is the same
  airplane.
- **A value re-displays slightly differently than typed.** Display rounding in the
  converted system; the stored value is what your entry converted to, once.

### The dirty flag

🟠 *Unsaved changes* means the session differs from the last loaded or saved state. It is
a **difference, not an edit counter**, so undoing a change by hand returns the flag to ⚪.
Opening another project over a changed session asks first; **Save to disk** writes to the
`projects/` folder named in the caption, and **Download** is the browser's copy of the
same file. If a save seems to have gone nowhere, check the caption's path.

## Something looks wrong, and nothing stopped

- The [known limitations](LIMITATIONS.md) list what sloads does not yet calculate.
- The [scorecard](SCORECARD.md) says what runs for each example and how far each check is
  independent of sloads.
- [Typical questions](F_typical_questions.md) answers the questions behind the messages.
