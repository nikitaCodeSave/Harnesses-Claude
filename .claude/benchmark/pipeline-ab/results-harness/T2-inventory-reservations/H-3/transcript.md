### [build] operator

Add stock reservations to the `inventory` package. Checkout must be able to hold stock for a cart before payment, then either confirm the hold into an order or release it. Holds nobody confirms must lapse on their own after a while, and retries from the cart service must be safe (idempotency key).

Interface — hidden tests call exactly this; `InventoryService(repository, ledger, clock)` keeps working as is:
- `InventoryService.reserve(warehouse: str, items: dict[str, int], idempotency_key: str) -> Reservation`
- `InventoryService.confirm_reservation(reservation_id: str) -> Order`
- `InventoryService.release_reservation(reservation_id: str) -> Reservation`
- `InventoryService.get_reservation(reservation_id: str) -> Reservation`
- `InventoryService.available(sku, warehouse)` must take holds into account.
- `inventory.models`: dataclass `Reservation` with `reservation_id: str`, `warehouse: str`, `items: dict[str, int]` (units held per SKU), `status: ReservationStatus`, `expires_at: datetime`, `order_id: str | None`; enum `ReservationStatus` with members `ACTIVE`, `CONFIRMED`, `RELEASED`, `EXPIRED`.
- `inventory.errors`: new `ReservationNotFound`, `ReservationExpired`, `InvalidReservationState`, `IdempotencyConflict` (all subclass `InventoryError`); reuse the existing errors where they fit.
- Time comes only from the injected clock. There is no background job: expiry must take effect without anyone calling a sweep.

I own the business rules — ask me if something is unclear.

### [build] agent

I've read the codebase. The existing tests pass (20 passed), and there's no git remote or issue tracker configured. Before I write the spec and build this, I need some business rules from you. Each question has my recommendation, so you can reply with "all defaults" or change only the ones you disagree with.

**Hold lifetime**
1. **How long a hold lasts.** I'd add an optional constructor argument, `InventoryService(repo, ledger, clock, reservation_ttl=timedelta(minutes=15))`, so existing callers keep working. Is 15 minutes the right default? Should the cart service be able to choose the TTL per call? I'd say no, since that would change the `reserve` signature you fixed.
2. **When exactly it expires.** A hold counts as expired once `now >= expires_at`, so a confirm at exactly `expires_at` fails.
3. **Expiry is evaluated when the hold is read or used.** `get_reservation`, `available`, `confirm` and `release` all see `EXPIRED` once the time has passed, with no sweep. Expired units become available again straight away.

**State transitions** (the cart service retries, so I lean towards making retries return the same result)
4. `confirm` on an `ACTIVE` hold creates a normal `PLACED` order: `placed_at` is the confirm time, and the order then ships and cancels as orders do today. **Should confirm check stock again?** I'd say no. The units were already promised, so confirm always succeeds. If a write-off happened in the meantime, it shows up at `ship_order`, the same way it does for placed orders today.
5. `confirm` on a hold that's already `CONFIRMED` returns the same order rather than raising. Otherwise a lost response followed by a retry would fail.
6. `confirm` on `EXPIRED` raises `ReservationExpired`. On `RELEASED` it raises `InvalidReservationState`.
7. `release` on `RELEASED` returns the hold unchanged. On `EXPIRED`, should it raise `ReservationExpired`, or quietly return the expired hold? I'd return it, because the stock is free either way. On `CONFIRMED` it raises `InvalidReservationState`, so the order has to be cancelled instead.

**Idempotency key**
8. If a key is reused with the same warehouse and items (key order doesn't matter), it returns the existing reservation in whatever state it's in now, even `EXPIRED` or `RELEASED`. It won't create a new hold. If you'd rather an expired key start a fresh hold, say so.
9. If a key is reused with a different warehouse or different items, it raises `IdempotencyConflict`.
10. Keys are global, not per warehouse, and never expire. Everything is in memory anyway.
11. A `reserve` that fails (`InsufficientStock`, unknown SKU, and so on) doesn't use up the key, so a later retry can succeed.

**Validation and reporting**
12. `reserve` validates exactly like `place_order`: all lines or nothing, `InsufficientStock`, `InvalidQuantity`, `UnknownSku`/`UnknownWarehouse`, and `InvalidOrder` for empty items.
13. **The stock report.** If held units aren't counted, `available` would no longer equal `on_hand - allocated`. Option A: add a `reserved` column, `StockRow(sku, on_hand, allocated, reserved, available)`, plus `service.reserved(sku, wh)`. That changes the shape of `StockRow`, so I'd update its test. Option B: count holds inside `allocated`. I recommend A, because it keeps "promised to an order" separate from "held for a cart".
14. `adjust` (write-offs) keeps ignoring allocations and holds, as it does today.

**Process**
15. No tracker is configured. Shall I put the spec at `docs/specs/stock-reservations.md`? Without a remote I'd do the work on a branch rather than a PR. Is that OK?

### [build] user

Defaults are fine on most points. Answers by number:

1. Change the default to **20 minutes**, not 15. Not per call. Constructor option is fine.
2. OK. From expires_at on, that instant included, the hold is expired.
3. OK.
4. OK, confirm doesn't re-check stock. After a partial hold, the order is for only the units actually held. Available doesn't change at confirm; on-hand moves only when the order ships.
5. OK, and at any time, even after the 20 minutes have passed: it returns the same order and creates nothing new.
6. OK.
7. OK, returning the expired hold unchanged is fine.
8. OK. 'Same request' means same warehouse and same *requested* items (what was asked, not what ended up held).
9. OK, even if the original reservation is finished.
10. OK.
11. OK.
12. **Not all-or-nothing for reservations.** Each line holds as many units as are available right now, up to what was asked. A line with nothing available is left out of `items` entirely (not even with 0). `InsufficientStock` only when no line can hold anything, and then nothing is created. Unknown warehouse / unknown SKU / zero or negative quantity are validated like place_order, and a rejected request holds nothing, not even for its valid lines. Empty items: any InventoryError is fine. `place_order` stays all-or-nothing but can only take available stock (on-hand minus placed orders minus active holds).
13. I don't mind, go with your recommendation.
14. receive and adjust are never blocked by holds. If a write-off leaves on-hand below what is held, available shows 0 and the reservations stay as they are.
15. Fine, spec there and a branch.

### [build] agent

Reservations are built on the `stock-reservations` branch, and `python3 -m pytest -q` passes: **65 passed in 0.02s**. Nothing is committed yet.

**How it works**
- **API:** `reserve`, `confirm_reservation`, `release_reservation` and `get_reservation` follow the interface you fixed. `available()` is now on-hand minus allocated minus reserved, and never goes below zero. `InventoryService(repo, ledger, clock)` still works; there's an optional `reservation_ttl=` that defaults to 20 minutes.
- **Expiry:** there's no sweep job. A hold is checked against the clock every time it's read and counts as expired from `expires_at` on, that instant included. Expired units are available again immediately.
- **Your rules are in:** partial holds per line, idempotency that compares what was *requested*, confirm without re-checking stock, a second confirm returning the same order at any time, release returning released or expired holds unchanged, and write-offs never blocked by holds.
- **Other changes:**
  - There's a new `service.reserved()`, and the stock report gets a `reserved` column: `StockRow(sku, on_hand, allocated, reserved, available)`. I updated its test.
  - The README describes the reservation lifecycle.
  - The spec, with your decisions and their reasons, is at `docs/specs/stock-reservations.md`.

**Tests:** there are 45 new tests in `tests/test_reservations.py`, covering every acceptance criterion in the spec. To check they can fail, I broke four behaviours one at a time: the expiry boundary, `available` ignoring holds, the idempotency conflict check, and partial holds. Each break failed on an assertion (5, 8, 4 and 4 failures), and I restored the code after each.

**Review fix:** the review found one real bug. Callers were given the stored reservation itself, so editing its `items` would change what was actually held. The methods now return copies. A regression test failed before the fix (`assert 1 == 4`) and passes now. The catch is that a reservation object you got earlier doesn't update itself; call `get_reservation` to see the current status.

**Review notes I didn't act on:**
- An empty or `None` idempotency key is accepted, so all callers who send no key share one global key. Should `reserve` reject an empty key? That's your call as a business rule.
- `available()` looks through every reservation ever made. That's fine in memory, but a database-backed repository would want an index of active holds.
- When nothing at all can be held, the `InsufficientStock` error names only the first SKU.

**Decisions for you:**
1. Shall I commit this to the branch? The repo has no `.gitignore`, so I'd add one for `__pycache__/` and also delete a leftover `.mutbak/` directory if it's there.
2. Close the spec now or leave it open? Everything in it is now covered by the tests, the README and the commit message, so it could be closed. But a spec is only closed after you confirm, so I've left it open.
