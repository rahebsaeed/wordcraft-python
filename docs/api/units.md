# Units and colours

Value objects for lengths and sRGB colours. Lengths are stored in typographic points
(1/72 inch), matching Word's layout units, and convert exactly to inches, centimetres,
millimetres, twips (1/20 point) and EMU (1/914400 inch). `RGB` carries 8-bit channels
and formats as Word's six-digit `RRGGBB` hex value.

```python
from wordcraft import Cm, Inches, Pt, RGB

margin = Cm(2.5)
print(margin.points, margin.inches, margin.twips)
print(Pt(11) + Pt(2), Inches(1) / Cm(2.54))

accent = RGB(0x1F, 0x4E, 0x79)
print(accent.hex)                 # 1F4E79
print(RGB.from_hex("#1F4E79") == accent)
```

These objects are used to pass explicit numeric values to commands today (for example
`RGB(...).hex` for `format.color`, or `.points` where a command takes points); typed
builders that accept `Length` directly are built on top of them.

::: wordcraft.Length

::: wordcraft.Pt

::: wordcraft.Inches

::: wordcraft.Cm

::: wordcraft.Mm

::: wordcraft.Twips

::: wordcraft.Emu

::: wordcraft.RGB
