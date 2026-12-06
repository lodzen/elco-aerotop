"""Decode live BSB heat pump operating status readings."""

from typing import Any

from .bsb_controls import bsb_point_number

STATUS_ADDRESS = "333788"  # Line 8006
DHW_ADDRESS = "330147"  # Line 8820, DHW output Q3


def controller_status(point: Any) -> str | None:
    """Return the controller label, falling back to the numeric status code."""
    number = bsb_point_number(point)
    if number is None or not number.is_integer():
        return None
    code = str(int(number))
    options = point.get("enumOptions")
    for option in options if isinstance(options, list) else ():
        if isinstance(option, dict) and str(option.get("value")) == code:
            label = option.get("text")
            if isinstance(label, str) and label.strip() and len(label) <= 255:
                return label.strip()
    return code
