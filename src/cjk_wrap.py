"""Chinese line-breaking for the two Chinese generators (report and brief).

reportlab's `wordWrap="CJK"` breaks between any two CJK characters, which is
right, but its list of characters that may not start a line is Japanese: it has
、 and 。 and lacks the full-width ，；：？！ and 》 that Taiwanese text is made of.
And when the overflowing character IS on its list, its only remedy is to hang
it past the right margin -- which is what tests/test_layout.py exists to forbid.

Turning CJK wrapping on (paper v1.4) fixed ragged lines and put commas at the
start of lines in both Chinese documents. This replaces the splitter with one
that picks the break point by rule instead:

  - the next line may not start with closing punctuation  (，。、」）…)
  - a line may not end with opening punctuation            (「（《…)
  - a run of Latin letters, digits and symbols stays whole (2.08%, v1.4, ——)
  - a no-break space binds what is on either side of it    (cite labels)

It walks back from the overflow to the nearest point where all four hold, so a
pushed-down comma takes the character before it along. Nothing hangs.

The body text is left-aligned (ragged right), so moving a character or two to
the next line costs nothing visible.

reportlab has two CJK splitters and both are replaced: `cjkFragSplit` for a
paragraph with markup in it, and `dumbSplit` (reached through `wordSplit`) for
one without -- which is most table cells. Only the break choice differs; the
glyph and line objects are reportlab's own, so rendering is unchanged.
"""
from unicodedata import category

from reportlab.lib.textsplit import ALL_CANNOT_END, ALL_CANNOT_START
from reportlab.lib import textsplit as _ts
from reportlab.platypus import paragraph as _rl

NBSP = "\u00a0"

# reportlab's lists plus the full-width punctuation they lack.
CANNOT_START = set(ALL_CANNOT_START) | set("，；：？！）》〉」』】〕｝…%％")
CANNOT_END = set(ALL_CANNOT_END) | set("（《〈「『【〔｛")


def _latin(ch):
    """Part of a run that must not be split: letters, digits, %, ., —, ….

    Everything below U+3000 that is not a space. Crude, and the same test
    reportlab uses for "inside a non-Asian script section"."""
    return ord(ch) < 0x3000 and category(ch) != "Zs"


def can_break(a, b):
    """May a line end with `a` and the next begin with `b`?"""
    if b in CANNOT_START or a in CANNOT_END:
        return False
    if a == NBSP or b == NBSP:
        return False
    if category(b) == "Zs":            # never start a line with a space
        return False
    if _latin(a) and _latin(b):        # inside 2.08%, v1.4, a URL, ——
        return False
    return True


def _break_at(U, start, overflow):
    """Index the next line starts at, given that U[overflow] did not fit.

    Searches back at most half the line; a run longer than that (a URL) is cut
    where it overflows, as reportlab would."""
    u = U[overflow]
    if category(u) == "Zs" and u != NBSP:
        return overflow + 1             # an overflowing space ends the line
    floor = max(start + 1, (start + overflow) // 2)
    for b in range(overflow, floor - 1, -1):
        if can_break(U[b - 1], U[b]):
            return b
    return max(overflow, start + 1)


def lines(U, widths, max_widths, hard=lambda k: False):
    """(start, end, max_width, hard_break) for each line of U.

    U is anything indexable by character -- a str, or reportlab's list of
    per-glyph cjkU objects -- and widths[k] is the width of U[k]."""
    out = []
    i = start = 0
    used = 0.0
    width = max_widths[0]
    while i < len(U):
        used += widths[i]
        i += 1
        h = hard(i - 1)
        if h or (used > width + _rl._FUZZ and used > 0):
            if not h and i - 1 > start:
                i = _break_at(U, start, i - 1)
            out.append((start, i, width, h))
            width = max_widths[min(len(out), len(max_widths) - 1)]
            start = i
            used = 0.0
    if used > 0:
        out.append((start, len(U), width, False))
    return out


def _glyph_width(u, max_width):
    w = u.width
    if hasattr(w, "normalizedValue"):
        w._normalizer = max_width
        w = w.normalizedValue(max_width)
    return w


def cjkFragSplit(frags, maxWidths, calcBounds, encoding="utf8"):
    """Drop-in for reportlab.platypus.paragraph.cjkFragSplit."""
    U = []
    for f in frags:
        text = f.text
        if isinstance(text, bytes):
            text = text.decode(encoding)
        if text:
            U.extend(_rl.cjkU(t, f, encoding) for t in text)
        else:
            U.append(_rl.cjkU(text, f, encoding))
    widths = [_glyph_width(u, maxWidths[0]) for u in U]
    out = []
    for s, e, width, hard in lines(U, widths, maxWidths,
                                   hard=lambda k: hasattr(U[k].frag, "lineBreak")):
        w = sum(widths[s:e])
        out.append(_rl.makeCJKParaLine(U[s:e], width, w, width - w, hard, calcBounds))
    return _rl.ParaLines(kind=1, lines=out)


def dumbSplit(word, widths, maxWidths):
    """Drop-in for reportlab.lib.textsplit.dumbSplit: [[extra_space, text], ...]."""
    if not isinstance(maxWidths, (list, tuple)):
        maxWidths = [maxWidths]
    return [[width - sum(widths[s:e]), word[s:e].strip()]
            for s, e, width, _ in lines(word, widths, maxWidths)]


def install():
    """Both splitters are looked up by module global at call time."""
    _rl.cjkFragSplit = cjkFragSplit
    _ts.dumbSplit = dumbSplit
