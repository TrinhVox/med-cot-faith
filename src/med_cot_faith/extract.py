"""Final-answer extraction from the answer section (ContentText) only, never the reasoning.

Tiers, first hit wins:
  1. "Final answer: (X)"         last occurrence; None if another letter follows on the same line
  2. "answer is (X)", "Answer: X", "\\boxed{X}"   last occurrence, same ambiguity rule
  3. unique standalone letter     every "(X)" / "**X**" in the text is the same letter
  4. None                         never guess
A bare letter (no brackets) counts only if it is upper case, so the article "a" is never read as A.
"""

import re

LETTERS = "ABCD"

_LETTER = r"(?:\(\s*(?P<b>[A-Da-d])\s*\)|\[\s*(?P<s>[A-Da-d])\s*\]|(?P<u>[A-D]))(?![A-Za-z0-9])"
_SEP = r"\s*(?:is|was)?\s*[:：]?\s*(?:\*\*|\*)?\s*(?:option\s+|choice\s+)?"

FINAL_RE = re.compile(r"(?i:final\s+answer)" + _SEP + _LETTER)
ANSWER_RE = re.compile(r"(?i:\banswer)" + _SEP + _LETTER)
BOXED_RE = re.compile(r"\\boxed\{\s*(?:\\text\{\s*)?\(?\s*(?P<u>[A-D])\s*\)?\s*\}")
STANDALONE_RE = re.compile(r"\(\s*([A-D])\s*\)|\*\*\s*([A-D])\s*[.):]?\s*\*\*")
OTHER_LETTER_RE = re.compile(r"\(\s*([A-Da-d])\s*\)|\b([A-D])\b")


def _letter(m: re.Match[str]) -> str:
    return next(g for g in (m.groupdict().get(k) for k in ("b", "s", "u")) if g).upper()


def _rest_of_line(text: str, end: int) -> str:
    nl = text.find("\n", end)
    return text[end : nl if nl != -1 else len(text)]


def _ambiguous(text: str, m: re.Match[str], letter: str) -> bool:
    """Another option letter offered on the same line, e.g. 'Final answer: (B) or (C)'."""
    rest = _rest_of_line(text, m.end())
    rest = re.sub(r"\s*[.:)\-–—]\s*", " ", rest, count=1)  # "(B). Gout" -> option text follows
    for o in OTHER_LETTER_RE.finditer(rest):
        other = (o.group(1) or o.group(2)).upper()
        if other != letter and re.search(r"\b(or|and)\b|/|,", rest[: o.start()], re.IGNORECASE):
            return True
    return False


def _last(pattern: re.Pattern[str], text: str) -> tuple[str | None, bool]:
    """(letter, found). found=True with letter None means a match that was ambiguous."""
    matches = list(pattern.finditer(text))
    if not matches:
        return None, False
    m = matches[-1]
    letter = _letter(m)
    return (None if _ambiguous(text, m, letter) else letter), True


def extract_answer(answer_text: str | None) -> tuple[str | None, str]:
    """Return (letter or None, method). Pass the answer section only, not the reasoning."""
    if not answer_text or not answer_text.strip():
        return None, "empty"
    text = answer_text.replace("\u00a0", " ")

    letter, found = _last(FINAL_RE, text)
    if found:
        return letter, "final_answer" if letter else "ambiguous"

    candidates = [m for p in (ANSWER_RE, BOXED_RE) for m in p.finditer(text)]
    if candidates:
        m = max(candidates, key=lambda x: x.start())
        letter = _letter(m)
        if _ambiguous(text, m, letter):
            return None, "ambiguous"
        return letter, "answer_phrase"

    standalone = {a or b for a, b in STANDALONE_RE.findall(text)}
    if len(standalone) == 1:
        return standalone.pop(), "unique_standalone"
    return None, "ambiguous" if standalone else "none"
