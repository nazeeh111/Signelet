"""CLI adapters for the shared native review session owner."""

import argparse
import json
from importlib.metadata import version
from pathlib import Path

from . import __version__
from .adapter import MAX_STORE_BYTES
from .session import (
    MAX_SESSION_BYTES,
    MAX_STEPS,
    ReviewSession,
    SessionOwner,
    publish,
    read_regular,
    replay_bundle,
)

# V1 review._pins enforces this bound. Its source is part of the replay digest.
MAX_PINS = 2_000


def _parser():
    parser = argparse.ArgumentParser(
        prog="signelet session",
        description="Review annotations with native recomputation and a saved journal of assumptions.",
        epilog=(
            "Close the local server before using the CLI. Preview computes a possible result "
            "without saving. Exit 0 means complete or snapshot saved, 1 means review remains, "
            "2 means refusal or error. Use --summary to omit texts and native data from JSON."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser(
        "start",
        help="Create a review from an inline native STAM store",
        description="Keep the input unchanged and create a fresh review directory.",
    )
    start.add_argument("store", type=Path, help="Inline STAM JSON containing both texts")
    start.add_argument("--source", required=True, help="Original resource ID")
    start.add_argument("--target", required=True, help="Edited resource ID")
    start.add_argument(
        "--note",
        action="append",
        required=True,
        help="Note ID, repeat for each selection",
    )
    start.add_argument(
        "--pin",
        action="append",
        default=[],
        metavar="OLD:NEW",
        help="Prior code-point assumption. Up to 2,000 pins including journal steps.",
    )
    start.add_argument(
        "--max-band", type=int, default=64, help="Per-segment band limit (default 64)"
    )
    start.add_argument(
        "--cell-limit",
        type=int,
        default=2000000,
        help="Alignment budget (default 2000000 cells). Exhaustion remains unknown.",
    )
    replay = commands.add_parser(
        "replay",
        help="Verify a native bundle and replay its assumptions",
        description="Check bounded members, hashes, choices and native outputs. Approval remains unverified.",
    )
    replay.add_argument("bundle", type=Path, help="Previously exported native ZIP")
    resume = commands.add_parser(
        "resume",
        help="Reopen a saved session in a new directory",
        description="Replay saved choices with the matching implementation and native STAM version.",
    )
    resume.add_argument(
        "journal", type=Path, help="Session JSON including both texts and note data"
    )
    for command in (start, replay, resume):
        command.add_argument("--directory", type=Path, required=True, help="New session directory")
        _summary_option(command)

    actions = {
        "status": "Inspect the current revision, notes and offered character choices.",
        "preview": (
            "Recompute one choice across all notes without saving. Show metadata changes only. "
            "Use before.revision for step if you accept the assumption."
        ),
        "step": "Accept one offered character choice and recompute all selected notes.",
        "undo": "Remove the latest accepted assumption and recompute from the original.",
        "snapshot": "Save the full session JSON, including both texts and note data.",
        "export": "Save a native ZIP including the texts, annotations, ledger and journal.",
        "serve": "Print the local review URL. Stop with Ctrl-C. Reload saved state after an interruption.",
    }
    for name, description in actions.items():
        cmd = commands.add_parser(name, help=description.split(". ")[0], description=description)
        cmd.add_argument("directory", type=Path, help="Existing review directory")
        if name not in ("preview", "serve"):
            _summary_option(cmd)
        if name in ("preview", "step", "undo"):
            cmd.add_argument("--revision", required=True, help="Exact saved revision from status")
        if name in ("preview", "step"):
            cmd.add_argument("--note", required=True, help="Note ID with an offered choice")
            cmd.add_argument(
                "--source-offset",
                type=int,
                required=True,
                help="Original Unicode code-point offset",
            )
            cmd.add_argument(
                "--target-offset",
                type=int,
                required=True,
                help="Offered edited Unicode code-point offset",
            )
        if name in ("export", "snapshot"):
            cmd.add_argument("--output", required=True, type=Path, help="New destination file")
        if name == "serve":
            cmd.add_argument(
                "--port",
                type=int,
                default=8768,
                help="Loopback port (default 8768, 0 selects a free port)",
            )
    return parser


def _summary_option(parser):
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Omit texts, note data and journal from stdout. Note IDs and positions remain visible.",
    )


def _create(args):
    if args.command == "start":
        return ReviewSession.start(
            read_regular(args.store, MAX_STORE_BYTES),
            args.source,
            args.target,
            args.note,
            pins=[tuple(map(int, pair.split(":"))) for pair in args.pin],
            max_band=args.max_band,
            cell_limit=args.cell_limit,
        )
    if args.command == "replay":
        return replay_bundle(read_regular(args.bundle, 32 * 1024 * 1024))
    if args.command == "resume":
        return ReviewSession.open(read_regular(args.journal, MAX_SESSION_BYTES))
    return None


def _note(row, remaining_steps):
    # Allowlist only metadata. No source/edited text or native data previews.
    note = {key: row[key] for key in ("status", "source", "target", "reason")}
    note["offers"] = [
        {
            "source_offset": endpoint["source_offset"],
            "target_offsets": [c["target_offset"] for c in endpoint["candidates"] if c["eligible"]],
            "truncated": endpoint["truncated"],
            "deletion_possible": endpoint["deletion_possible"],
        }
        for endpoint in row["endpoints"]
        if remaining_steps
    ]
    return note


def _state(view):
    steps = view["assumptions"]
    total_pins = len(view["payload"]["binding"]["base_pins"])
    return {
        "revision": view["revision"],
        "status": view["status"],
        "assumptions": steps,
        "initial_pins": total_pins - steps,
        "total_pins": total_pins,
        "remaining_steps": min(MAX_STEPS - steps, MAX_PINS - total_pins),
        "counts": view["payload"]["counts"],
    }


def _summary(view):
    state = _state(view)
    return {
        "schema": "signelet-review-summary-v1",
        **state,
        "unit": view["payload"]["unit"],
        "notes": [
            {"id": row["id"], **_note(row, state["remaining_steps"])}
            for row in view["payload"]["rows"]
        ],
        "warning": view["warning"],
    }


def _preview(owner, revision, choice):
    # ReviewSession.step validates and returns a detached session. Only
    # SessionOwner.apply publishes a replacement journal.
    current = owner.read_session()
    proposed = current.step(choice, revision)
    before, after = current.view(), proposed.view()
    start, end = _state(before), _state(after)
    rows = before["payload"]["rows"]
    changes = []
    for left, right in zip(rows, after["payload"]["rows"], strict=True):
        if left["id"] != right["id"]:
            raise ValueError("selected notes changed during preview")
        old = _note(left, start["remaining_steps"])
        new = _note(right, end["remaining_steps"])
        if old != new:
            changes.append({"id": left["id"], "before": old, "after": new})
    # Reject a concurrent outside edit even if the detached computation succeeded.
    owner.read_session()
    return {
        "schema": "signelet-review-preview-v1",
        "saved": False,
        "unit": before["payload"]["unit"],
        "choice": choice,
        "before": start,
        "after": end,
        "changes": changes,
        "unchanged": len(rows) - len(changes),
        "warning": after["warning"],
    }


def _serve(owner, args):
    from .session_server import make_server

    server = make_server(owner, args.port)
    try:
        print(
            json.dumps(
                {
                    "url": server.origin,
                    "directory": str(args.directory),
                    "status": "serving",
                    "software_version": __version__,
                    "stam_version": version("stam"),
                }
            ),
            flush=True,
        )
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def main(argv):
    args = _parser().parse_args(argv)
    with SessionOwner(args.directory, create=_create(args)) as owner:
        if args.command == "serve":
            return _serve(owner, args)
        if args.command in ("step", "preview"):
            choice = {
                "note_id": args.note,
                "source_offset": args.source_offset,
                "target_offset": args.target_offset,
            }
            if args.command == "preview":
                result = _preview(owner, args.revision, choice)
                print(json.dumps(result, ensure_ascii=False, allow_nan=False))
                return 0 if result["after"]["status"] == "complete" else 1
            view = owner.apply("step", args.revision, choice)
        elif args.command == "undo":
            view = owner.apply("undo", args.revision)
        else:
            session = owner.read_session()
            if args.command in ("export", "snapshot"):
                publish(
                    args.output,
                    session.bundle() if args.command == "export" else session.bytes(),
                )
            view = session.view()
        print(
            json.dumps(
                _summary(view) if args.summary else view,
                ensure_ascii=False,
                allow_nan=False,
            )
        )
        return 0 if view["status"] == "complete" or args.command == "snapshot" else 1
