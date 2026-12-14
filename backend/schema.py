"""The one shape every part of the app uses to pass a chart around.

The vision model has to return exactly this. Anything else is rejected here, so
the rest of the code never has to wonder whether the data is clean.
"""

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr

# Strict numbers: 42000 is fine, "42,000" or "$42" is not. allow_inf_nan=False
# because a value of "infinity" can't be spoken or turned into a pitch.
Number = Union[StrictInt, Annotated[StrictFloat, Field(allow_inf_nan=False)]]

# An x position can also be a category, like "Jan" or "Texas".
XValue = Union[Number, Annotated[StrictStr, Field(min_length=1, max_length=200)]]


class _Model(BaseModel):
    # Unknown fields mean the model misunderstood the format, so refuse them.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Point(_Model):
    x: XValue
    y: Number


class Series(_Model):
    name: str = Field(default="", max_length=200)
    # Points are in left-to-right order, the same order they get played.
    points: list[Point] = Field(min_length=1, max_length=1000)


class ChartData(_Model):
    chart_type: Literal["bar", "line", "scatter", "pie", "other"]
    title: str = Field(default="", max_length=500)
    x_label: str = Field(default="", max_length=200)
    y_label: str = Field(default="", max_length=200)
    y_unit: str = Field(default="", max_length=50)
    series: list[Series] = Field(min_length=1, max_length=20)
    confidence: Literal["high", "medium", "low"]
    notes: str = Field(default="", max_length=2000)
