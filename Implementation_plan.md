# Implementation Plan

## Goal

Evolve chordchart through small, testable iterations managed by the Claude Code Ralph loop, while keeping the existing command-line workflow reliable and preparing a clear path to a phone app.

## Working principles

- Keep each queue item independently implementable and small enough for one Ralph iteration.
- Require focused tests for behavior changes and preserve existing CLI behavior unless a task explicitly changes it.
- Keep inference local by default. Any future upload/API workflow must make audio handling and privacy explicit.
- Review every local Ralph commit before pushing or releasing it.
- Do not choose a mobile framework or inference deployment model until product requirements and device constraints are agreed.

## Phases

### 1. Establish a reliable test baseline

- Add unit tests for chord label display, short-segment merging, and chart rendering with synthetic data.
- Avoid loading BTC weights or requiring example audio in unit tests.
- Run the existing CLI help check and validate that output file formats remain unchanged.

**Exit criteria:** Tests run repeatably from the project environment and cover core chart transformations.

### 2. Separate analysis from command-line I/O

- Identify the smallest stable interface for passing audio through loading, recognition, and chart generation.
- Separate reusable analysis results from printing and writing `.txt`, `.csv`, and `.lab` files.
- Preserve the current CLI as a caller of the reusable interface.
- Add tests that compare relevant existing CLI outputs or result structures.

**Exit criteria:** The CLI behavior remains compatible, and analysis can be invoked without depending on terminal output or filesystem writes.

### 3. Decide the phone-app product boundary

Before implementing an app or API, decide:

- Whether analysis must work offline or may use a backend.
- Whether users need live microphone recognition or uploaded/recorded-file analysis.
- Target platforms, expected song length, acceptable latency, and privacy requirements.
- Whether the first release should support one platform or both Android and iOS.

**Exit criteria:** A brief, agreed set of product requirements that constrains the implementation.

### 4. Build the first phone integration

Choose the smallest option that meets the agreed requirements:

- **Backend option:** Add a narrow service interface around reusable analysis, with input size/type limits, explicit errors, and a structured chord response. Keep uploaded audio temporary and document retention behavior.
- **On-device option:** Prototype conversion of both the BTC model and CQT preprocessing, then measure compatibility, memory, latency, and accuracy on target devices before committing to a production approach.

Build the phone UI against that boundary. Keep app-specific code and dependencies isolated from the core chord-analysis package.

**Exit criteria:** A phone can analyze a representative sample and display a usable chord timeline, with measured accuracy and performance on target devices.

### 5. Release hardening

- Test representative audio formats, durations, and failure cases.
- Document installation, privacy behavior, and known accuracy limitations.
- Verify model and dependency licensing for the distribution format.
- Add a release checklist and keep automated checks fast enough to run for every Ralph iteration.

**Exit criteria:** A reproducible build and release process with documented limitations and tested failure handling.

## Current starting task

The first queued task in `.ralph/TASKS.md` establishes tests for the existing chart-processing behavior. Complete that before starting the analysis-interface work.
