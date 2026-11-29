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

Before building I need a few billing-policy decisions from you. The project's process starts non-trivial changes with an interview, and these choices decide what customers actually get charged.

What I found: `LineItem` already accepts negative amounts, so an invoice total can go below zero. There's no credit-balance or pending-change state anywhere. Renewals re-anchor on `period_end`. There's no issue tracker or git remote, so there's nowhere to look up existing specs or issues.

**1. Downgrades, where the customer is owed money.** This is the one that's hard to undo, so it's your call:
- **A. Credit-note invoice (my recommendation).** Issue one invoice now with a negative line crediting the unused days on the old plan and a positive line charging the remaining days on the new plan. The total can be negative. It adds no new state, but anything downstream that collects payment has to handle negative totals.
- **B. Credit balance.** Bill only the positive part and store the leftover credit on the subscription, to be used up by later renewals. This needs a new field on `Subscription` and changes to `_renew`.
- **C. Downgrade at period end.** Save a pending change and return `None`; the next renewal bills the new plan. There's no proration, but it needs pending-change state and changes to renewals. Upgrades would still be prorated immediately.

**2. Period dates.** If the interval stays the same, keep the current `period_end` and prorate both plans over the remaining days. If the interval changes (monthly to annual or back), start a new period today at the full new price, minus a credit for the unused days of the old period. Going from annual to monthly can produce a large credit, which falls under Q1.

**3. Proration math.** The fraction is days left (`period_end − today`) divided by the length of the period in days. Each line is rounded to cents on its own (half up), so the invoice total is exactly the sum of its lines.

**4. Trials.** A change during a trial switches the plan and/or interval right away, keeps the trial end date, bills nothing and returns `None`. The first paid period then uses the new plan.

**5. Rejections:**
- Same plan and same interval: `InvalidPlanChange`.
- Canceled subscription: `SubscriptionNotActive`.
- Unknown subscription or plan: `SubscriptionNotFound` / `PlanNotFound`.
- Retired target plan: `PlanNotAvailable`.
- Renewal already due (`period_end <= today`, `renew_due` not yet run): `InvalidPlanChange`. I'd reject this rather than quietly running the renewal inside `change_plan`.
- Open question: a customer on a retired plan who only switches interval. Is that "selling" the retired plan, which would be `PlanNotAvailable`, or allowed? I'd reject it.

**6. Where it goes.** With no tracker, I'd write the spec to `docs/specs/plan-change.md`. I'd build on a branch and commit locally, since there's no remote for a pull request. I'd also add an ADR in `docs/adr/` for whichever option you pick in Q1.

If you reply "go with your recommendations", I'll take A for Q1, reject for the open question in Q5 and the rest as written above. Otherwise, tell me which ones to change.

### [build] user

Q1: Don't go with A or B. Downgrades wait for the end of the period (your C). Nothing is billed, refunded or credited at the request. `change_plan` returns `None` and no invoice is recorded. The customer stays on the current plan until the period end, and the renewal then moves them to the cheaper plan at its full price. Upgrades are prorated immediately. Upgrade or downgrade is decided by the plans' monthly list price, whichever interval the customer is on or moving to.

Q2: Don't go with your version. Same interval: an upgrade keeps the current period dates and prorates as you describe. Interval switch: this also waits for the period end, in both directions. We never refund unused annual time, so there is no new period today and no credit. The renewal starts a period of the new interval at that interval's full price. Upgrade plus interval switch: split it. The upgrade happens now, prorated at the current interval's prices, and the interval switch happens at the period end.

Q3: Agreed. Remaining days run from the change date inclusive to the period end exclusive, over the real calendar days in the period. Compute each line exactly (price x remaining days / period days) and round it half-up on its own. The total is the sum of the two rounded lines.

Q4: Agreed. At trial end the customer is billed the full price of the plan and interval they're on by then.

Q5: Same plan and interval: if a change is scheduled, this cancels it, returns `None` and bills nothing. If nothing is scheduled, raise `InvalidPlanChange`. The other rejections (`SubscriptionNotActive`, `SubscriptionNotFound`, `PlanNotFound`, `PlanNotAvailable`) are as you listed, and a rejected request changes nothing. Renewal already due: I don't mind, your choice. Retired plan with an interval switch only: I don't mind, your choice. Customers on a retired plan can move off it like anyone else.

Q6: I don't mind where the spec goes or how you commit. If you write an ADR, it should record the decisions above, not option A.

### [build] agent

I've added `BillingService.change_plan` with the rules you settled, and committed it to a new branch, `plan-change` (`91af02f`). There's no git remote, so I committed locally instead of opening a pull request.

**Check:** `python3 -m pytest -q` passes 50 tests and exits 0. That's the 20 existing tests plus 30 new ones in `tests/test_plan_change.py`. To confirm the tests can fail, I broke three behaviours one at a time; each made its tests fail on their own assertions:
- deciding upgrades by the current interval's price instead of the monthly price
- truncating amounts instead of rounding half-up
- having the renewal ignore a scheduled change

**How it works:**
- **Upgrades** keep the current period dates. They issue an invoice today with two lines: the new plan for the remaining days, and a negative line for the same days of the old plan. Both use the current interval's prices and are rounded half-up separately. They're calculated in whole cents so no intermediate rounding can tip a result.
- **Downgrades, equal-price swaps and interval switches** are saved on the subscription as a pending change (a new `scheduled_change` field). The renewal applies it at the period end at full price. `change_plan` returns `None` and no invoice is recorded.
- **Upgrade plus interval switch** bills the upgrade now and schedules the interval switch.
- **Requesting the current plan and interval** cancels a scheduled change. A later request replaces an earlier one.
- **Trials:** changes apply at once and nothing is billed.

**The two choices you left to me:**
- A request made after a renewal is due but before `renew_due` has run is rejected with `InvalidPlanChange`.
- An interval-only switch on a retired plan is rejected with `PlanNotAvailable`.

**From the review:**
- I fixed one bug: a wrong-typed `new_interval` was saved silently, then crashed `renew_due` at the period end and stopped billing for every subscription after it. It now raises `TypeError` straight away.
- One finding was wrong (a supposed `-0.00` line), so I made no change for it.
- Not changed: an upgrade saves the subscription before recording its invoice. `subscribe` does the same, and the in-memory store can't fail between the two. Making it all-or-nothing would need transactions in the production store.

**Decision for you:** your rules allow a credit in one case. Upgrades are decided by monthly price but billed at the current interval's prices. If a plan is dearer monthly but cheaper annually, an annual customer's upgrade comes out negative. For example, moving from basic (10/100) to promo (20/80) halfway through the year gives about −10.08. Your catalogue fixtures don't have this, and nothing prevents it. The options are:
- reject such changes with `InvalidPlanChange`
- schedule them for the period end
- require plans to keep monthly and annual prices in the same order

The ADR mentions it, but nothing in the code guards against it yet.

**Files:**
- The spec is in `docs/specs/plan-change.md` and the decision record is `docs/adr/0001-plan-changes-defer-everything-but-upgrades.md`. It records your decisions; the credit-note option (A) appears only as rejected.
- `__init__.py` now exports `InvalidPlanChange` and the `ScheduledChange` type. The README is updated.
- The production database store will need to save the new `scheduled_change` field on subscriptions.

**Unrelated:** the `__pycache__/*.pyc` files are committed in the base commit, so every test run shows them as changed. I kept them out of my commit. Should I untrack them and add a `.gitignore`?
