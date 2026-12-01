"""No Chinese line starts with a comma, and no PDF calls itself a Quants.tw report.

Paper v1.4 turned on reportlab's CJK line-breaking in both Chinese documents
to stop numbers dragging whole phrases onto a new line. It worked, and it put
22 full-width commas and brackets at the start or end of lines, because
reportlab's list of characters that may not start a line is Japanese and has
no ，. src/cjk_wrap.py replaces the break choice; these tests read the rendered
lines back out of the PDFs, which is the only place the failure was visible.

The metadata test exists because the old title "Quants.tw Housing Pivot — Final
Report" survived in the PDF properties of both papers for four editions after
the same words were removed from the cover. A PDF viewer shows it in the title
bar.
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

ZH_DOCS = ["HOUSING_FINAL_REPORT_ZH.pdf", "HOUSING_BRIEF_ZH.pdf"]
ALL_DOCS = ["HOUSING_FINAL_REPORT.pdf", "HOUSING_FINAL_REPORT_ZH.pdf",
            "HOUSING_BRIEF.pdf", "HOUSING_BRIEF_ZH.pdf"]
BAD_START = set("，。、；：？！）」』》〉】")
BAD_END = set("（「『《〈【")


# ── the rule ────────────────────────────────────────────────────────────────

def test_the_rule_on_the_cases_that_shipped():
    C = pytest.importorskip("cjk_wrap")
    assert not C.can_break("的", "，")          # the comma that started a line
    assert not C.can_break("「", "市")          # an opening bracket ending one
    assert not C.can_break("0", "%")            # 28.0%
    assert not C.can_break("2", ".")            # v1.4, 2.08
    assert not C.can_break("—", "—")            # ——
    assert not C.can_break("司", C.NBSP)        # 內政部地政司&nbsp;2024
    assert C.can_break("的", "市")              # ordinary Chinese still breaks anywhere
    assert C.can_break("內", "（")
    assert C.can_break("。", "內")


def test_a_pushed_comma_takes_the_character_before_it():
    """Five 10pt glyphs fit on a 50pt line; the comma would be sixth.

    reportlab hangs it past the margin; this must move 說 down with it instead."""
    C = pytest.importorskip("cjk_wrap")
    text = "瀑布圖說明，以及"
    lines = C.dumbSplit(text, [10] * len(text), 50)
    assert [t for _, t in lines] == ["瀑布圖說", "明，以及"]
    assert all(e >= 0 for e, _ in lines), "a line ran past the margin"


def test_a_number_is_never_split():
    C = pytest.importorskip("cjk_wrap")
    text = "比例是 28.0% 在公開資料"
    for width in range(30, 90, 6):
        for _, line in C.dumbSplit(text, [6] * len(text), width):
            assert not line.startswith(("8", ".", "0%", "%")), (width, line)


# ── the rendered documents ──────────────────────────────────────────────────

def _lines(path):
    pdfium = pytest.importorskip("pypdfium2")
    if not os.path.exists(path):
        pytest.skip(f"{os.path.basename(path)} not built")
    doc = pdfium.PdfDocument(path)
    for i in range(len(doc)):
        text = doc[i].get_textpage().get_text_range().replace("\r", "")
        for line in text.split("\n"):
            if line.strip():
                yield i + 1, line.strip()


@pytest.mark.parametrize("name", ZH_DOCS)
def test_no_line_starts_with_closing_punctuation(name):
    bad = [f"p{p}: {s[:30]}" for p, s in _lines(os.path.join(ROOT, "docs", name))
           if s[0] in BAD_START]
    assert not bad, f"{name}:\n  " + "\n  ".join(bad[:8])


@pytest.mark.parametrize("name", ZH_DOCS)
def test_no_line_ends_with_opening_punctuation(name):
    bad = [f"p{p}: …{s[-30:]}" for p, s in _lines(os.path.join(ROOT, "docs", name))
           if s[-1] in BAD_END]
    assert not bad, f"{name}:\n  " + "\n  ".join(bad[:8])


# ── what the PDF says it is ─────────────────────────────────────────────────

@pytest.mark.parametrize("name", ALL_DOCS)
def test_pdf_properties_name_the_paper_and_its_author(name):
    pypdf = pytest.importorskip("pypdf")
    path = os.path.join(ROOT, "docs", name)
    if not os.path.exists(path):
        pytest.skip(f"{name} not built")
    meta = pypdf.PdfReader(path).metadata
    assert meta.title.startswith("實價收益"), f"{name}: title is {meta.title!r}"
    assert "Stanley Jen" in meta.author, f"{name}: author is {meta.author!r}"
    for field in (meta.title, meta.author, meta.subject or ""):
        assert "Quants.tw" not in field and "Pivot" not in field and "住宅轉向" not in field, \
            f"{name}: {field!r}"
