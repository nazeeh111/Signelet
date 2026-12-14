"""Native previews compare all selected notes and preserve the actual journal."""

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_native import fixture

from signelet.cli import main
from signelet.session import ReviewSession, SessionOwner, encoded

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "session-review.stam.json"


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "review"
        self.journal = self.directory / "session.json"
        self.initial = self.call(
            "start",
            EXAMPLE,
            "--source",
            "old",
            "--target",
            "new",
            "--note",
            "very",
            "--note",
            "blue",
            "--note",
            "boat",
            "--directory",
            self.directory,
            "--summary",
        )
        self.original = self.journal.read_bytes()
        self.revision = self.initial["revision"]

    def call(self, *args, code=1):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            result = main(["session", *map(str, args)])
        self.assertEqual(result, code, err.getvalue())
        if code == 2:
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(err.getvalue())
            return None
        text = out.getvalue()
        for private in (
            "The very blue",
            "9007199254740993",
            "data_preview",
            "selected_text",
            "journal",
        ):
            self.assertNotIn(private, text)
        return json.loads(text)

    def choose(self, command, note, source, target, *, code=1):
        return self.call(
            command,
            self.directory,
            "--revision",
            self.revision,
            "--note",
            note,
            "--source-offset",
            source,
            "--target-offset",
            target,
            *(["--summary"] if command == "step" else []),
            code=code,
        )

    def test_one_choice_can_move_multiple_notes(self):
        self.assertEqual([row["id"] for row in self.initial["notes"]], ["very", "blue", "boat"])
        self.assertEqual(self.initial["notes"][1]["offers"][0]["target_offsets"], [14, 19])
        preview = self.choose("preview", "blue", 9, 19)
        self.assertFalse(preview["saved"])
        self.assertEqual(preview["before"]["revision"], self.revision)
        self.assertEqual(preview["unchanged"], 1)
        self.assertEqual(
            [(row["id"], row["after"]["target"]) for row in preview["changes"]],
            [("blue", [19, 23]), ("boat", [29, 33])],
        )
        self.assertEqual(self.journal.read_bytes(), self.original)
        self.assertEqual(self.call("status", self.directory, "--summary"), self.initial)
        saved = self.choose("step", "blue", 9, 19)
        for k in preview["after"]:
            self.assertEqual(saved[k], preview["after"][k])
        self.choose("preview", "very", 4, 9, code=2)
        self.assertEqual(self.call("status", self.directory, "--summary"), saved)

    def test_offer_change_without_resolution_is_visible(self):
        preview = self.choose("preview", "very", 4, 4)
        self.assertEqual(preview["before"]["counts"], preview["after"]["counts"])
        self.assertEqual(len(preview["changes"]), 1)
        changed = preview["changes"][0]
        self.assertEqual(changed["after"]["status"], "review")
        self.assertNotEqual(changed["before"]["offers"], changed["after"]["offers"])
        self.assertEqual(self.journal.read_bytes(), self.original)

    def test_preview_refuses_unoffered_and_locked_choices(self):
        self.choose("preview", "blue", 9, 17, code=2)
        with SessionOwner(self.directory):
            self.choose("preview", "blue", 9, 19, code=2)
        self.assertEqual(self.journal.read_bytes(), self.original)

    def test_outside_edit_during_recomputation_prevents_a_preview(self):
        real = ReviewSession.step

        def edit(session, *args):
            result = real(session, *args)
            self.journal.write_bytes(b"external edit")
            return result

        with patch.object(ReviewSession, "step", edit):
            self.choose("preview", "blue", 9, 19, code=2)
        self.assertEqual(self.journal.read_bytes(), b"external edit")

    def test_unknown_and_truncated_offers_remain_explicit(self):
        path = self.directory.parent / "long.stam.json"
        path.write_text(fixture("a", "a" * 18, [("item", 0, 1)]).to_json_string())
        for cap in (0, 20_000):
            dest = self.directory.parent / f"budget-{cap}"
            summary = self.call(
                "start",
                path,
                "--source",
                "old",
                "--target",
                "new",
                "--note",
                "item",
                "--directory",
                dest,
                "--summary",
                "--cell-limit",
                cap,
            )
            note = summary["notes"][0]
            if cap:
                self.assertTrue(note["offers"][0]["truncated"])
                self.assertEqual(note["offers"][0]["target_offsets"], list(range(8)))
            else:
                self.assertEqual(note["status"], "unknown")
                self.assertEqual(note["offers"], [])
            # Neither an unknown result nor an unoffered ninth option is actionable.
            self.call(
                "preview",
                dest,
                "--revision",
                summary["revision"],
                "--note",
                "item",
                "--source-offset",
                0,
                "--target-offset",
                8,
                code=2,
            )

    def test_unicode_code_points_and_complete_projection(self):
        path = self.directory.parent / "emoji.stam.json"
        path.write_text(fixture("🚢 brave", "🚢 🚢 brave", [("id", 0, 1)]).to_json_string())
        directory = self.directory.parent / "emoji"
        result = self.call(
            "start",
            path,
            "--source",
            "old",
            "--target",
            "new",
            "--note",
            "id",
            "--directory",
            directory,
            "--summary",
        )
        self.assertEqual(result["unit"], "Unicode code points")
        self.assertEqual(result["notes"][0]["offers"][0]["target_offsets"], [0, 2])
        preview = self.call(
            "preview",
            directory,
            "--revision",
            result["revision"],
            "--note",
            "id",
            "--source-offset",
            0,
            "--target-offset",
            2,
            code=0,
        )
        self.assertEqual(preview["after"]["status"], "complete")
        self.assertEqual(preview["changes"][0]["after"]["target"], [2, 3])
        self.assertEqual(self.call("status", directory, "--summary"), result)

    def test_prior_pin_is_visible_even_with_an_empty_journal(self):
        summary = self.call(
            "start",
            EXAMPLE.with_name("repeated.stam.json"),
            "--source",
            "original",
            "--target",
            "edited",
            "--note",
            "very",
            "--note",
            "boat",
            "--pin",
            "4:9",
            "--directory",
            self.directory.parent / "pinned",
            "--summary",
            code=0,
        )
        self.assertEqual(summary["notes"][0]["target"], [9, 13])
        self.assertEqual(summary["assumptions"], 0)
        self.assertEqual(summary["initial_pins"], 1)
        self.assertEqual(summary["total_pins"], 1)

    def test_preview_counts_pins_against_the_native_limit(self):
        n = 2_000
        path = self.directory.parent / "pinned.stam.json"
        path.write_text(
            fixture("a" * n + "b", "a" * n + "bb", [("item", n, n + 1)]).to_json_string()
        )
        for start in (n - 1, n):
            dest = self.directory.parent / f"pins-{start}"
            summary = self.call(
                "start",
                path,
                "--source",
                "old",
                "--target",
                "new",
                "--note",
                "item",
                "--directory",
                dest,
                "--summary",
                *(arg for i in range(start) for arg in ("--pin", f"{i}:{i}")),
            )
            self.assertEqual(summary["remaining_steps"], n - start)
            self.assertEqual(summary["initial_pins"], start)
            self.assertEqual(summary["total_pins"], start)
            if start == n:
                self.assertEqual(summary["notes"][0]["offers"], [])
                continue
            preview = self.call(
                "preview",
                dest,
                "--revision",
                summary["revision"],
                "--note",
                "item",
                "--source-offset",
                n,
                "--target-offset",
                n,
                code=0,
            )
            self.assertEqual(preview["before"]["remaining_steps"], 1)
            self.assertEqual(preview["after"]["initial_pins"], start)
            self.assertEqual(preview["after"]["assumptions"], 1)
            self.assertEqual(preview["after"]["total_pins"], n)
            self.assertEqual(preview["after"]["remaining_steps"], 0)

    def test_final_journal_choice_removes_offers_even_for_unresolved_notes(self):
        # Construct the prefix once. Opening replays every choice natively.
        names = [f"note{i}" for i in range(33)]
        store = fixture("a" * 33, "a" * 66, [(name, i, i + 1) for i, name in enumerate(names)])
        raw = store.to_json_string().encode()
        doc = json.loads(ReviewSession.start(raw, "old", "new", names).bytes())
        for i in range(31):
            doc["journal"].append(
                {
                    "choice": {"note_id": names[i], "source_offset": i, "target_offset": i},
                    "prior_revision": hashlib.sha256(encoded(doc)).hexdigest(),
                }
            )
        self.journal.write_bytes(encoded(doc))
        self.revision = hashlib.sha256(self.journal.read_bytes()).hexdigest()
        preview = self.choose("preview", names[31], 31, 31)
        self.assertEqual(preview["before"]["remaining_steps"], 1)
        self.assertEqual(preview["after"]["remaining_steps"], 0)
        last = next(change for change in preview["changes"] if change["id"] == names[32])
        self.assertTrue(last["before"]["offers"])
        self.assertEqual(last["after"]["offers"], [])
        saved = self.choose("step", names[31], 31, 31)
        self.assertEqual(saved["assumptions"], 32)
        self.assertEqual(saved["remaining_steps"], 0)
        self.assertEqual(saved["notes"][-1]["status"], "review")
        self.assertEqual(saved["notes"][-1]["offers"], [])
