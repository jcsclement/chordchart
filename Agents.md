# Agent instructions

## Project context

Chordchart is a local Python CLI that converts audio into chord charts. The main flow is in `chordchart.py`; audio loading is in `chordlib/audio.py`; recognition engines are in `chordlib/engines.py`; chart decoding and rendering are in `chordlib/chart.py`. BTC model weights are bundled under `chordlib/models/`.

## Working rules

- Read the task queue and work on exactly its first unchecked task. Keep changes scoped to that task.
- Preserve the existing CLI behavior and output formats unless a task explicitly requires a change.
- Prefer focused tests using synthetic data. Do not download model weights, install packages, process personal audio, or add large generated artifacts unless the task explicitly requires it.
- Run the relevant tests and checks; report any checks that could not be run and why.
- Do not commit, push, switch branches, or discard changes. The `ralph.ps1` runner validates and commits completed iterations.
- Do not mark a task complete unless its implementation and relevant tests are complete.

## Validation baseline

Unit tests live in `tests/` and run with `python -m unittest discover -v`; `tests/test_chart.py` covers chord display, segment merging and chart rendering with synthetic data. For every iteration, the runner checks Python compilation, unittest discovery, and the CLI help command. Add focused tests for behavior introduced or fixed by a task.
