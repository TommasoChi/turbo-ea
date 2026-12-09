from app.api.v1 import surveys
from app.core.rate_limit import limiter


def test_submit_response_is_rate_limited():
    """The suite switches the limiter off, so the registered route limit is what is checked."""
    name = f"{surveys.submit_response.__module__}.{surveys.submit_response.__name__}"
    assert [str(lim.limit) for lim in limiter._route_limits[name]] == ["120 per 1 minute"]
