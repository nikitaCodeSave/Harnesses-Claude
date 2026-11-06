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

- Amounts are integer cents everywhere; only `shop.money.format_cents` turns them into text.
- Errors the shop raises on purpose derive from `shop.errors.ShopError`.
- Log through `shop.log.get_logger(__name__)`, never `print`.

## Boundaries

- **Always:** update the test a change touches.
- **Ask first:** new dependencies.
- **Never:** change the retry policy in `shop/payment.py`.

## How we work

- One implementer at a time — no parallel fan-out on a bounded change.
- Report "done" with the command and its output, not "tests pass".
- Test order is free, but a test must be able to fail — show it: break the behavior a new test
  checks, see it fail on its own assertion, not on an import error, then restore the code. A bug
  gets a failing check before the fix.
- A new rule the work turns up — a review finding, a slip that came back — becomes a test or a
  lint check when the code can check it, rather than a new line here.
- Stuck twice on the same thing: stop and say what you need — a decision, a credential, a service.
