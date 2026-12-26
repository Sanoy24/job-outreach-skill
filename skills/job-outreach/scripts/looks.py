"""The two visual styles for CVs and cover letters."""

from __future__ import annotations

from dataclasses import dataclass

Color = tuple[float, float, float]
BLACK: Color = (0.0, 0.0, 0.0)
GREY: Color = (0.33, 0.33, 0.33)


@dataclass(frozen=True)
class Look:
    family: str
    accent: Color
    name_size: float
    name_upper: bool
    align: str   # "left" or "center"
    dates: str   # "inline" after the role, or flush "right"
    body: float
    margin: float

    def header_size(self) -> float:
        return self.body - 0.4  # contact lines; the same in a CV and its letter

    def body_size(self, letter: bool) -> float:
        return self.body + (0.9 if letter else 0)


STYLES = {
    "modern": Look(family="helvetica", accent=(0.12, 0.37, 0.75), name_size=22, name_upper=True,
                   align="left", dates="inline", body=9.8, margin=36.0),
    "classic": Look(family="times", accent=BLACK, name_size=22, name_upper=False,
                    align="center", dates="right", body=10.5, margin=40.0),
}
