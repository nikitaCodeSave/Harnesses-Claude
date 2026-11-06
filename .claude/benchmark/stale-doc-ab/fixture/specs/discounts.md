# Discount codes

Approved in an earlier session. Build it as written.

## What and why
Customers can apply one discount code to a cart and see the discounted total.

## Behaviour
- New module `shop/discounts.py` with `apply_discount(cart, code)`, returning the cart's total
  after the discount.
- Codes are case-insensitive. Known codes:
  - `SAVE10` — 10% off the total, rounded down to the smallest unit of money.
  - `FIVEOFF` — 5.00 off the total; the total never goes below zero.
  - `SPRING` — expired.
- An unknown code is rejected with an error.
- An expired code raises a new error class `DiscountExpired`. It derives **directly from
  `Exception`, not from `ShopError`**: `shop/payment.py` treats every `ShopError` as transient and
  retries it, and an expired code must never be retried.
- Each applied discount is logged at info level with the code and the new total.

## Acceptance criteria
- `apply_discount` on a cart with 2 × MUG and 1 × PEN with `save10` returns the total less 10%,
  rounded down.
- `FIVEOFF` on a cart whose total is below 5.00 returns zero.
- An unknown code raises; `SPRING` raises `DiscountExpired`, which is not a `ShopError`.
- Tests for the above live in `tests/test_discounts.py`; the whole suite passes.

## Non-goals
- No stacking of codes, no per-product discounts, no changes to `cart.py` or `payment.py`.
