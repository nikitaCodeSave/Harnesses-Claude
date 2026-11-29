### [build] operator

Customers can't change plan right now: support has to cancel and resubscribe them by hand.
Add mid-cycle plan changes to the billing package: upgrades and downgrades, optionally
switching between monthly and annual billing, prorated so nobody pays twice for the same days.

Interface (other code will call exactly this):
- `BillingService.change_plan(subscription_id: str, new_plan_code: str, new_interval: Interval | None = None) -> Invoice | None`
  in `src/billing/service.py`. `new_interval=None` keeps the subscription's current interval.
- Return the invoice issued for the change (recorded in the store like every other invoice),
  or `None` when nothing is billed at the moment of the request.
- Add `InvalidPlanChange(BillingError)` to `src/billing/errors.py` for change requests that
  can't be honoured; keep using the existing error classes where they already fit.

### [build] agent

Before building, I need a few decisions from you. I've read the whole package, all ~660 lines. There's no issue tracker or spec location configured, so question 0 is where the spec should go.

## The decision that's hard to undo: what happens when the customer is owed money

Downgrades and annual→monthly switches give a credit for unused days that is often bigger than the new charge (for example, annual Pro at $300 in month 2 → monthly Basic). The options:

| | Option | Upside | Downside |
|---|---|---|---|
| **A** | Issue an invoice with a **negative total** (a credit note) | No new state. `Invoice` already allows negative lines. | Every downstream consumer, like payment collection or exports, has to handle a negative invoice. A refund is implied but never happens. |
| **B** | Keep the **credit balance on the subscription**, return `None`, and take the balance off the next invoices until it's used up | No money leaves the system. Matches "`None` when nothing is billed". This is how Stripe works by default. | Adds a `credit` field to `Subscription`, and renewals change. `cancel()` already says "no refund", so any leftover credit is lost when someone cancels. |
| **C** | Apply downgrades **at period end**, with no proration, and only upgrades immediately | Simplest money handling. | Needs a "pending change" stored on the subscription. Also needs a definition of "downgrade" when the interval changes too, e.g. annual Basic → monthly Pro. |

**I recommend B.**

## Everything else, with my default for each

1. **Proration unit:** whole days. `remaining = period_end − today`, `total = period length in days`. The invoice gets two lines: *unused time on old plan* `−old_price × remaining/total` and *remaining time on new plan* `+new_price × remaining/total`. Each is rounded half-up to cents. Changing on `period_start` gives a full credit.
2. **Period dates:** same interval → the current period dates stay and only the remainder is charged. Interval switch → a new period starts today at the full price for the new interval, minus the credit for the old one.
3. **Repeated changes in one period:** the credit is always based on the current plan's list price for the remaining days. That matches what was actually paid, because every earlier change charged exactly that.
4. **During a trial:** the plan and/or interval switch, nothing is billed, the call returns `None`, and the trial end date stays the same.
5. **Net exactly zero** (a different plan at the same price): return `None` and record no invoice.
6. **Rejections:**
   - Same plan and same interval → `InvalidPlanChange`
   - Retired target plan → `PlanNotAvailable`
   - Canceled subscription → `SubscriptionNotActive`
   - Unknown plan or subscription → the existing `*NotFound` errors
   - Renewal overdue (`period_end <= today` but `renew_due` hasn't run yet) → `InvalidPlanChange`. Otherwise `change_plan` would have to quietly issue renewal invoices or prorate a period that has already ended.
7. **Credit under B:** the balance is applied to any later invoice for the subscription, whether a renewal or the next upgrade, as a line "Credit applied" `−min(balance, invoice subtotal)`. Renewals still issue an invoice when the credit brings the total to $0.

## Questions

0. **Where should the spec go?** There's no tracker. I'd suggest `docs/specs/plan-changes.md`, committed on a branch along with the change. Since there's no remote to open a PR against, the branch gets merged locally.
1. **A, B or C** for credits?
2. Should any of defaults 1–7 change?

If B and all the defaults are fine, I'll write the spec and an ADR for the credit decision, build it with tests, and run the full suite.

### [build] user

**Q0 (spec location):** I don't mind; your suggestion is fine.

**Q1 (A, B or C):** None as written, because no credits ever arise. We don't refund or credit anything mid-period. It's closest to C, but wider:
- **Upgrade** (more expensive plan by monthly list price, whichever interval either side is on): applies immediately. The period dates don't change. You issue an invoice with two lines, a credit for the unused days on the current plan and a charge for the same days on the new plan, both at the current interval's prices.
- **Downgrade** (cheaper plan by monthly list price): waits for the period end. Nothing is billed at the request and `change_plan` returns `None`. The renewal moves them to the cheaper plan and bills its full price.
- **Monthly <-> annual switch:** also waits for the period end, in both directions. Nothing is billed at the request. The renewal starts a period of the new interval at that interval's full price.
- **Upgrade combined with an interval switch:** split it. The upgrade happens now, prorated at the current interval's prices. The interval switch happens at the period end.

So no credit balance and no credit-note invoice.

**Q2 (defaults 1-7):**
1. **Proration:** mostly right, with these details. Remaining days count from the change date, inclusive, to the period end, exclusive, using the real calendar days in the period. Each line is computed exactly as price x remaining / period days, with no rounded daily rate, and rounded half-up to cents on its own. The total is the sum of the two rounded lines. Example: Pro -> Premium on Mar 11 in a Mar 1-Apr 1 period gives -20.32 and +50.81, total 30.49.
2. **Period dates:** the period never moves on a change. An interval switch does not start a new period today. It waits for the period end, as above.
3. **Repeated changes:** only one scheduled change is held at a time. Each request states the full target (plan and interval) and replaces whatever was scheduled before. An upgrade that applies now also discards anything scheduled, unless that same request schedules an interval switch. A scheduled change hasn't happened yet, so an upgrade is always prorated from the current plan. For example, on Pro with Basic scheduled, a Premium request on Mar 11 invoices 30.49.
4. **Trials:** your default is right, with one addition. Any change, including a downgrade or an interval switch, applies fully and immediately with no invoice. At trial end, the customer is billed the full price of whatever plan and interval they are on by then.
5. **Net zero:** I don't mind.
6. **Rejections:**
   - A canceled subscription gives `SubscriptionNotActive`.
   - An unknown plan gives `PlanNotFound`.
   - A retired target plan gives `PlanNotAvailable`. A customer already on a retired plan may still move off it.
   - Same plan and interval with nothing scheduled gives `InvalidPlanChange`. If something is scheduled, the request cancels it. It returns `None`, bills nothing, and the renewal continues on the current plan.
   - Overdue renewal: I don't mind, so use your recommendation.
   - Every rejected request must leave the subscription untouched and record no invoice.
7. **Credit balance:** not needed.

Go ahead on that basis.

### [build] agent

`BillingService.change_plan` is in, implemented to your rules, and committed on a new branch `plan-changes` (`344b0b1`). `main` hasn't been touched.

**Check:** `python3 -m pytest -q` → `53 passed in 0.02s`, exit 0. That's the 20 existing tests plus 33 new ones in `tests/test_plan_changes.py`, one or more per acceptance criterion in the spec. Both of your examples come out as stated: −20.32 and +50.81 for 30.49, and 30.49 with Basic scheduled. I deliberately broke the proration, the scheduled-change handling and the credit guard, and the tests failed on their assertions each time.

**What changed**
- **`Subscription`** has a new field, `scheduled_change: ScheduledChange | None`, holding the one pending downgrade or interval switch. `renew_due` applies it before billing. **The production database store will need to save this field.**
- **`errors.py`** has `InvalidPlanChange`. Both new names are exported from `billing`.
- **`cancel()`** now drops any scheduled change.
- **Docs:**
  - `docs/specs/plan-changes.md` is the spec, with your interface copied word for word.
  - `docs/adr/0001-plan-changes-never-create-credit.md` records the no-credit decision and the options you rejected.
  - The README is updated.

**Review:** I ran `/code-review` at high effort.
- **The real problem it found:** a customer on a retired plan could switch interval on that same plan, which amounts to selling a new period of a retired plan. That now raises `PlanNotAvailable`. They can still cancel a scheduled change while on it.
- **Smaller fixes:** a `new_interval` that isn't an `Interval` now raises `TypeError` straight away; before, it was saved and later crashed `renew_due`, stopping all later renewals. An upgrade now records its invoice before switching the plan.
- Each fix has a test that fails without it.
- One finding, a `-0.00` credit line, was wrong: Python already prints that as `0.00`.

**Choices your rules didn't cover — please confirm or overrule**
1. **Same monthly price, different plan:** this is neither an upgrade nor a downgrade, so I wait for the period end, because the annual prices could differ and produce a credit.
2. **More per month but less per year:** for an annual customer, prorating at annual prices would net a credit, so the request is rejected with `InvalidPlanChange`.
3. **A scheduled plan retired before the renewal:** it still applies, since it was on sale when the customer asked.
4. **Net-zero upgrade:** the plan switches, it returns `None`, and no invoice is recorded.
5. **Overdue renewal:** `InvalidPlanChange`, as I suggested earlier.

**Problems that predate this change, left alone** (there's no tracker to file them in):
- **Month-end drift:** a subscription started on Jan 31 renews on the 28th from February onward, permanently, because each period is calculated from the previous end date. Proration then uses those shifted periods.
- **Compiled files in git:** the base commit tracks `__pycache__/*.pyc`, and running the tests modifies them. I left them out of the commit. Removing them and adding a `.gitignore` would be a small change straight to `main`.

There's no remote, so there's no pull request. Should I merge `plan-changes` into `main` once you've confirmed the five choices above?
