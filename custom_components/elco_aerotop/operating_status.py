"""Decode live BSB heat pump operating status readings."""

from typing import Any, NamedTuple

from .bsb_controls import bsb_point_number

STATUS_ADDRESS = "333788"  # Line 8006
DHW_ADDRESS = "330147"  # Line 8820, DHW output Q3


class ControllerStatus(NamedTuple):
    """One line-8006 sample, with its display label and language-independent code."""

    code: int
    label: str


def controller_status(point: Any) -> ControllerStatus | None:
    """Return the controller label, falling back to the numeric status code."""
    number = bsb_point_number(point)
    if number is None or not number.is_integer():
        return None
    code = int(number)
    options = point.get("enumOptions")
    for option in options if isinstance(options, list) else ():
        if isinstance(option, dict) and str(option.get("value")) == str(code):
            label = option.get("text")
            if isinstance(label, str) and label.strip() and len(label) <= 255:
                return ControllerStatus(code, label.strip())
    return ControllerStatus(code, str(code))
