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

I've read the whole package. Before I write the spec, I need you to decide some business rules. Each one has my recommended default, so you can answer "defaults are fine" or change only the ones you disagree with.

**Expiry**
1. **How long does a hold last?** I suggest 15 minutes by default, set with an optional keyword argument: `InventoryService(repo, ledger, clock, reservation_ttl=timedelta(minutes=15))`. Existing three-argument calls keep working.
2. **When does a hold count as expired?** I suggest from `now >= expires_at` onward. At exactly `expires_at` it is already expired.
3. **What does an expired hold look like?** Once the clock passes `expires_at`, `get_reservation` reports `EXPIRED` and `available()` no longer counts it. Nothing has to run for this to happen. Confirming it raises `ReservationExpired`.

**Confirm and release**
4. **Confirming twice:** I suggest the second call returns the same `Order` instead of raising an error. That makes confirm retry-safe too. The alternative is `InvalidReservationState`.
5. **Releasing:**
   - A second release of an already released hold returns it unchanged.
   - Releasing a confirmed hold raises `InvalidReservationState`.
   - Releasing an expired hold: should it also return it unchanged (the stock is already free), or raise `ReservationExpired`? I lean towards returning it unchanged.
6. **Confirming when stock shrank under the hold:** after a write-off, on-hand can drop below what is held. I suggest confirm still succeeds, because the hold was a promise. This matches how `adjust` treats placed orders today: it doesn't stop allocations from exceeding on-hand. The alternative is that confirm raises `InsufficientStock`.
7. **What the order looks like:** confirming creates a normal `PLACED` order through the existing order flow. Its `placed_at` is the confirm time, and the reservation's `order_id` is set to the new order's ID.

**Idempotency key**
8. **Same key, same warehouse and items:** returns the original reservation whatever its status is now, including `CONFIRMED`, `RELEASED` or `EXPIRED`. Is that right, or should a key whose hold expired or was released be reusable for a fresh hold?
9. **Same key, different warehouse or items:** raises `IdempotencyConflict`.
10. **Key scope:** one key space across all warehouses.
11. **Failed attempts:** a `reserve` that fails (for example with `InsufficientStock`) records nothing against the key, so a retry is checked again from scratch.

**Reporting**
12. **Visibility of holds:** I suggest `allocated()` stays orders only, with a new `held(sku, warehouse)` query. `available = on_hand - allocated - held`, never below zero. Should `stock_report` get a `held` column? That would change `StockRow`, which some callers may build by position. I suggest adding it as the last field.

**Process**
13. **Where the spec goes:** there's no issue tracker set up for this repo. Shall I write the spec to `docs/specs/stock-reservations.md` and ship the work as a pull request on a branch?

### [build] user

1. No, 20 minutes, not 15. Your optional kwarg is fine as long as the default is 20 min.
2. Agreed: expired from expires_at onward, that instant included.
3. Agreed. Expired holds stay retrievable with status EXPIRED. Only ACTIVE holds expire.
4. Agreed: second confirm returns the same order, creates nothing, even after the 20 minutes have passed.
5. Agreed on all three. Releasing an expired hold is a no-op returning it unchanged.
6. Don't mind, go with your recommendation.
7. Agreed. The order is for exactly the units held, so after a partial hold only those.
8. Yes, return the original in its current state, whatever it is; it doesn't move expires_at. A key is not reusable after the hold ends. Same-request comparison uses the requested items, not the held ones.
9. Agreed.
10. Agreed.
11. Agreed, a failed reserve leaves no trace.
12. Your design is fine: held() as a new query, available = on_hand - allocated - held, never below 0. A held column in the report is up to you.
13. Don't mind, go with your recommendation.

One thing you didn't ask, but it changes the design: reserve is partial, not all-or-nothing. Each line holds as many units as are available, up to what was asked. A line with nothing available is left out of items. reserve raises InsufficientStock only when no line can hold anything, and then nothing is created.

### [build] agent

Stock reservations are in, with every rule you set. They're committed on the branch `feat/stock-reservations` as two commits. I couldn't open a pull request because the repo has no git remote; add one and I'll push and open it.

`python3 -m pytest -q` exits 0 with `58 passed in 0.03s` (35 of them are new reservation tests).

**How it works**
- **Where it lives:** `reserve`, `confirm_reservation`, `release_reservation` and `get_reservation` are in `src/inventory/service.py`. There is also a new `held(sku, warehouse)` query, and `available()` now equals on-hand minus allocated minus held, never below zero.
- **Expiry:** an active hold counts as expired from `expires_at` onward. Every read checks this against the injected clock, so no sweep job is needed.
- **Hold length:** 20 minutes by default, changeable with the optional `reservation_ttl=` keyword. The three-argument constructor still works.
- **Partial holds:** each line holds what's available, up to the amount asked. `InsufficientStock` is raised only when no line gets anything, and then nothing is recorded: no reservation, no stored key, no reservation ID used up.
- **Idempotency:** the stored key is compared against the requested items, not the held ones. A retry returns the original reservation as it is now, and never moves `expires_at`.

**Spec:** the rules you decided, with why and what each was chosen over, are in `docs/specs/stock-reservations.md`. The README describes reservations too.

**Checks that the tests catch real breaks:** I broke the code four ways: expiry one instant late, all-or-nothing reserve, no conflict check, and holds left out of `available`. Each time the related tests failed on their assertions, and I restored the code afterwards.

**Report:** I left `stock_report` without a `held` column, so `StockRow` is unchanged. Its `available` value does include holds, and a test covers that.

**Review:** the code review found no correctness bugs. I fixed two small findings: a bare `assert` became an explicit check, and the hold-length validation got a test.

**Decisions for you:**
1. **Empty or missing idempotency key:** right now `""` is accepted as a real key, so two carts that both send no key would collide. I suggest rejecting it with `InvalidOrder`. Shall I?
2. **Returned reservations can be edited by callers:** `reserve` and `get_reservation` return the stored object itself. A caller who edits `res.items` changes what's held. I can make them return copies if you want that guarded.
3. **`held()` gets slower over time:** it goes through every reservation ever made in the warehouse, and finished ones are never removed. That's fine for now; I'd file it as a follow-up rather than optimise it here.

The repo also has no `.gitignore`, so `__pycache__/` shows up as untracked. I left it out of the commits.
