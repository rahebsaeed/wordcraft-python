"""Length and colour value objects.

Lengths are stored in typographic points (1/72 inch), the unit Word's layout
uses, and convert exactly to inches, centimetres, millimetres, twips
(1/20 point) and EMU (1/914400 inch). Colours are 8-bit sRGB values that format
as Word's six-digit ``RRGGBB`` hex strings.
"""

from __future__ import annotations

import math
from typing import overload

__all__ = ["Cm", "Emu", "Inches", "Length", "Mm", "Pt", "RGB", "Twips"]

_POINTS_PER_INCH = 72.0
_CENTIMETERS_PER_INCH = 2.54
_TWIPS_PER_POINT = 20.0
_EMU_PER_INCH = 914_400.0


def _number(value: float | int, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{what} must be a number, not {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{what} must be finite")
    return result


class Length:
    """A physical length, stored in points.

    Prefer the constructors :func:`Pt`, :func:`Cm`, :func:`Mm`,
    :func:`Inches`, :func:`Twips` and :func:`Emu`; they read like the value
    they produce (``Cm(2.5)``, ``Pt(11)``).
    """

    __slots__ = ("_points",)

    def __init__(self, points: float | int, *, _unit: str = "pt") -> None:
        value = _number(points, "length")
        if _unit == "in":
            value *= _POINTS_PER_INCH
        elif _unit == "cm":
            value *= _POINTS_PER_INCH / _CENTIMETERS_PER_INCH
        elif _unit == "mm":
            value *= _POINTS_PER_INCH / (_CENTIMETERS_PER_INCH * 10.0)
        elif _unit == "twip":
            value /= _TWIPS_PER_POINT
        elif _unit == "emu":
            value /= _EMU_PER_INCH / _POINTS_PER_INCH
        elif _unit != "pt":
            raise ValueError(f"unknown length unit {_unit!r}")
        self._points = value

    @property
    def points(self) -> float:
        """The length in points (1/72 inch)."""
        return self._points

    @property
    def inches(self) -> float:
        """The length in inches."""
        return self._points / _POINTS_PER_INCH

    @property
    def centimeters(self) -> float:
        """The length in centimetres."""
        return self.inches * _CENTIMETERS_PER_INCH

    @property
    def millimeters(self) -> float:
        """The length in millimetres."""
        return self.centimeters * 10.0

    @property
    def twips(self) -> float:
        """The length in twips (1/20 point)."""
        return self._points * _TWIPS_PER_POINT

    @property
    def emu(self) -> float:
        """The length in English Metric Units (1/914400 inch)."""
        return self.inches * _EMU_PER_INCH

    def __add__(self, other: object) -> Length:
        if isinstance(other, Length):
            return Length(self._points + other._points)
        return NotImplemented

    def __sub__(self, other: object) -> Length:
        if isinstance(other, Length):
            return Length(self._points - other._points)
        return NotImplemented

    def __mul__(self, other: object) -> Length:
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            return Length(self._points * _number(other, "factor"))
        return NotImplemented

    def __rmul__(self, other: object) -> Length:
        return self.__mul__(other)

    @overload
    def __truediv__(self, other: Length) -> float: ...

    @overload
    def __truediv__(self, other: float | int) -> Length: ...

    def __truediv__(self, other: object) -> float | Length:
        if isinstance(other, Length):
            if other._points == 0.0:
                raise ZeroDivisionError("division by a zero length")
            return self._points / other._points
        if isinstance(other, (int, float)) and not isinstance(other, bool):
            divisor = _number(other, "divisor")
            if divisor == 0.0:
                raise ZeroDivisionError("division by zero")
            return Length(self._points / divisor)
        return NotImplemented

    def __neg__(self) -> Length:
        return Length(-self._points)

    def __abs__(self) -> Length:
        return Length(abs(self._points))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Length):
            return self._points == other._points
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._points)

    def __lt__(self, other: object) -> bool:
        if isinstance(other, Length):
            return self._points < other._points
        return NotImplemented

    def __le__(self, other: object) -> bool:
        if isinstance(other, Length):
            return self._points <= other._points
        return NotImplemented

    def __gt__(self, other: object) -> bool:
        if isinstance(other, Length):
            return self._points > other._points
        return NotImplemented

    def __ge__(self, other: object) -> bool:
        if isinstance(other, Length):
            return self._points >= other._points
        return NotImplemented

    def __str__(self) -> str:
        return f"{_trim(self._points)}pt"

    def __repr__(self) -> str:
        return f"Length({self._points!r}, _unit='pt')"

    def __reduce__(self) -> tuple[type[Length], tuple[float]]:
        return (Length, (self._points,))


def _trim(value: float) -> str:
    if value == int(value):
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def Pt(value: float | int) -> Length:
    """A length in points (1/72 inch)."""
    return Length(value, _unit="pt")


def Inches(value: float | int) -> Length:
    """A length in inches."""
    return Length(value, _unit="in")


def Cm(value: float | int) -> Length:
    """A length in centimetres."""
    return Length(value, _unit="cm")


def Mm(value: float | int) -> Length:
    """A length in millimetres."""
    return Length(value, _unit="mm")


def Twips(value: float | int) -> Length:
    """A length in twips (1/20 point)."""
    return Length(value, _unit="twip")


def Emu(value: float | int) -> Length:
    """A length in English Metric Units (1/914400 inch)."""
    return Length(value, _unit="emu")


def _byte(value: int, channel: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{channel} must be an int from 0 to 255, not {type(value).__name__}")
    if not 0 <= value <= 255:
        raise ValueError(f"{channel} must be from 0 to 255, not {value}")
    return value


class RGB:
    """An 8-bit sRGB colour.

    ``RGB(0x1F, 0x4E, 0x79)`` or ``RGB.from_hex("#1F4E79")``. Its string form is
    Word's six-digit ``RRGGBB`` value.
    """

    __slots__ = ("b", "g", "r")

    def __init__(self, r: int, g: int, b: int) -> None:
        self.r = _byte(r, "red")
        self.g = _byte(g, "green")
        self.b = _byte(b, "blue")

    @property
    def hex(self) -> str:
        """The colour as ``RRGGBB`` (no leading ``#``)."""
        return f"{self.r:02X}{self.g:02X}{self.b:02X}"

    @property
    def css(self) -> str:
        """The colour as ``#rrggbb`` for HTML/CSS."""
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

    @classmethod
    def from_hex(cls, value: str) -> RGB:
        """Parse ``RRGGBB`` or ``#RRGGBB`` (case-insensitive)."""
        if not isinstance(value, str):
            raise TypeError(f"hex colour must be a string, not {type(value).__name__}")
        digits = value.strip()
        if digits.startswith("#"):
            digits = digits[1:]
        if len(digits) != 6:
            raise ValueError(f"hex colour must have six digits, got {value!r}")
        try:
            number = int(digits, 16)
        except ValueError as exc:
            raise ValueError(f"hex colour has a non-hex digit: {value!r}") from exc
        return cls((number >> 16) & 0xFF, (number >> 8) & 0xFF, number & 0xFF)

    @classmethod
    def from_int(cls, value: int) -> RGB:
        """Build a colour from a ``0xRRGGBB`` integer."""
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"colour integer must be an int, not {type(value).__name__}")
        if not 0 <= value <= 0xFFFFFF:
            raise ValueError(f"colour integer must be from 0x000000 to 0xFFFFFF, not {value:#x}")
        return cls((value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, RGB):
            return (self.r, self.g, self.b) == (other.r, other.g, other.b)
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.r, self.g, self.b))

    def __str__(self) -> str:
        return self.hex

    def __repr__(self) -> str:
        return f"RGB({self.r}, {self.g}, {self.b})"

    def __reduce__(self) -> tuple[type[RGB], tuple[int, int, int]]:
        return (RGB, (self.r, self.g, self.b))


RGB.BLACK = RGB(0, 0, 0)  # type: ignore[attr-defined]
RGB.WHITE = RGB(255, 255, 255)  # type: ignore[attr-defined]
RGB.RED = RGB(255, 0, 0)  # type: ignore[attr-defined]
RGB.GREEN = RGB(0, 128, 0)  # type: ignore[attr-defined]
RGB.BLUE = RGB(0, 0, 255)  # type: ignore[attr-defined]
