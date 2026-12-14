"""Try one assumption in a disposable review using the installed Signelet CLI."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def run(*args):
    result = subprocess.run(
        [sys.executable, "-m", "signelet", "session", *map(str, args)],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise SystemExit(result.returncode)
    return json.loads(result.stdout)


def main():
    source = Path(__file__).with_name("session-review.stam.json").resolve()
    with tempfile.TemporaryDirectory() as root:
        review = Path(root) / "review"
        start = run(
            "start",
            source,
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
            review,
            "--summary",
        )
        journal = review / "session.json"
        before = journal.read_bytes()
        result = run(
            "preview",
            review,
            "--revision",
            start["revision"],
            "--note",
            "blue",
            "--source-offset",
            9,
            "--target-offset",
            19,
        )
        if result["saved"] or before != journal.read_bytes():
            raise RuntimeError("Preview changed the journal")
        if run("status", review, "--summary") != start:
            raise RuntimeError("Reopening changed the review")
        print("Preview of blue at 9 → 19, in Unicode code points")
        for change in result["changes"]:
            left, right = change["before"], change["after"]
            print(f"{change['id']}  {left['status']} → {right['status']}  {right['target']}")
        print(f"Unchanged notes  {result['unchanged']}")
        print("The saved journal is unchanged. Each result depends on this assumption.")


if __name__ == "__main__":
    main()
