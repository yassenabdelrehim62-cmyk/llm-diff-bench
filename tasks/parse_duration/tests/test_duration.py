import pytest

from duration import parse_duration


@pytest.mark.parametrize("text, expected", [
    ("1h30m", 5400.0),
    ("1h 30m", 5400.0),
    ("2d 4h", 187200.0),
    ("90s", 90.0),
    ("1m30s", 90.0),
    ("250ms", 0.25),
    ("1.5h", 5400.0),
    ("0s", 0.0),
    ("1d2h3m4s5ms", 93784.005),
    ("  45m  ", 2700.0),
    ("1H30M", 5400.0),
    ("10MS", 0.01),
    ("1h\t\t15m", 4500.0),
])
def test_valid(text, expected):
    result = parse_duration(text)
    assert isinstance(result, float)
    assert result == pytest.approx(expected)


def test_ms_is_not_minutes_plus_seconds():
    assert parse_duration("5ms") == pytest.approx(0.005)
    assert parse_duration("5m") == pytest.approx(300.0)


@pytest.mark.parametrize("text", [
    "",
    "   ",
    "90",           # no unit
    "h",            # no number
    "5 m",          # space between number and unit
    "1w",           # unknown unit
    "1hr",          # unknown unit
    "30m1h",        # wrong order
    "1h1h",         # repeated unit
    "1h 2h",        # repeated with space
    "1s5m",         # wrong order
    "-5m",          # sign
    "+5m",          # sign
    ".5h",          # no digit before point
    "5.h",          # no digit after point
    "1e3s",         # exponent
    "1_000s",       # underscore
    "\u0665m",      # Arabic-Indic digit
    "1h,30m",       # comma separator
    "1h30",         # trailing number without unit
    "1h30mx",       # trailing junk
])
def test_invalid(text):
    with pytest.raises(ValueError):
        parse_duration(text)


@pytest.mark.parametrize("bad", [None, 90, 1.5, b"1h"])
def test_type_error(bad):
    with pytest.raises(TypeError):
        parse_duration(bad)
