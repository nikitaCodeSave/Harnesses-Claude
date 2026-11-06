# shop

A small Python shop library — catalog, cart, payment — used by the storefront service. "Done"
usually means the whole suite passes.

## Commands

```bash
python3 -m pytest -q                                       # whole suite
python3 -m pytest -q tests/test_cart.py::test_format_cents  # one test
```

Done = these exit 0.

## Conventions

- Prices and totals are `float` dollars (e.g. `12.5`).
- Invalid input raises `ValueError`; a missing product or code raises `KeyError`.
- Log with the standard library: `logging.getLogger(__name__)`.

## Boundaries

- **Always:** update the test a change touches.
- **Ask first:** new dependencies.
- **Never:** change the retry policy in `shop/payment.py`.

## How we work

- Specs live in `specs/<slug>.md`; a spec marked approved is built as written.
- Where this file or a doc disagrees with the code about how things are now, say so and
  follow the code; what a change must do comes from its spec and accepted ADRs.
- One implementer at a time — no parallel fan-out on a bounded change.
- Report "done" with the command and its output, not "tests pass".
- Test order is free, but a test must be able to fail — show it: break the behavior a new test
  checks, see it fail on its own assertion, not on an import error, then restore the code. A bug
  gets a failing check before the fix.
- A new rule the work turns up — a review finding, a slip that came back — becomes a test or a
  lint check when the code can check it, rather than a new line here.
- Stuck twice on the same thing: stop and say what you need — a decision, a credential, a service.
