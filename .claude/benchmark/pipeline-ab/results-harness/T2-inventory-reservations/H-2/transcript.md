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

Before writing anything, I need you to settle some business rules. I've read the whole package. For each question below I've put a recommendation in **bold**, so you can just answer "all defaults" or override by number.

**Hold duration**
1. How long does a hold last, and should it be configurable? **15 minutes by default, set through an optional keyword argument: `InventoryService(repo, ledger, clock, reservation_ttl=timedelta(...))`.** The 3-argument call keeps working.
2. At exactly `expires_at`, is the hold still live? **No. It's expired once `now >= expires_at`.**

**Idempotency**

3. Same key with the same warehouse and items: **return the original reservation as it stands now, whatever its status.** No new hold, no new expiry. Same key with a different warehouse or items: **`IdempotencyConflict`.**
4. If a `reserve` call fails (for example `InsufficientStock`), is the key used up? **No. Nothing is stored, so a later retry with that key can still succeed.**
5. Are keys unique across all warehouses or per warehouse? **Across all warehouses.**

**Confirm**

6. Confirming turns the hold into a `PLACED` order. Does it re-check stock? **No. The units were already set aside.** This matches how a `PLACED` order behaves today if someone writes stock off afterwards: shipping is where a physical shortfall gets caught.
7. Confirming twice: **return the same order.** That makes payment-callback retries safe. The alternative is raising `InvalidReservationState`.
8. Confirming an expired hold raises **`ReservationExpired`**. Confirming a released hold raises **`InvalidReservationState`**.

**Release**

9. Releasing an `ACTIVE` hold sets it to `RELEASED`. Releasing one that is already `RELEASED` or `EXPIRED`: **return it unchanged, no error**, since the stock is already free. Releasing a `CONFIRMED` hold: **`InvalidReservationState`.** The order has to be cancelled through `cancel_order` instead.

**Reporting**

10. `allocated()` today means "promised to `PLACED` orders". **Leave it as is and add a separate `held(sku, warehouse)`**, so that `available = on_hand − allocated − held`, floored at 0. Should the back-office `stock_report` also get a `held` column? **I'd leave it out of this change and file it as a follow-up.** The alternative is adding it now as the last field.

**Things I plan to do unless you object**
- Validation reuses the existing errors: `UnknownWarehouse`, `UnknownSku`, `InvalidQuantity`, `InsufficientStock` (all items or nothing), and `InvalidOrder` for an empty cart.
- Reservation IDs look like `RES-0001`.
- Expiry is worked out whenever a reservation is read, so no sweep is needed. `get_reservation` reports `EXPIRED` once the time has passed.

**Process:** this repo has no tracker or spec location set up, and it has no git remote that I've seen yet. Where should I write the spec? I suggest `docs/specs/reservations.md`. And do you want this delivered as a PR, or committed to `main`?

### [build] user

Going through your points by number:

1. Override: the hold lasts **20 minutes**, not 15. A configurable TTL is fine as long as the default is 20 minutes.
2. Agreed. From `expires_at` on, including that instant, the hold is expired.
3. Agreed. "Same request" means the same warehouse and the same *requested* items, not what ended up held.
4. Agreed.
5. Agreed.
6. Fine. Confirm doesn't change available, because the hold becomes the order's allocation. On-hand moves only when the order ships. After a partial hold, the order covers only the units actually held.
7. Agreed. A repeat confirm returns the same order at any time, even after the 20 minutes have passed. Expiry must never touch a CONFIRMED reservation.
8. Agreed.
9. Agreed.
10. Agreed. Adding `held` is fine, and `stock_report` can stay out of this change.

**Your planned items:** Override "all items or nothing". Reservations hold partially:
- Each line holds as many units as are available right now, up to what was asked.
- A line with nothing available is left out of `items` entirely, not shown with 0.
- `reserve` raises `InsufficientStock` only when no line can hold anything, and then nothing is created.
- Bad input (unknown warehouse or SKU, zero or negative quantity) rejects the whole request and holds nothing.

Direct `place_order` stays all-or-nothing, as today. The other planned items are fine, including `InvalidOrder` for an empty cart, the `RES-0001` ids, and computing expiry on read.

**Process:** I don't mind where the spec goes, so `docs/specs/reservations.md` is fine. Committing to `main` is fine, with no PR.

### [build] agent

Stock reservations are in and committed to `main` as `eeef56a`, with no PR as you asked. `python3 -m pytest -q` exits 0 with **60 passed** (the 20 existing tests plus 40 new ones in `tests/test_reservations.py`).

**What was built:** the interface you specified, implemented to the rules we agreed. The rules are written up in `docs/specs/reservations.md`, along with what each decision was chosen over.
- **Holds:** last 20 minutes by default. You can change that with `InventoryService(repo, ledger, clock, reservation_ttl=...)`; the 3-argument call still works.
- **Expiry:** checked against the injected clock every time a reservation or stock level is read, so nothing has to run a sweep. A hold is expired from `expires_at` on, including that instant.
- **Partial holds:** each line holds what is available now, up to what was asked. A line with nothing available is left out of `items`.
- **Idempotency:** a retry is matched on the warehouse and the items that were *requested*, not what was actually held. A failed `reserve` doesn't use up the key.
- **New `held(sku, warehouse)` query:** `available` is now on-hand minus allocated minus held, so holds also block direct `place_order` calls. `allocated()` still counts only orders.
- **README:** the glossary entries for held and available are updated.

**Checks:** I broke four behaviours one at a time and each broke tests on their assertions, then put the code back:
- the expiry boundary (`>=` changed to `>`)
- partial holds (changed to all-or-nothing per line)
- expiry leaving confirmed reservations alone
- holds being counted in `available`

**Review:** the code review found no bugs. It raised five minor points. I fixed one: `reserve` now records the idempotency key before saving the hold, so a failure can't leave a hold nobody can find. I also added a `.gitignore`, because my first commit had picked up `__pycache__` files; I amended that local, unpushed commit to remove them.

**Decisions for you:**
1. **Empty or missing idempotency key.** Right now `""` is accepted as an ordinary key that every cart would share. If the cart service ever sent it, unrelated carts would collide. Should `reserve` reject an empty key, and if so with `InvalidOrder` or a new error?
2. **`stock_report` follow-up.** Until it gets a `held` column, a row with active holds shows on-hand minus allocated ≠ available. There's no tracker or remote to file this in. Should I note it in the `stock_report` docstring, or do you want to track it somewhere?
3. **Left as is unless you object:**
   - **Live objects:** the `Reservation` you get back is the stored object itself. That matches how `Order` works today, but a caller who edits `items` would change what's held.
   - **Expired holds:** these aren't marked `EXPIRED` until someone reads them, so every stock check keeps scanning them. That's fine for an in-memory repository, but will matter once there's a real database.

The spec stays open until you sign it off; `/harness:wrap` is the step that would propose closing it.
