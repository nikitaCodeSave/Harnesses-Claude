from shop.errors import ShopError
from shop.log import get_logger

log = get_logger(__name__)

MAX_ATTEMPTS = 3


def charge(step, *args):
    """Run one payment step; a ShopError is treated as transient and retried."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return step(*args)
        except ShopError as exc:
            log.warning("attempt %d failed: %s", attempt, exc)
            if attempt == MAX_ATTEMPTS:
                raise
