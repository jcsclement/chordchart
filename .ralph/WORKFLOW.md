# Ralph workflow

The runner invokes Claude Code for one queued task per iteration. Claude must read `Agents.md`, implement only that task, run relevant checks, and mark the task complete only when its work is ready.

The runner then independently checks that:

1. Claude reported `RALPH_STATUS: COMPLETE`.
2. The task was marked `[x]` in `.ralph/TASKS.md`.
3. Python compilation, unittest discovery, and `chordchart.py --help` all pass.
4. The staged diff has no whitespace errors.

Only then does the runner create a local commit. It never pushes, amends commits, or resets changes. If an iteration fails, it leaves the worktree intact for inspection and stops.

## Queue format

Add work as Markdown checkboxes in `.ralph/TASKS.md`. Keep each task small enough for one implementation-and-test iteration. The runner always selects the first unchecked task.

## Starting safely

The runner requires a clean Git worktree on a branch whose name starts with `ralph/`. Start with a baseline commit, then create a dedicated branch before running it. Review commits and push them yourself when ready.
