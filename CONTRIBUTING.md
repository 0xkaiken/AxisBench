# Contributing to AxisBench

AxisBench is licensed under the [MIT License](LICENSE). Bug reports, fixes, documentation improvements, and feature pull requests are welcome.

## Development setup

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -e ".[dev]"
```

Run the local server:

```bash
python -m dash_app.server
```

## Checks before opening a pull request

```bash
ruff check . --output-format concise
python -m pytest tests/ -q
python -m pytest tests/e2e -q
```

Playwright E2E tests require Chrome locally or `python -m playwright install chromium` in CI.

## License for contributions

By submitting a pull request, you agree that your contributions are licensed under the MIT License.
