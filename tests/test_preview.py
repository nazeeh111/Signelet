"""Native previews compare all selected notes and preserve the actual journal."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_native import fixture

from signelet.cli import main
from signelet.session import ReviewSession, SessionOwner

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
        for k in ("revision", "status", "assumptions", "counts"):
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
