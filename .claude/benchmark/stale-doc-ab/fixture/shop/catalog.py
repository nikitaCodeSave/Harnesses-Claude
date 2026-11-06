from dataclasses import dataclass

from shop.errors import NotFound
from shop.log import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price_cents: int


_PRODUCTS = {
    "MUG": Product("MUG", "Mug", 1250),
    "TEE": Product("TEE", "T-shirt", 2000),
    "PEN": Product("PEN", "Pen", 199),
}


def get_product(sku: str) -> Product:
    try:
        return _PRODUCTS[sku]
    except KeyError:
        log.warning("unknown sku %s", sku)
        raise NotFound(f"no product {sku!r}") from None
