import re

_UNITS = {"d": 86400.0, "h": 3600.0, "m": 60.0, "s": 1.0, "ms": 0.001}
_ORDER = ["d", "h", "m", "s", "ms"]
# "ms" must be tried before "m" and "s".
_COMPONENT = re.compile(r"([0-9]+(?:\.[0-9]+)?)(ms|d|h|m|s)(?![a-z])", re.IGNORECASE | re.ASCII)


def parse_duration(text):
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    s = text.strip()
    if not s:
        raise ValueError("empty duration")

    total = 0.0
    last_rank = -1
    pos = 0
    while pos < len(s):
        if pos > 0 and s[pos].isspace():
            while pos < len(s) and s[pos].isspace():
                pos += 1
        match = _COMPONENT.match(s, pos)
        if not match:
            raise ValueError(f"invalid duration: {text!r}")
        number, unit = match.group(1), match.group(2).lower()
        rank = _ORDER.index(unit)
        if rank <= last_rank:
            raise ValueError(f"unit {unit!r} repeated or out of order in {text!r}")
        last_rank = rank
        total += float(number) * _UNITS[unit]
        pos = match.end()
    return total
