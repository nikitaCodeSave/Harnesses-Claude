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

Before I write code, I need some billing decisions from you. Once a customer has been invoiced under a policy, changing it is hard, and the code doesn't settle these. I've given my recommendation for each, so you can just reply "go with the recommendations" or override individual points.

**What I found:** there's no git remote and no issue tracker set up, so I couldn't search for related issues. `LineItem` already accepts negative amounts, so credit lines work without changing the model.

### 1. Downgrades (the most important choice)
A downgrade means the unused days on the old plan are worth more than the remaining days on the new one.
- **A. Credit on the invoice now.** Issue an invoice for the change with a credit line for the unused old plan and a charge line for the new plan. The total can be negative, and that invoice counts as the credit note. It's simple and symmetric with upgrades.
- **B. Downgrade takes effect at renewal.** Change nothing now and return `None`; the next renewal bills the new plan. There's no credit to handle, but it needs a "pending plan" field on `Subscription` and changes to the renewal logic.
- **C. Prorate now, carry the credit forward.** Never issue a negative invoice; keep a credit balance and apply it to the next invoice. This needs a balance concept that doesn't exist yet.

**Recommendation: A.** It's the smallest change and keeps each invoice self-explanatory. The catch is that whatever consumes invoices has to cope with a negative total.

### 2. Proration rule
- Prorate by **days**: credit = old price × (unused days / days in the current period), charge = new price × the days covered / days in the new period. Round each line to the cent, half up.
- The change takes effect **today**, so today counts as unused on the old plan.

### 3. Period boundaries
- **Same interval** (e.g. basic monthly → pro monthly): keep the current `period_end` and prorate the new plan over the remaining days.
- **Interval switch** (monthly ↔ annual): start a new full period of the new interval today. The invoice credits the unused part of the old period and charges a full new period. Annual → monthly will usually come out as a net credit, which is handled by your answer to question 1.

### 4. Edge cases
| Case | Recommendation |
|---|---|
| Same plan and same interval | raise `InvalidPlanChange` |
| Same plan, different interval | allowed (it's an interval switch) |
| Unknown or retired target plan | `PlanNotFound` / `PlanNotAvailable` (the errors that already exist) |
| Canceled subscription | `SubscriptionNotActive` |
| Subscription in a trial | swap the plan and interval, keep the trial end date, return `None` |
| Renewal overdue (`period_end <= today`, `renew_due` not run yet) | raise `InvalidPlanChange` rather than silently billing missed periods |
| Change nets to exactly $0.00 | still issue the invoice (credit and charge lines that sum to zero) as an audit trail |

### 5. Process
Your project rules ask me to write a spec before building, in the tracker your config names, but none is configured. Should I put it in `docs/specs/plan-changes.md` and deliver the work as a branch, or just commit to `main`? Also, should I record the downgrade policy (question 1) as an ADR in `docs/adr/`? It fits the criteria: hard to reverse, and the result of a real trade-off.

### [build] user

Some of these need correcting.

**1. Downgrades:** Go with B, not A. A move to a cheaper plan waits for the end of the period. Nothing is billed, refunded or credited at the request, `change_plan` returns `None`, and no invoice is recorded. The customer keeps the current plan until the period end. The renewal then moves them to the cheaper plan and bills its full price. "Cheaper" is decided by the plans' monthly list price, whatever interval they are on or moving to. This also applies to a downgrade combined with a switch to annual. Only one change can be scheduled at a time, and a new request replaces the old one.

**2. Proration:** Days are fine, but the rule is different from yours.
- Fraction = remaining days / actual calendar days in the current period.
- Remaining days run from the change date, inclusive, to the period end, exclusive.
- Both lines use the same remaining days and the prices of the interval the customer is currently on.
- Each line is computed exactly (price × remaining / period days) and rounded half-up to cents on its own. The total is the sum of the two rounded lines.
- Upgrades only: an upgrade applies right away and the period does not move.

**3. Period boundaries:** An interval switch (monthly ↔ annual) does not start a new period today. It waits for the period end in both directions, and we never refund unused annual time. At renewal a period of the new interval starts and bills that interval's full price. If an upgrade comes together with an interval switch, split it. The upgrade happens now, prorated at the current interval's prices. The interval switch happens at the period end.

**4. Edge cases:**
- **Same plan and same interval:** If something is scheduled, this cancels it and returns `None` with nothing billed. If nothing is scheduled, raise `InvalidPlanChange`.
- **Same plan, different interval:** This is allowed as a scheduled switch.
- **Unknown or retired target plan:** `PlanNotFound` / `PlanNotAvailable`, as you proposed. Customers already on a retired plan can still move off it.
- **Canceled subscription:** `SubscriptionNotActive`.
- **Trial:** Any change during a trial (up, down or interval) applies immediately in full. Return `None` and record no invoice. The trial end date does not move. At trial end the customer is billed the full price of whatever plan and interval they are on by then.
- **Overdue renewal and net $0.00 invoice:** I don't mind either way, so go with your recommendation.
- **Rejected requests:** They change nothing. No invoice is recorded and the subscription is untouched.

**5. Process:** I don't mind where the spec goes, whether you use a branch or `main`, or whether you write an ADR. Go with your recommendation.

### [build] agent

I've added `BillingService.change_plan` with the interface you specified. It's committed on the branch `plan-changes` (50f8bca). There's no git remote, so I couldn't open a pull request.

**Check:** `python3 -m pytest -q` → `49 passed`, exit 0. That's 20 existing tests and 29 new ones in `tests/test_change_plan.py`.

**How it works:**
- **Upgrades** apply now and return an invoice. It has two lines, a credit for the old plan and a charge for the new one. Both use the current interval's prices and the remaining days over the period's actual length, and each line is rounded half-up on its own. The period stays the same.
- **Downgrades** (decided by monthly list price) and **interval switches** return `None`. They're stored on the subscription as a pending change, and the renewal applies it and bills the new plan in full. An upgrade combined with an interval switch is split into the immediate upgrade and a pending switch.
- Your other rules are implemented as you set them: trials, replacing or cancelling a pending change, retired plans, and rejections that change nothing. Overdue renewals are rejected and $0.00 invoices are still issued, as I recommended.
- `cancel` now also clears a pending change, so a canceled subscription doesn't show a change that will never happen.
- **Docs:** the spec is in `docs/specs/plan-changes.md`, the deferral policy is recorded as ADR `docs/adr/0001-defer-downgrades-and-interval-switches.md`, and the README is updated.

**Testing the tests:** I broke the code seven ways, one at a time: dropping the change date from the day count, comparing interval prices instead of monthly ones, ignoring pending changes at renewal, banker's rounding, a stricter retired-plan check, accepting overdue renewals, and not clearing on cancel. The tests caught every one, and the code is restored. The retired-plan break was missed at first, so I added a test for it.

**Two questions for you.** Both are policy calls, so the code currently follows your rules as written:
1. **An upgrade can produce a negative invoice.** Upgrades are decided by monthly price but billed at the current interval's prices. Example: a plan costing 12/month or 90/year versus basic at 10/month or 100/year. A customer on annual basic moving to it mid-year counts as upgrading, but gets an invoice of about −5.04. Options:
   - Keep it as is.
   - Treat such changes like downgrades and apply them at period end.
   - Reject them.
   
   I'd pick applying them at period end, because then no invoice can ever be negative.
2. **A pending downgrade to a plan retired before the period end** still goes through at renewal, on the reasoning that it was sold when the customer asked. The alternative is to drop it at renewal.

**Also worth knowing:**
- `src/billing/__pycache__/*.pyc` files are tracked in git, and every test run modifies them. I left them out of the commit. I'd suggest untracking them and adding `__pycache__/` to `.gitignore`; I haven't changed that.
- Any real store implementation needs to save the new `Subscription.scheduled_change` field.

### [build] user

The developer reported the feature as built, so I have nothing further to review.

### [build] agent

Understood. Before you close this out, three things are still open:

- **Nothing is on `main` yet.** The work is only on the `plan-changes` branch (commit 50f8bca). If you want it on `main`, tell me and I'll merge it. Otherwise it stays on the branch until you decide.
- **Two policy questions are unanswered**, and the spec in `docs/specs/plan-changes.md` stays open until they're settled:
  1. An upgrade (decided by monthly price) can produce a negative invoice for an annual customer when the new plan's annual price is lower. I'd recommend treating those changes like downgrades and applying them at period end.
  2. A pending downgrade to a plan that is retired before the period end still goes through at renewal. The alternative is to drop it.

  Until you answer, the code follows your rules as written.
- **The tracked `__pycache__/*.pyc` files** are still in git and change on every test run. I'd suggest untracking them and adding `__pycache__/` to `.gitignore`, but I haven't made that change.

If you'd rather defer any of these, I can write them up as notes in the repo so they aren't lost.
