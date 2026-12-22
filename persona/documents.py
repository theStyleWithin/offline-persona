"""Find a birthdate in a document's contents and decide if the holder is an adult.

Nothing here checks that a document is genuine. Check digits catch misreads,
not forgeries.
"""
import re
from datetime import date

ADULT_AGE = 18


class DocumentError(ValueError):
    pass


def is_adult(born: date, today: date) -> bool:
    try:
        birthday = born.replace(year=born.year + ADULT_AGE)
    except ValueError:  # born 29 February: count from 1 March
        birthday = date(born.year + ADULT_AGE, 3, 1)
    return today >= birthday


def _make_date(year: int, month: int, day: int) -> date:
    try:
        return date(year, month, day)
    except ValueError:
        raise DocumentError("the birthdate on the document is not a real date") from None


def _check_digit(field: str) -> str:
    return str(sum(int(c) * (7, 3, 1)[i % 3] for i, c in enumerate(field)) % 10)


def birthdate_from_mrz(text: str, today: date) -> date:
    """Passports and ID cards: the machine readable zone (ICAO 9303)."""
    lines = [re.sub(r"\s", "", line).upper() for line in text.splitlines()]
    if any(line.startswith("V<") for line in lines):
        raise DocumentError("visas are not accepted")
    for line in lines:
        # Second line of passports (and two-line ID cards), then of ID cards.
        match = (re.match(r"[A-Z0-9<]{9}\d[A-Z<]{3}(\d{6})(\d)[MFX<]", line)
                 or re.match(r"(\d{6})(\d)[MFX<]\d{6}", line))
        if not match:
            continue
        digits, check = match.groups()
        if _check_digit(digits) != check:
            raise DocumentError("birthdate check digit does not match; scan again")
        yy, month, day = int(digits[:2]), int(digits[2:4]), int(digits[4:])
        # The zone only holds two year digits. A date in the future means 1900s,
        # so someone over 100 reads as a child rather than the other way round.
        born = _make_date(2000 + yy, month, day)
        return born if born <= today else _make_date(1900 + yy, month, day)
    raise DocumentError("no machine readable zone found")


def birthdate_from_aamva(text: str) -> date:
    """US and Canadian driving licences: the PDF417 barcode on the back."""
    if "ANSI " not in text:
        raise DocumentError("this is not a driving licence barcode")
    match = re.search(r"DBB(\d{8})", text)
    if not match:
        raise DocumentError("the barcode has no birthdate")
    d = match.group(1)
    if re.search(r"DCGCAN", text):  # Canada writes year first, the US month first
        return _make_date(int(d[:4]), int(d[4:6]), int(d[6:]))
    return _make_date(int(d[4:]), int(d[:2]), int(d[2:4]))


_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def date_appears_in(born: date, text: str) -> bool:
    """Other documents: is the date the user typed printed on the scan?"""
    y, m, d = born.year, born.month, born.day
    sep = r"\s*[./\- ]\s*"
    patterns = [
        rf"0?{d}{sep}0?{m}{sep}{y}",
        rf"0?{m}{sep}0?{d}{sep}{y}",
        rf"{y}{sep}0?{m}{sep}0?{d}",
        rf"0?{d}(?:st|nd|rd|th)?\s+{_MONTHS[m - 1]}[a-z]*,?\s+{y}",
        rf"{_MONTHS[m - 1]}[a-z]*\s+0?{d}(?:st|nd|rd|th)?,?\s+{y}",
    ]
    return any(re.search(rf"(?<!\d){p}(?!\d)", text, re.IGNORECASE) for p in patterns)
