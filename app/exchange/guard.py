"""Allow-list for exchange URLs. Anything that is not Binance demo is refused."""
from urllib.parse import urlsplit

DEMO_REST_HOST = "demo-fapi.binance.com"
DEMO_WS_HOST = "demo-fstream.binance.com"


class LiveUrlError(ValueError):
    """Raised for any URL outside the demo allow-list."""


def _check(url: str, scheme: str, host: str) -> str:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise LiveUrlError("Malformed exchange URL") from exc

    ok = (
        parts.scheme == scheme
        and parts.hostname == host
        and port in (None, 443)
        and parts.username is None
        and parts.password is None
    )
    if not ok:
        # Report only scheme and host: the query string can carry a signature.
        raise LiveUrlError(
            f"Blocked non-demo URL {parts.scheme}://{parts.hostname}. Only {scheme}://{host} is allowed."
        )
    return url


def assert_demo_rest_url(url: str) -> str:
    return _check(url, "https", DEMO_REST_HOST)


def assert_demo_ws_url(url: str) -> str:
    return _check(url, "wss", DEMO_WS_HOST)
