import pytest

from shop.cart import Cart, add_item, cart_total
from shop.errors import InvalidInput, NotFound
from shop.money import format_cents


def test_total_is_integer_cents():
    cart = Cart()
    add_item(cart, "MUG", 2)
    add_item(cart, "PEN", 1)
    assert cart_total(cart) == 2699


def test_rejects_non_positive_quantity():
    with pytest.raises(InvalidInput):
        add_item(Cart(), "MUG", 0)


def test_unknown_sku_is_not_found():
    with pytest.raises(NotFound):
        add_item(Cart(), "NOPE", 1)


def test_format_cents():
    assert format_cents(2699) == "26.99"
