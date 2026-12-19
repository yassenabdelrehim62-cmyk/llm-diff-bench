"""Pull the code out of a model's reply."""

from __future__ import annotations

import re

_FENCE = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[^\n]*\n(.*?)```", re.DOTALL)
_UNCLOSED = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[^\n]*\n(.*)\Z", re.DOTALL)


def extract_code(reply: str, language: str = "python") -> str | None:
    """Return the most likely code answer in ``reply``.

    Preference order: the longest fenced block tagged with ``language``,
    then the longest fenced block of any kind. Models often add a short
    usage example after the real answer, so "longest" beats "last".
    If the only block was never closed (the model forgot the closing fence),
    everything after the opening fence is used.
    Returns ``None`` when the reply has no fenced code at all.
    """
    blocks = [(lang.lower(), body) for lang, body in _FENCE.findall(reply)]
    if not blocks:
        tail = _UNCLOSED.search(reply)
        if not tail or not tail.group(2).strip():
            return None
        blocks = [(tail.group(1).lower(), tail.group(2))]
    tagged = [body for lang, body in blocks if lang in (language, "py")]
    pool = tagged or [body for _, body in blocks]
    code = max(pool, key=len)
    return code if code.endswith("\n") else code + "\n"
