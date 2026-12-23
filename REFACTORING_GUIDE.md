# Refactoring Guide

## Goal

Bring this Python codebase to production quality without changing what it does.
Priorities: readability, maintainability, testability, performance.

## Ground rules

- Preserve existing behavior, including public APIs, CLI commands, config, environment variables, database schema and output formats.
- Do not rewrite working code without a clear reason you can state.
- Do not add features or new dependencies unless asked.
- If you find a bug, report it and ask before fixing it. Keep fixes separate from refactoring.
- Follow the project's existing conventions and tools unless they cause a real problem.

## Workflow

### 1. Understand

- Read the project structure, entry points, dependencies and tests before editing.
- Run the existing tests, linter and type checker. Record the results as the baseline.

### 2. Plan

- List the problems found, ordered by impact: security risks, oversized files, duplicated logic, unclear responsibilities, weak error handling, missing types.
- For each, give the proposed change, the reason and the risk.
- Show the plan and wait for approval before editing.

### 3. Refactor

- Work in small steps, one concern at a time.
- Where code you plan to change has no tests, first add tests that capture its current behavior.
- Run the checks after each step. Fix any new failure before moving on.

### 4. Verify

- Run the full test suite, linter and type checker, and compare with the baseline.
- Confirm the application still starts and imports cleanly.

## Code standards

### Structure

- Each module has one clear responsibility.
- Split large files by responsibility, not by line count. Treat about 300 lines as a prompt to look, not a hard limit.
- Keep business logic separate from I/O, framework and database code.
- Extract shared code when the duplicates change for the same reason.
- Avoid circular imports and catch-all modules such as `utils.py` or `helpers.py`.

### Simplicity

- Prefer functions over classes when there is no state to hold.
- Do not add layers, interfaces, factories or patterns that have only one use and no clear need.
- Delete code only after confirming nothing uses it.

### Python

- Add type hints to function signatures and public attributes. Avoid `Any` where a real type is known.
- Use names that say what a thing is or does.
- Use `pathlib`, context managers, dataclasses or Pydantic, and enums where they make code clearer.

### Errors and logging

- Catch specific exceptions. Never silently swallow one.
- Keep the original cause when re-raising (`raise ... from err`).
- Use `logging` for diagnostics, and never log secrets or personal data.

### Security

- No secrets in code. Load them from the environment or a secret store.
- Validate external input where it enters the system.
- Use parameterized database queries.
- Avoid `eval`, `exec`, unsafe deserialization and `shell=True` with external input.

### Comments

- Comment only to explain why something non-obvious is done.
- Remove comments that restate the code, and commented-out code.
- Keep docstrings short.

### Performance

- Fix clear waste, such as repeated queries in loops or blocking calls in async code.
- Measure before making code more complex for speed.

## Final report

Keep it short:

- What changed and why
- Test, lint and type check results, before and after
- Anything not verified
- Bugs or risks found but not fixed
