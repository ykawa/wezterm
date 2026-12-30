#!/usr/bin/env python3
"""Run inside the development GUI; validate its CLI and pane lifecycle."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

# The checks below look for English text on the lazygit screen.
LAZYGIT = ["env", "LC_ALL=C.UTF-8", "LANG=C.UTF-8", "lazygit"]


def cli(*args):
    return subprocess.check_output(["wezterm", "cli", *args], text=True)


def panes():
    return json.loads(cli("list", "--format", "json"))


def wait_for(predicate):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.2)
    raise AssertionError("Timed out waiting for pane state")


def run():
    root = int(os.environ["WEZTERM_PANE"])
    floating = []
    for _ in range(3):
        floating.append(int(cli("spawn", "--pane-id", str(root),
                                "--floating-pane", "--", "sleep", "60")))
    state = panes()
    assert all(any(p["pane_id"] == pane and p["is_floating"] for p in state)
               for pane in floating)
    # Remove a non-active pane, followed by the active and remaining panes.
    for pane in (floating[1], floating[2], floating[0]):
        cli("kill-pane", "--pane-id", str(pane))
        wait_for(lambda: all(p["pane_id"] != pane for p in panes()))
    assert any(p["pane_id"] == root and not p["is_floating"] for p in panes())
    git_pane = int(cli("spawn", "--pane-id", str(root), "--floating-pane",
                       "--cwd", os.getcwd(), "--", *LAZYGIT))
    wait_for(lambda: "Commits" in cli("get-text", "--pane-id", str(git_pane)))
    subprocess.run(["wezterm", "cli", "send-text", "--pane-id", str(git_pane),
                    "--no-paste", "q"], check=True)
    wait_for(lambda: all(p["pane_id"] != git_pane for p in panes()))
    assert any(p["pane_id"] == root and p["is_active"] for p in panes())
    # Spawn from a full-screen program without --pane-id, so that the CLI has to
    # find the pane it runs in. An empty LESS ignores the user's less options.
    less_pane = int(cli("spawn", "--pane-id", str(root), "--cwd", os.getcwd(),
                        "--", "env", "LESS=", "less",
                        str(Path(__file__).resolve().parent / "README.md")))
    wait_for(lambda: "Floating pane" in cli("get-text", "--pane-id", str(less_pane)))
    command = shlex.join(["wezterm", "cli", "spawn", "--floating-pane",
                          "--cwd", ".", "--", *LAZYGIT])
    subprocess.run(["wezterm", "cli", "send-text", "--pane-id", str(less_pane),
                    "--no-paste", f"!{command}\r"], check=True)
    wait_for(lambda: any(p["is_floating"] for p in panes()))
    less_float = next(p for p in panes() if p["is_floating"])
    less_tab = next(p["tab_id"] for p in panes() if p["pane_id"] == less_pane)
    assert less_float["tab_id"] == less_tab
    float_pane = less_float["pane_id"]
    wait_for(lambda: "Commits" in cli("get-text", "--pane-id", str(float_pane)))
    subprocess.run(["wezterm", "cli", "send-text", "--pane-id", str(float_pane),
                    "--no-paste", "q"], check=True)
    wait_for(lambda: all(p["pane_id"] != float_pane for p in panes()))
    assert any(p["pane_id"] == less_pane and p["is_active"] for p in panes())
    # Return dismisses the "!done" prompt that less shows after a command.
    subprocess.run(["wezterm", "cli", "send-text", "--pane-id", str(less_pane),
                    "--no-paste", "\rq"], check=True)
    wait_for(lambda: all(p["pane_id"] != less_pane for p in panes()))
    return {"result": "passed", "root_pane": root,
            "checks": ["spawn three floating panes", "close non-active pane",
                       "close active and last panes", "render lazygit terminal output",
                       "quit lazygit and restore root pane",
                       "open floating lazygit from full-screen less",
                       "quit lazygit and return to less"]}


if __name__ == "__main__":
    try:
        result = run()
    except Exception as error:
        result = {"result": "failed", "error": repr(error)}
    Path(sys.argv[1]).write_text(json.dumps(result, indent=2) + "\n")
    sys.exit(result["result"] != "passed")
