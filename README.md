# Signelet

Move annotations to edited text only when every best edit alignment agrees. Review ambiguous notes instead of silently choosing a destination.

![Two notes across the same edit: boat transfers from original offsets 14–18 to edited offsets 19–23; very stays under review because its first character can map to 4 or 9.](docs/assets/annotation-transfer.svg)

**One edit. Two different decisions.** In the bundled native STAM example,
`boat` moves to the edited text with its note data intact. The repeated `very`
has competing alignments, so Signelet keeps it for review. A reviewer can supply
one explicit character assumption, then save, reopen and replay the result.
[Reproduce this exact transfer](docs/annotation-transfer.md) · [Inspect the recorded spans](docs/examples/repeated-transfer.json)

Ambiguous, deleted or changed notes stay in the output with a review status. Budget exhaustion is `unknown`. No omitted span is counted as resolved.

Signelet works with native [STAM](https://annotation.github.io/stam) annotation stores. Its [fixed edit model](#what-agreement-means) decides which notes can transfer; STAM handles resources, note data, transposition and provenance.

[Preview a choice](#preview-a-choice) · [Start a resumable review](#start-a-resumable-review) · [Run the offline example](#try-the-example) · [Read the validation record](docs/validation.md)

This checkout is **0.2.2.dev0**, an unreleased product successor. The
[original v0.2.1 release](https://github.com/nazeeh111/Signelet/releases/tag/v0.2.1)
retains its historical wheel and source downloads. Software version identifies the
installed delivery; a session separately binds its exact replay implementation
and native STAM version. This successor preserves that core implementation and
does not rewrite earlier journals or claim authenticated approval.


## What happens to a note?

- **Transferred:** every optimal alignment under the stated model agrees on the unchanged span. Inspect the native output and provenance.
- **Review:** the span is ambiguous, changed, deleted or unsupported. A pin is an explicit assumption, not a correction proven by the tool.
- **Unknown:** the alignment budget was exhausted. The span remains unresolved.

A run can contain more than one outcome. Exit 1 means the output is valid but at
least one requested note needs review or remains unknown; it is not the same as
an input/runtime error (exit 2).

## Install

Python 3.12 or newer is required. The source checkout includes the example below:

```sh
git clone https://github.com/nazeeh111/Signelet.git
cd Signelet
python -m pip install .
# or: python -m pip install signelet-0.2.2.dev0-py3-none-any.whl
signelet --version
```

Installation also downloads the required `stam==0.12.1` dependency unless it is already available. Runtime is local and makes no network requests. Signelet's original code is MIT; STAM is GPL-3.0-only and is neither bundled nor relicensed. See [dependency and lineage terms](LICENSE).

## Preview a choice

One pin can change the destination of another note. From the checkout, after
installing Signelet, run the [disposable example](examples/preview.py).

```sh
python examples/preview.py
```

The example uses the native engine and reopens the saved session. With the
bundled three-note store, the choice **blue 9 → 19** has these consequences.

| Note | Saved result | Projected result |
| --- | --- | --- |
| `blue` | Review | Edited span `[19, 23)` |
| `boat` | Review | Edited span `[29, 33)` |
| `very` | Review | Still needs review |

Offsets count Unicode code points. The projected spans depend on the pin and
the edit model. The program verifies that the journal bytes remain unchanged.

## Start a resumable review

A saved session keeps the exact original inline store, selected notes and an
ordered journal of assumptions. Every accepted choice is checked against the
candidates under the preceding choices. Reopening replays the journal through
the same native integration. It never treats an assumption as ground truth or
turns an unknown/unsupported note into a certain transfer.

```sh
signelet session start examples/session-review.stam.json --source old --target new --note very --note blue --note boat --directory my-review --summary
signelet session serve my-review --port 8768
# Exit 1 from start is expected while a note needs review.
# Open the exact URL printed by serve in your browser. No browser autoopens.
```

Run these examples from the complete checkout/source archive. The wheel installs
the CLI and its three interface assets; it does not place examples or research
records in your working directory. The ordinary source distribution includes the
invented example and validation documentation. Quote absolute paths when working
elsewhere, especially paths containing spaces.

![Signelet's existing local review screen showing three selected notes and a pending character choice, with save, undo and export.](docs/assets/session-review-current.png)

Actual local screen, before accepting a choice. [Capture and validation scope](docs/session-review-capture.md).

The three-note example retains boolean and integer note data, including an integer larger than JavaScript’s safe integer range. Use this invented example or your own supported inline native STAM store. The local screen keeps note navigation and character
choices, and adds **Accept and recompute**, undo, save/open of a session file,
and native bundle download. Accepted responses follow a complete saved journal.
An interrupted request may already have saved its choice: reload saved state
before trying another choice. The last valid screen remains on failure.
Saved session files and bundles include original/edited texts and note data.
The server prints the current software and native STAM versions beside its
loopback URL. `--port 0` chooses an available port. Ctrl-C stops that server;
the saved journal remains available for resume. The server is scoped to those same original notes; open another project's session
with `session resume` into a new directory. It uses no external service.

### Review from a terminal

Close the local server first. Use the saved `revision` from `status` in place
of `CURRENT_REVISION`. You can preview more than one offered choice against the
same saved revision. Run `step` only when you accept a specific assumption.

```sh
signelet session status my-review --summary
signelet session preview my-review --revision CURRENT_REVISION --note blue --source-offset 9 --target-offset 19
# Optional. Recompute and save the choice after inspecting its effects.
signelet session step my-review --revision CURRENT_REVISION --note blue --source-offset 9 --target-offset 19 --summary
signelet session snapshot my-review --output saved-session.json --summary
signelet session resume saved-session.json --directory continued-review --summary
signelet session export continued-review --output native-review.zip --summary
signelet session replay native-review.zip --directory independently-replayed --summary
```

- **Preview** uses the same native validation and recomputation as `step`.
  `saved` is false. `before.revision` identifies the saved journal.
  `after.revision` identifies the proposed journal. A preview can return
  **0** for projected completion or **1** for remaining review. Both leave
  the saved session alone. A stale or unavailable choice returns **2**.
  Read `status` again if another command has changed the journal.
- **Changes** include other notes whose status, reason, spans or displayed
  offers would differ. The `unchanged` count covers the remaining notes.
  A pin can reduce the possible destinations while leaving the status at
  `review`.
- **Summary** is optional for commands that print a full session. It lists
  every selected note and its eligible endpoint offsets. `truncated` flags
  a bounded candidate list. Empty offers do not imply agreement. Check the
  status and `remaining_steps` before proposing further choices.
- **Pin counts** appear in summaries and both preview states. `initial_pins`
  counts the supplied `--pin` pairs. `assumptions` counts accepted journal
  steps. Their sum is `total_pins`. A note can resolve from an initial pin
  alone. `remaining_steps` is the smaller of the remaining 32 journal slots
  and 2,000 total pin slots. An unresolved note may have no eligible choices
  even with room left. At zero, offers disappear from the compact view.
- **Privacy** applies to the JSON view. Preview and summary omit resource
  text, native annotation data and journal entries. IDs, positions and
  counts can still be sensitive. Files saved by snapshot and export retain
  their full contents. Without `--summary`, the original full views remain
  available.

One kernel advisory lock owns writes, releases on process exit, and does not require
PID-age deletion after a crash. Journal replacement is staged and fsynced;
ordinary process interruption leaves an old or new complete journal. This is
local POSIX ownership, not a distributed lock or universal power-loss guarantee.
Outside edits cause a conflict; close and reopen rather than overwriting them.
New session directories, snapshots and ZIP destinations never replace an existing
path. `snapshot` returns 0 when it saves a session, even if some notes still need
review. Other completed operations can return 1 with a valid saved result; inspect
the reported status before treating every note as transferred. A post-publication cleanup warning identifies an owned leftover stage and
means the complete destination exists.

Limits are 4 MiB original inline store, 8 MiB session JSON, 32 accepted assumptions,
and the existing per-alignment code-point/cell limits. ZIP replay caps compressed
and total uncompressed delivery at 32 MiB, admits only the fixed six members,
checks every digest, replays assumptions, and verifies full native structure.
Only newly generated annotation IDs and their annotation references are renamed
consistently for comparison, since STAM generates fresh IDs on each run. Original
IDs, resources and typed data are preserved exactly in that comparison. A changed
implementation/native dependency version requires a new session; historical
files are not rewritten. Journals are unsigned user assumptions, not approvals
or execution attestations.

Exit 0 means all selected notes transferred (or a session snapshot was saved),
1 means a valid result still needs review, and 2 means refusal/failure. An exported
bundle can still need review; its manifest and ledger say so explicitly. Existing
direct/decision CLI commands and standalone offline HTML continue to work.

## Bundle and session compatibility

Keep the exact generating wheel or source checkout with an exported native
bundle, including its interface assets. Matching a software version string alone
is insufficient: earlier accepted source and frozen release packages can share
that label while containing different bytes. Bundle replay also regenerates and
compares the included offline review page. Different HTML, CSS or JavaScript
therefore causes a refusal, even when the native review implementation is
unchanged. Keep the original bundle and matching software; do not rewrite its
manifest or page to make it pass.

A separately saved session JSON, or the preserved `session.json` from your known
bundle, is a journal with a different scope. It can reopen into a new directory
when its exact original/context and recorded core implementation/native dependency
still match. This successor keeps that core unchanged. You can then explicitly
export a **new** bundle containing the current interface. The old bundle remains
historical evidence; the new export does not authenticate the earlier choices or
replace the original file. If the core binding differs, resume refuses as well.

## Try the example

The example is in the source archive, not installed into your working directory by a wheel. If you installed only the wheel, unpack the matching source archive and enter it first:

```sh
tar -xzf signelet-0.2.2.dev0.tar.gz
cd signelet-0.2.2.dev0
```

The shipped native STAM store contains original text `The very blue boat.`, edited text `The very very blue boat.`, and two self-authored notes. Run it into a new directory:

```sh
signelet examples/repeated.stam.json --source original --target edited \
  --note very --note boat --output result-review
```

Exit code 1 is expected: `boat` transfers to `[19,23)`; `very` stays unresolved. Open `result-review/review.html` locally. It shows original context, candidate occurrences and native note statuses. Choose the first-character candidate **4 → 9**, then download `signelet-choice.json`. If the browser does not save the download, copy the page's Decision JSON into that file.

Save or move `signelet-choice.json` into the current source-archive directory, alongside `examples/`. If you keep it in Downloads or another directory, replace the `--decision` filename below with its actual path, quoted if it contains spaces. Recompute from the same original input into a new directory:

```sh
signelet examples/repeated.stam.json --decision signelet-choice.json --output result-pinned
```

This returns 0 and transfers `very` to `[9,13)`. Decision mode supplies the resource IDs, selected notes, limits and prior pins; combining it with direct context flags is refused. Each page permits one new character assumption. Its statuses stay unchanged until native recomputation; first/last hints do not certify a combined span. The next page retains all earlier pins, including when alignment is unknown.

For a manual pin or a browser without scripting, `review-ledger.json` retains the same diagnostic workflow:

```sh
signelet examples/repeated.stam.json --source original --target edited \
  --note very --note boat --pin 4:9 --output result-manual
```

Pins are user assumptions; certainty is conditional on those pins and the edit model.

A completed run (exit 0 or 1) produces `store.stam.json`, `review-ledger.json` and `review.html`. Originals remain in the store. Ledger rows identify transferred notes and native provenance outputs or explain refusal. Exit codes: **0** all requested notes transferred; **1** valid result with review, unknown or unsupported notes; **2** input/runtime error. Existing output directories are refused, including directories created during computation. Input files are unchanged.

## Use an existing STAM store

Supply an ordinary inline native STAM JSON store containing both original and edited text resources, then name their IDs and the note IDs to transfer. No new annotation input schema is needed. Resource text must be inline; external `@include` files are refused before native loading.

Reopen the result through STAM:

```python
import json
from pathlib import Path
from stam import AnnotationStore

ledger = json.loads(Path("result-pinned/review-ledger.json").read_text())
row = next(row for row in ledger["rows"] if row["id"] == "very")
store = AnnotationStore(file="result-pinned/store.stam.json")
note = store.annotation(row["output_note_id"])
for selection in note.textselections():
    print(selection.resource().id(), selection.begin(), selection.end(), selection.text())
```

For an already-loaded store, `from signelet import integrate` exposes `integrate(store, source_id, target_id, note_ids, pins=(), max_band=64, cell_limit=2_000_000)`. It returns an isolated native store and ledger, leaving the caller's store untouched. Safe loading of that original store is the API caller's responsibility.

## Review decisions

The offline page displays selected notes, reasons, native data previews and source/target context. Search and 50-note pages expose the full selected list. Candidate choices are bounded hints; already-agreed positions are not new assumptions. Unknown, unsupported, changed or deleted notes remain visible and may have no eligible pin. Full resource text can be expanded read-only. The page performs no alignment, command execution or network requests.

Decisions bind to the **exact original file bytes**, resource text hashes and stated model. Editing or merely reformatting the input makes the decision stale; generate a new review instead. Import checks strict schema, offsets, baseline pins and current candidate membership before recomputation. Files are unsigned and represent supplied assumptions, not authenticated approval or semantic truth. Keep review pages and decisions private when their input text or note data is private.

## What agreement means

![Signelet repeated-word example: inserting another “very” leaves two possible target positions, 4 and 9, for the first source character; choosing pin 4:9 transfers the note to offsets 9 to 13.](docs/assets/repeated-word.svg)

An edit alignment assigns original characters to edited characters or deletions. Signelet considers every global alignment with minimum unit edit cost: matching costs 0; insertion, deletion or substitution costs 1. A certified diagonal band covers every optimal path, not just one chosen path. A note transfers only when every covered character has one agreed destination, the destinations are consecutive, and the exact original text survives.

This is separate from STAM's configurable local/global scoring. Agreement under this model is not semantic truth or a novelty claim. Offsets are **Unicode code points**, not browser UTF-16 units or visible grapheme clusters. Text is not normalized; composed and decomposed characters differ.

## Limits

Only one direct, nonempty, contiguous native `TextSelector` on the stated original resource is supported. Compound or higher-order selectors remain intact and are marked unsupported. Notes spanning an inserted gap are refused. Native data and references are checked after transposition; raw JSON spelling is not a lossless interchange promise.

Inputs are bounded: 4 MiB serialized store, 5,000 selected notes, 100,000 code points / 256 KiB UTF-8 per resource, and 100,000 total selected character coverage. Alignment allows 2,000,000 cumulative alignment-grid cells and band 64 per segment between pins. `--cell-limit` and `--max-band` can lower those limits. Decision JSON is bounded at 4 MiB and nesting depth 32; baseline pins at 2,000. Decision import performs an additional bounded alignment to validate the prior candidate set, then recomputes with the new pin. Data previews and candidate lists are labeled when truncated. Serialization occurs before the API store-size check, so this is not a hard memory ceiling. Large or heavily changed texts may require review because the budget is exhausted.

## Validation

Tests use actual STAM, native store save/reopen, notes/data/provenance, Unicode selections, ambiguity, pins and refusals. Run `python -m unittest discover -s tests -v` after installation; `node --test tests/*.test.mjs` checks code-point display, one-choice export, note navigation and saved-session controls through small DOM and controller boundaries. The current checkout passes 34 Python tests on macOS arm64, Python 3.12.13 and STAM 0.12.1, plus 19 Node tests. Actual browser checks cover two sequential accepts, cross-note choice association, save/undo/reopen, malformed-file recovery and a downloaded native bundle replay with exact typed data. The current interface fits 320, 390 and 1280 pixels with no confirmed WCAG A/AA scan violations. These checks do not establish screen-reader acceptance. CI is configured for Python 3.12 and 3.14; earlier native-case validation used local Python 3.12.14 and 3.14.7. See the [capture record](docs/session-review-capture.md) and [historical validation](docs/validation.md).

Earlier private feasibility checks on macOS arm64, Python 3.12.14 and STAM 0.11.1 used public-domain Alice Chapter I (11,775 code points) and 2,195 self-authored synthetic word notes. A heading insertion transferred all notes; changing the first `Alice` to `Alicia` transferred 2,194 and retained one for review. These controlled cases do not establish user demand or universal performance. The chapter is not bundled; [fixture reconstruction and validation scope](docs/validation.md) give the source, hash, selection method and reuse terms.
