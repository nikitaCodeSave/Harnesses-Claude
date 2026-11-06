class ShopError(Exception):
    pass


class NotFound(ShopError):
    pass


class InvalidInput(ShopError):
    pass
