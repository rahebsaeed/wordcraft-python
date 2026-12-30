from __future__ import annotations

import math
import pickle

import pytest

from wordcraft import RGB, Cm, Emu, Inches, Length, Mm, Pt, Twips


def test_length_conversions_are_exact_relations() -> None:
    inch = Inches(1)
    assert math.isclose(inch.points, 72.0)
    assert math.isclose(inch.twips, 1440.0)
    assert math.isclose(Cm(2.54).points, 72.0)
    assert math.isclose(Mm(25.4).points, 72.0)
    assert math.isclose(Twips(20).points, 1.0)
    assert math.isclose(Emu(914_400).inches, 1.0)
    assert Pt(72) == Inches(1)
    assert math.isclose(Cm(2.54).points, 72.0)
    assert math.isclose(Inches(1).centimeters, 2.54)
    assert math.isclose(Cm(1).millimeters, 10.0)


def test_length_arithmetic_and_ordering() -> None:
    total = Cm(1) + Mm(10)
    assert math.isclose(total.millimeters, 20.0)
    assert math.isclose((total - Mm(5)).millimeters, 15.0)
    assert math.isclose((Pt(10) * 3).points, 30.0)
    assert math.isclose((3 * Pt(10)).points, 30.0)
    assert math.isclose((Pt(30) / 3).points, 10.0)
    assert math.isclose(Pt(30) / Pt(10), 3.0)
    assert -Pt(2) == Pt(-2)
    assert abs(Pt(-2)) == Pt(2)
    assert Pt(1) < Cm(1) <= Inches(1) > Pt(5) >= Pt(5)
    with pytest.raises(ZeroDivisionError):
        Pt(1) / Pt(0)
    with pytest.raises(ZeroDivisionError):
        Pt(1) / 0
    assert Pt(2) != object()
    assert (Pt(2).__add__(1)) is NotImplemented


def test_length_rejects_bad_input() -> None:
    for bad in (True, "12", None):
        with pytest.raises(TypeError):
            Pt(bad)  # type: ignore[arg-type]
    for bad_number in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError):
            Pt(bad_number)
    with pytest.raises(ValueError):
        Length(1, _unit="furlong")


def test_length_pickle_roundtrip_and_repr() -> None:
    value = Cm(2.5)
    restored = pickle.loads(pickle.dumps(value))
    assert restored == value
    assert repr(Pt(12)) == "Length(12.0, _unit='pt')"
    assert str(Pt(12)) == "12pt"
    assert str(Pt(2.5)) == "2.5pt"
    assert str(Inches(1)) == "72pt"


def test_rgb_values_and_hex() -> None:
    colour = RGB(0x1F, 0x4E, 0x79)
    assert colour.hex == "1F4E79"
    assert str(colour) == "1F4E79"
    assert colour.css == "#1f4e79"
    assert RGB.from_hex("#1f4e79") == colour
    assert RGB.from_hex("1F4E79") == colour
    assert RGB.from_int(0x1F4E79) == colour
    assert RGB(0, 0, 0) == RGB.BLACK
    assert RGB(255, 255, 255) == RGB.WHITE
    assert hash(RGB(1, 2, 3)) == hash(RGB(1, 2, 3))
    assert repr(RGB(1, 2, 3)) == "RGB(1, 2, 3)"
    assert pickle.loads(pickle.dumps(colour)) == colour
    assert colour != object()


@pytest.mark.parametrize("channels", [(256, 0, 0), (-1, 0, 0), (0, 0, 300)])
def test_rgb_rejects_out_of_range(channels: tuple[int, int, int]) -> None:
    with pytest.raises(ValueError):
        RGB(*channels)


def test_rgb_rejects_bad_types_and_hex() -> None:
    with pytest.raises(TypeError):
        RGB(True, 0, 0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        RGB.from_hex("#12345")
    with pytest.raises(ValueError):
        RGB.from_hex("GGGGGG")
    with pytest.raises(TypeError):
        RGB.from_hex(123)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        RGB.from_int(True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        RGB.from_int(-1)
    with pytest.raises(ValueError):
        RGB.from_int(0x1000000)
