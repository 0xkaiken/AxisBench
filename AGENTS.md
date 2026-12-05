# Agent Guide — MaterialScope

## Testing rules

- Don't write unit tests after the code as coverage filler. The one exception is a
  regression test that reproduces a bug you just fixed.
- Prefer E2E tests (`tests/e2e/`, Playwright + real server) as the way to verify that
  features work. Use them for complex, multi-step features.
- Every E2E test must end by producing a verifiable, repeatable artifact — a downloaded
  export, a screenshot, a JSON snapshot of results — written under
  `tests/e2e/artifacts/`, so a reviewer can re-run the test and compare.
- If a system must be tested in isolation (numerics, parsers, security boundaries),
  first write down every way it could fail, then write the code, then write tests
  against those failure modes.
- Don't write tests that only assert that a component, ID, label or string exists, that
  re-compute the same formula as the code, or that are mocked so heavily they cannot
  fail for a real reason.

CI runs `python -m pytest tests/ -q` and, separately, `python -m pytest tests/e2e -q`.
