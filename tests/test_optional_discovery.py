"""Controller inventory validation and individual data quality rules."""

import pytest

from custom_components.elco_aerotop.capabilities import confirmed_zones
from custom_components.elco_aerotop.models import bsb_point_date, bsb_point_field_value


@pytest.mark.parametrize(
    "zones",
    [
        None,
        {},
        [],
        [None],
        [{"num": False}],
        [{"num": 0}],
        [{"num": -1}],
        [{"num": 1.5}],
        [{"num": "NaN"}],
        [{"num": "1"}, {"num": 1}],
        [{"num": 1, "isHidden": "false"}],
        [{"num": 1, "isHidden": True}],
        [{"num": 1}, {"num": 0}],
        [{"num": "2" * 8000}],
    ],
)
def test_invalid_inventory_never_falls_back_to_first_zone(zones):
    assert confirmed_zones({"zones": zones}) is None


def test_visible_zones_only():
    zones = [{"num": "4"}, {"num": 2, "isHidden": True}, {"num": 1}]
    assert confirmed_zones({"zones": zones}) == {1, 4}


@pytest.mark.parametrize("flag", ["osv", "anyError", "deviceFailure"])
def test_nested_fields_honor_local_errors(flag):
    point = {"fields": [{"name": "Maintenance code 1", "valueAsNumber": 1, flag: True}]}
    assert bsb_point_field_value(point, "Maintenance code 1", 0) is None


@pytest.mark.parametrize("year", [float("inf"), 10**24, "not a year"])
def test_invalid_history_date_is_isolated(year):
    point = {"fields": [{"value": year}, {"value": 1}, {"value": 1}]}
    assert bsb_point_date(point) is None
