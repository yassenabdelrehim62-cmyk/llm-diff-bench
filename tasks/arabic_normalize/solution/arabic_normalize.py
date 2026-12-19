import unicodedata


def _is_presentation_form(ch):
    cp = ord(ch)
    return 0xFB50 <= cp <= 0xFDFF or 0xFE70 <= cp <= 0xFEFC


def _is_diacritic(cp):
    return 0x064B <= cp <= 0x065F or cp == 0x0670 or 0x06D6 <= cp <= 0x06ED


_ALEFS = {"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627"}
_DIGITS = {**{chr(0x0660 + i): str(i) for i in range(10)},
           **{chr(0x06F0 + i): str(i) for i in range(10)}}


def normalize_arabic(text, *, ta_marbuta=False):
    if not isinstance(text, str):
        raise TypeError("text must be a str")

    # 1. presentation forms -> standard letters
    text = "".join(unicodedata.normalize("NFKC", ch) if _is_presentation_form(ch) else ch
                   for ch in text)
    out = []
    for ch in text:
        cp = ord(ch)
        if _is_diacritic(cp) or cp == 0x0640:          # 2, 3
            continue
        ch = _ALEFS.get(ch, ch)                         # 4
        if ch == "\u0649":                              # 5
            ch = "\u064A"
        if ta_marbuta and ch == "\u0629":               # 6
            ch = "\u0647"
        out.append(_DIGITS.get(ch, ch))                 # 7
    return " ".join("".join(out).split())               # 8
