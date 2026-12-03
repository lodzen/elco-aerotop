"""Numeric RVS generator readings and their unavailable states."""

import pytest

from custom_components.elco_aerotop.bsb_controls import BSB_WRITABLE_ADDRESSES
from custom_components.elco_aerotop.const import BSB_LIVE_POINTS
from custom_components.elco_aerotop.models import bsb_live_number


@pytest.mark.parametrize(
    ("point", "expected"),
    [
        ({"valueAsNumber": 0}, 0),
        ({"valueAsNumber": 1.21}, 1.21),
        ({"valueAsNumber": 0, "valueAsString": "4,25"}, 4.25),
        ({"valueAsNumber": 0, "valueAsString": "--"}, None),
        ({"valueAsNumber": 0, "osv": True}, None),
        ({"valueAsNumber": 0, "deviceFailure": True}, None),
        ({"valueAsNumber": 0, "commErrorCode": 12}, None),
        ({"valueAsNumber": 0, "bsbErrorCode": 1}, None),
        ({"valueAsNumber": 0, "anyError": True}, None),
        ({"valueAsNumber": False}, None),
        ({"valueAsNumber": 1, "enumOptions": [{"value": 1}]}, None),
        ({"valueAsNumber": 1, "fields": [{"name": "year"}]}, None),
        ({"valueAsNumber": float("nan")}, None),
        ({"valueAsNumber": "Infinity"}, None),
        ({"valueAsNumber": 10**400}, None),
        ({}, None),
        (None, None),
    ],
)
def test_bsb_live_number(point, expected):
    assert bsb_live_number(point) == expected


def test_generator_addresses_are_distinct_and_read_only():
    addresses = set(BSB_LIVE_POINTS.values())
    assert len(addresses) == 5
    assert addresses.isdisjoint(BSB_WRITABLE_ADDRESSES)
