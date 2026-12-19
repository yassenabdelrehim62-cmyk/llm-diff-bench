Implement `normalize_arabic(text, *, ta_marbuta=False)` in `arabic_normalize.py`.
It prepares Arabic text for search, so that differently written forms of the same word match.

Apply these steps **in this order**:

1. **Presentation forms.** Replace every character in the Arabic Presentation Forms blocks
   (U+FB50–U+FDFF and U+FE70–U+FEFC) with its Unicode NFKC compatibility form.
   For example the ligature `ﻷ` (U+FEF7) becomes `لأ`. Do not apply NFKC to any other character.
2. **Diacritics.** Remove U+064B–U+065F, U+0670 (superscript alef) and U+06D6–U+06ED.
3. **Tatweel.** Remove U+0640 (`ـ`).
4. **Alef forms.** Replace `أ` (U+0623), `إ` (U+0625), `آ` (U+0622) and `ٱ` (U+0671) with `ا` (U+0627).
5. **Alef maqsura.** Replace `ى` (U+0649) with `ي` (U+064A).
6. **Ta marbuta.** Only when `ta_marbuta=True`, replace `ة` (U+0629) with `ه` (U+0647).
7. **Digits.** Replace Arabic-Indic digits U+0660–U+0669 and Extended Arabic-Indic digits
   U+06F0–U+06F9 with ASCII `0`–`9`.
8. **Whitespace.** Collapse every run of whitespace (any Unicode whitespace) into a single
   ASCII space and strip it from both ends.

Everything else (Latin text, punctuation, emoji, `ؤ`, `ئ`, `ء`) is left unchanged.
Raise `TypeError` if `text` is not a `str`.
