import pytest

from app.api.v1 import surveys
from app.core.rate_limit import limiter


@pytest.mark.parametrize(
    "handler",
    [surveys.submit_response, surveys.preview_cost_proposal, surveys.preview_license_proposal],
)
def test_replaying_routes_are_rate_limited(handler):
    """The suite switches the limiter off, so the registered route limit is what is checked.
    Each of these replays ops under the card's row lock, so the limit is kept low."""
    name = f"{handler.__module__}.{handler.__name__}"
    assert [str(lim.limit) for lim in limiter._route_limits[name]] == ["60 per 1 minute"]
