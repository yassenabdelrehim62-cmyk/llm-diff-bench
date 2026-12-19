Implement `parse_duration(text)` in `duration.py`. It turns a human-written duration into a
number of seconds, returned as a `float`.

A duration is one or more **components**. Each component is a number immediately followed by a
unit, with no space between them. Components may be written back to back (`1h30m`) or separated
by whitespace (`1h 30m`). Leading and trailing whitespace is ignored.

Units (case-insensitive):

| unit | seconds |
|------|---------|
| `d`  | 86400   |
| `h`  | 3600    |
| `m`  | 60      |
| `s`  | 1       |
| `ms` | 0.001   |

Numbers are non-negative and written as digits, optionally with a decimal part that has digits on
both sides of the point (`1.5` is fine, `.5` and `5.` are not). No signs, no exponents, no
underscores, no non-ASCII digits.

Rules:

* Each unit may appear **at most once**.
* Units must appear from largest to smallest (`d`, `h`, `m`, `s`, `ms`), so `30m1h` is invalid.
* Raise `ValueError` for anything that breaks these rules, including an empty or whitespace-only
  string, a number with no unit (`90`), an unknown unit, or a space between number and unit (`5 m`).
* Raise `TypeError` if `text` is not a `str`.

Examples: `parse_duration("1h30m") == 5400.0`, `parse_duration("2d 4h") == 187200.0`,
`parse_duration("250ms") == 0.25`, `parse_duration("1m30s") == 90.0`.
