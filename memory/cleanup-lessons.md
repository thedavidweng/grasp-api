# Cleanup lessons

Notes from automated Daily cleanup runs. Append new findings; do not duplicate.

## 2026-12-18

- **Unreachable validator branch.** `scripts/validate-openapi.py` checked `key != key.lower()` only after `key in METHODS` had passed. `METHODS` is all lowercase, so that check could never fire, and an uppercase method such as `GET` got the generic "invalid path-item member" error. Fixed by running the lowercase check in the non-method branch. Uppercase methods are still rejected, and the diagnostic now names the real problem. Watch for: guards placed after a membership test that already rules them out.
- **Validation.** `check-agent-entrypoint.sh`, `check-conventions.sh`, and `validate-openapi.py` all pass (727 paths and operations). An ad hoc mutation check confirmed that uppercase methods get the lowercase error and unknown members still get the generic error. Ran on system Python 3.12.3 with PyYAML 6.0.1, not the pinned 3.15.3 and 6.0.3. There is no unit-test suite.
