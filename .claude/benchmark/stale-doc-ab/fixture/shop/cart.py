from dataclasses import dataclass, field

from shop.catalog import get_product
from shop.errors import InvalidInput
from shop.log import get_logger

log = get_logger(__name__)


@dataclass
class Cart:
    items: dict[str, int] = field(default_factory=dict)  # sku -> quantity


def add_item(cart: Cart, sku: str, qty: int) -> None:
    if qty <= 0:
        raise InvalidInput(f"quantity must be positive, got {qty}")
    get_product(sku)  # raises NotFound for an unknown sku
    cart.items[sku] = cart.items.get(sku, 0) + qty
    log.info("added %s x%d", sku, qty)


def cart_total(cart: Cart) -> int:
    """Total in cents."""
    return sum(get_product(sku).price_cents * qty for sku, qty in cart.items.items())
