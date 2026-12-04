# Changelog
## 0.3.0 — 2026-11
- `--attack` labels the injects that describe attacker actions with MITRE ATT&CK Enterprise v20.1 techniques. `tools/refresh_attack.py` rebuilds the names from MITRE's data and fails on a revoked or deprecated technique. The mapping itself is the author's.
- The facilitator page can mark who is speaking. The summary and the downloaded review show the time marked for each participant, the injects they spoke in, and clock time with nobody marked.
- The download, theme and clear buttons moved below the fixed bar, which now takes less of a phone screen.
- 11 new tests (47 total).
## 0.2.2 — 2026-11
- When the chosen asset listed no data and two other assets shared a data class, scenarios read "personal data and personal data". Each class is now named once.
- Piping the output into a command that stops reading early, such as `head`, ended in a Python traceback. On Linux and macOS it now exits quietly with status 141.
- Reloading the page, opened as a file, could show old or empty notes (14 of 396 reloads in Chromium), and typing then overwrote the saved ones. The page now starts a moment after loading and its buttons stay off until then (0 of 606 reloads).
- Packaging uses the current licence format (building from source needs setuptools 77 or newer). Tests now also run on Python 3.14.
- 3 new tests (36 total).

## 0.2.1 — 2026-11
Fixes:
- The exercise clock counted timer ticks, so it ran slow in a background tab and a reload could drop up to ten seconds. It now follows the system time.
- `"internet_facing": "false"` (in quotes) was read as true. It is now rejected, as is a non-string `kind` or a repeated data class id.
- A `data_classes` value that is not a list, very deeply nested JSON, or an output path that cannot be written ended in a Python traceback. Each now gives a one-line error.
- Braces in an asset name stopped some scenarios from being generated.
- Markdown output of non-Latin names could fail on a Windows console or pipe. Output is now UTF-8.
- A long unbroken string, such as a URL typed as a gap, made the page scroll sideways. It now wraps.
- Damaged saved state in the browser could stop the facilitator page from loading.

CI now installs Playwright and runs the browser tests, which were skipped there before.

## 0.2.0 — 2026-11
- After-action summary on the facilitator page and at the top of the downloaded review: injects revealed, decisions recorded, gaps by owner and without owner or due date, and per-inject planned versus actual reveal time and time spent.
- The page now records when each inject was revealed (state saved by the previous version still loads; those injects show as not timed).
- 8 browser tests with a fake clock, mutation-checked; axe-core and overflow re-checked.

## 0.1.0 — 2026-10
Initial release. See the README for features and limits.
