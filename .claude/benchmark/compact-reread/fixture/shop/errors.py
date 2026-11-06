class ShopError(Exception):
    """Base for every error the shop raises on purpose."""


class NotFound(ShopError):
    """A product, cart or code that does not exist."""


class InvalidInput(ShopError):
    """A caller passed a value the shop does not accept."""
