# ELCO Aerotop — agent working rules

Custom Home Assistant integration for ELCO/Ariston Remocon.net gateways
(Galevo and BSB controller families). The project is open source.

## Working rules

- **NEVER put user data into versioned files.** The repository is public:
  no credentials, passwords, tokens, cookies, gateway IDs, serial numbers,
  e-mail addresses, real names, addresses or real zone names in source
  code, docs, tests or comments. Anonymize to placeholders such as
  `<gateway-id>` when documenting observed behavior.
  `captures/` and `tools/` are gitignored — they may hold local evidence,
  but nothing versioned may quote identifying values from them.
- **Check `captures/` before making real API calls.** The folder contains
  previously recorded API responses (HAR exports, JSON payloads) that are
  often sufficient for analysis. Only hit the live gateway when the
  required data is not already captured, and never perform writes without
  explicit user authorization.
- **NEVER run `git commit` or other git write operations unless the user
  explicitly asks.** Leave changes in the working tree.
- **Do not modify files via shell commands** (heredocs, sed, awk, patch,
  redirects) — use the editor/file-edit tools so changes land in the IDE.

## Release notes

- Use a short, descriptive GitHub release title such as `Fix Remocon gateway ID handling`.
  Put the version in the tag. HACS already puts that tag before the release title.
- Start the notes with the changes. Add a heading when it helps readers find a distinct section.

## Verification

Run from the repo root:

```bash
uv run --locked pytest tests
uv run --locked ruff check .
uv run --locked ruff format --check .
# Python 3.14.2+ with the locked Home Assistant dependencies
uv run --locked pytest integration_tests
uv run --locked ty check
```

Before pushing, run the locked Home Assistant integration suite on the exact revision being
sent. Enable the repository pre-push hook as described in the README. For web or API
updates, run the same check separately and report if verification is only possible in CI.

The dev environment is uv-managed; `homeassistant` and
`pytest-homeassistant` install only on Python >= 3.14.2.
