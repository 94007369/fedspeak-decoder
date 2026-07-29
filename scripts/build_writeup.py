from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "public" / "data" / "analysis.json").read_text(encoding="utf-8"))
OUT_DOC = ROOT / "output" / "docs"
OUT_PDF = ROOT / "output" / "pdf"
ASSETS = ROOT / "tmp" / "writeup"
for p in (OUT_DOC, OUT_PDF, ASSETS):
    p.mkdir(parents=True, exist_ok=True)

NAVY = "173A30"
INK = "17221C"
BLUE = "2E74B5"
LIME = "D8FF3E"
PALE = "EAF0EC"
GRAY = "66726B"
LIGHT = "D8E0DB"
WHITE = "FFFFFF"


def font(size: int, bold: bool = False):
    path = Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf")
    return ImageFont.truetype(str(path), size)


def make_charts():
    rows = [
        x for x in DATA["statements"]
        if x["surprise"] is not None and x["dgs2_change_bp"] is not None
    ]
    xs = np.array([x["surprise"] for x in rows])
    ys = np.abs(np.array([x["dgs2_change_bp"] for x in rows]))
    meta = DATA["meta"]

    # Figure 1: scatter plot.
    w, h = 1500, 650
    im = Image.new("RGB", (w, h), "#F7F8F5")
    d = ImageDraw.Draw(im)
    L, R, T, B = 125, 1435, 55, 540
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=22, fill="#F7F8F5", outline="#D7DED9", width=2)
    for i in range(5):
        yy = T + (B - T) * i / 4
        d.line((L, yy, R, yy), fill="#DDE3DF", width=2)
    minx, maxx, maxy = xs.min(), xs.max(), ys.max() * 1.05
    px = lambda x: L + (x - minx) / (maxx - minx) * (R - L)
    py = lambda y: B - y / maxy * (B - T)
    d.line((px(meta["surprise_median"]), T, px(meta["surprise_median"]), B), fill="#8A9890", width=2)
    d.line((L, py(meta["large_move_threshold_bp"]), R, py(meta["large_move_threshold_bp"])), fill="#8A9890", width=2)
    for x, y in zip(xs, ys):
        cx, cy = px(x), py(y)
        d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill="#2E745C", outline="#173A30")
    d.line((L, B, R, B), fill="#17221C", width=3)
    d.line((L, T, L, B), fill="#17221C", width=3)
    for i in range(5):
        xv = minx + (maxx - minx) * i / 4
        yv = maxy * i / 4
        d.text((px(xv) - 25, B + 15), f"{xv:.1f}", font=font(22), fill="#59645E")
        d.text((L - 70, py(yv) - 13), f"{yv:.0f}", font=font(22), fill="#59645E")
    d.text((L, 13), "Each dot is one FOMC statement", font=font(22, True), fill="#173A30")
    d.text((L, 594), "AVERAGE WORD SURPRISAL (BITS)", font=font(21, True), fill="#59645E")
    d.text((1040, 594), "Dashed: median / 75th percentile", font=font(19), fill="#7A857F")
    # Rotated y label.
    ylab = Image.new("RGBA", (400, 40), (0, 0, 0, 0))
    yd = ImageDraw.Draw(ylab)
    yd.text((0, 5), "|2-YEAR YIELD CHANGE| (BP)", font=font(19, True), fill="#59645E")
    ylab = ylab.rotate(90, expand=True)
    im.paste(ylab, (25, 160), ylab)
    scatter = ASSETS / "figure1_scatter.png"
    im.save(scatter, quality=95)

    # Figure 2: conditional probabilities + permutation distribution.
    w, h = 1500, 620
    im = Image.new("RGB", (w, h), "#F7F8F5")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=22, fill="#F7F8F5", outline="#D7DED9", width=2)
    d.text((55, 30), "A. Probability of a large move", font=font(25, True), fill="#173A30")
    probs = [meta["p_large_low_surprise"], meta["p_large_high_surprise"]]
    labels = ["LOW SURPRISE", "HIGH SURPRISE"]
    bar_x = [170, 420]
    base, scale = 500, 980
    for x, p, label in zip(bar_x, probs, labels):
        top = base - p * scale
        d.rounded_rectangle((x, top, x + 150, base), radius=10, fill="#2E745C")
        d.text((x + 25, top - 45), f"{p*100:.1f}%", font=font(30, True), fill="#173A30")
        d.text((x - 5, base + 18), label, font=font(18, True), fill="#59645E")
    for q in range(0, 41, 10):
        yy = base - (q / 100) * scale
        d.line((100, yy, 650, yy), fill="#DDE3DF", width=2)
        d.text((45, yy - 12), f"{q}%", font=font(18), fill="#6D7771")

    # Re-create the permutation distribution used by the analysis.
    s_cut = meta["surprise_median"]
    m_cut = meta["large_move_threshold_bp"]
    x = (xs >= s_cut).astype(int)
    y = (ys >= m_cut).astype(int)

    def mi(a, b):
        out = 0.0
        for av in (0, 1):
            for bv in (0, 1):
                joint = np.mean((a == av) & (b == bv))
                if joint:
                    out += joint * math.log2(joint / (np.mean(a == av) * np.mean(b == bv)))
        return out

    rng = np.random.default_rng(109)
    perms = np.array([mi(x, rng.permutation(y)) for _ in range(5000)])
    observed = mi(x, y)
    d.text((780, 30), "B. Mutual information under random shuffling", font=font(25, True), fill="#173A30")
    hist, edges = np.histogram(perms, bins=26)
    HL, HR, HT, HB = 800, 1430, 110, 500
    hist_max = max(hist)
    xmax = max(edges[-1], observed) * 1.08
    hx = lambda v: HL + v / xmax * (HR - HL)
    for count, lo, hi in zip(hist, edges[:-1], edges[1:]):
        top = HB - count / hist_max * (HB - HT)
        d.rectangle((hx(lo), top, hx(hi) - 2, HB), fill="#A9B9B0")
    ox = hx(observed)
    d.line((ox, HT - 10, ox, HB), fill="#D86E42", width=6)
    d.text((min(ox + 12, HR - 185), HT - 8), f"observed = {observed:.4f}", font=font(19, True), fill="#C05B34")
    d.line((HL, HB, HR, HB), fill="#17221C", width=3)
    d.text((950, 535), "MUTUAL INFORMATION (BITS)", font=font(18, True), fill="#59645E")
    d.text((800, 565), f"5,000 permutations   |   p = {meta['permutation_p_value']:.3f}", font=font(19), fill="#59645E")
    results = ASSETS / "figure2_results.png"
    im.save(results, quality=95)
    return scatter, results


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_run(run, name="Calibri", size=10.2, color=INK, bold=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_text(doc, text, *, bold_lead=None, after=4, before=0, size=10.2, color=INK, align=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = 1.12
    if align is not None:
        p.alignment = align
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        set_run(r, size=size, color=color, bold=True)
        r = p.add_run(text[len(bold_lead):])
        set_run(r, size=size, color=color)
    else:
        r = p.add_run(text)
        set_run(r, size=size, color=color)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.add_run(text)
    return p


def add_equation(doc, equation, note=None):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Inches(6.45)
    cell = table.cell(0, 0)
    cell.width = Inches(6.45)
    set_cell_shading(cell, "F2F5F3")
    set_cell_margins(cell, top=110, bottom=110, start=140, end=140)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(equation)
    set_run(r, name="Cambria Math", size=12.4, color=NAVY)
    if note:
        r = p.add_run(f"    {note}")
        set_run(r, size=8.5, color=GRAY, italic=True)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(1)
    spacer.paragraph_format.space_before = Pt(0)


def add_callout(doc, label, text):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    t.columns[0].width = Inches(6.45)
    c = t.cell(0, 0)
    set_cell_shading(c, LIME)
    set_cell_margins(c, top=100, bottom=100, start=150, end=150)
    p = c.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(label.upper() + "  ")
    set_run(r, size=8.5, bold=True, color=NAVY)
    r = p.add_run(text)
    set_run(r, size=9.4, color=INK)


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.08
    r = p.add_run(text)
    set_run(r, size=9.6)
    return p


def add_caption(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    set_run(r, size=8.3, color=GRAY, italic=True)


def add_page_break(doc):
    doc.add_page_break()


def add_footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    table = footer.add_table(rows=1, cols=2, width=Inches(6.5))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    table.columns[0].width = Inches(5.6)
    table.columns[1].width = Inches(0.9)
    left, right = table.rows[0].cells
    left.width, right.width = Inches(5.6), Inches(0.9)
    p = left.paragraphs[0]
    r = p.add_run("FEDSpeak Decoder  |  CS109 Probability Challenge")
    set_run(r, size=8, color=GRAY)
    p = right.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("Page ")
    set_run(r, size=8, color=GRAY)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)
    for c in (left, right):
        set_cell_margins(c, top=0, bottom=0, start=0, end=0)


def configure_styles(doc):
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(10.2)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.12
    for level, size, before, after in ((1, 15.5, 10, 5), (2, 12.2, 7, 3), (3, 10.8, 5, 2)):
        s = styles[f"Heading {level}"]
        s.font.name = "Calibri"
        s._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        s._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        s.font.size = Pt(size)
        s.font.bold = True
        s.font.color.rgb = RGBColor.from_string(NAVY if level == 1 else BLUE)
        s.paragraph_format.space_before = Pt(before)
        s.paragraph_format.space_after = Pt(after)
        s.paragraph_format.keep_with_next = True
    bullet = styles["List Bullet"]
    bullet.font.name = "Calibri"
    bullet.font.size = Pt(9.6)
    bullet.paragraph_format.left_indent = Inches(.36)
    bullet.paragraph_format.first_line_indent = Inches(-.17)


def build_document(scatter, results):
    doc = Document()
    configure_styles(doc)
    sec = doc.sections[0]
    sec.page_width = Inches(8.5)
    sec.page_height = Inches(11)
    sec.top_margin = Inches(.62)
    sec.bottom_margin = Inches(.62)
    sec.left_margin = Inches(1)
    sec.right_margin = Inches(1)
    sec.header_distance = Inches(.3)
    sec.footer_distance = Inches(.3)
    add_footer(sec)

    # PAGE 1
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run("INFORMATION THEORY × MONETARY POLICY")
    set_run(r, size=8.5, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("FedSpeak Decoder")
    set_run(r, name="Calibri", size=27, bold=True, color=NAVY)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(7)
    r = p.add_run("Does linguistic surprise in Federal Reserve statements predict market surprise?")
    set_run(r, size=12.5, italic=True, color=GRAY)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    r = p.add_run("CS109 Probability Challenge  ·  Summer 2026  ·  Interactive demo: fedspeak-decoder-cs109.lucia94007369.chatgpt.site")
    set_run(r, size=8.4, color=GRAY)
    add_callout(
        doc,
        "Research question",
        "When the Fed changes its language, does the information content of that change help us anticipate an unusually large move in short-term interest rates?",
    )
    add_heading(doc, "1. Motivation and design", 1)
    add_text(
        doc,
        "A Federal Open Market Committee (FOMC) statement is short, repetitive, and closely compared with the previous release. A phrase such as “inflation has eased” may matter precisely because it is unusual in the Fed’s historical vocabulary. FedSpeak Decoder turns this intuition into an interactive probability experiment: a user pastes or edits a statement; the tool scores every word’s information content, retrieves linguistically similar meetings, and displays the historical distribution of 2-year Treasury yield reactions.",
    )
    add_text(
        doc,
        "The key distinction is important: lexical entropy is not the same as policy ambiguity. A text with varied vocabulary can have high entropy without being vague. My primary measure is therefore historical surprisal - how improbable the words are under a model learned from earlier FOMC language.",
    )
    add_heading(doc, "2. Data and random variables", 1)
    add_text(
        doc,
        "The dataset contains 221 official FOMC statements from 2000-2025 and the daily 2-year constant-maturity Treasury yield (FRED series DGS2). After excluding the first statement, 220 meetings have both a chronological language score and a market observation. For meeting t:",
    )
    add_equation(doc, "Sₜ = average linguistic surprisal of statement t;     Mₜ = 100 |yₜ − yₜ⁻| basis points")
    add_text(
        doc,
        "Here yₜ is the first available event-date yield and yₜ⁻ is the previous trading-day yield. I label a statement HighSurprise when Sₜ is at or above the sample median (8.722 bits), and LargeMove when Mₜ is at or above its 75th percentile (8 basis points). These thresholds create two Bernoulli random variables, X and Y, for the mutual-information experiment.",
    )
    add_heading(doc, "3. Entropy is the starting point", 1)
    add_text(
        doc,
        "For a statement with empirical word probabilities p(w), normalized lexical entropy is:",
    )
    add_equation(doc, "Hₙₒᵣₘ(W) = − Σᵥ p(w) log₂ p(w)  /  log₂ |V|", "0 ≤ Hₙₒᵣₘ ≤ 1")
    add_text(
        doc,
        "This describes vocabulary dispersion inside a statement. It is displayed in the interface as a descriptive statistic, not interpreted as ambiguity or a market forecast.",
        after=0,
    )

    # PAGE 2
    add_page_break(doc)
    add_heading(doc, "4. Historical surprisal: measuring new information", 1)
    add_text(
        doc,
        "Let Cₜ₋₁(w) be the number of times word w appeared before meeting t, Nₜ₋₁ the total number of historical tokens, and |V| the vocabulary size. To prevent an unseen word from receiving probability zero, I use additive smoothing with α = 0.5:",
    )
    add_equation(doc, "P̂ₜ(w) = [Cₜ₋₁(w) + α] / [Nₜ₋₁ + α|V|]")
    add_text(
        doc,
        "The self-information of a word and the average surprisal of a statement are then:",
    )
    add_equation(doc, "Iₜ(w) = −log₂ P̂ₜ(w),          Sₜ = (1/nₜ) Σᵢ₌₁ⁿᵗ Iₜ(wᵢ)")
    add_text(
        doc,
        "Common boilerplate receives little weight; historically rare words receive more. Because each statement is scored only against prior language, the procedure avoids using future word frequencies to evaluate the past. In the website, the percentile of Sₜ becomes a 0-100 “linguistic surprise” score and high-surprisal words are highlighted.",
    )
    doc.add_picture(str(scatter), width=Inches(5.98))
    add_caption(
        doc,
        "Figure 1. Linguistic surprisal and absolute event-day changes in the 2-year Treasury yield (n = 220). The visible upward tendency is weak and noisy.",
    )
    add_heading(doc, "5. Interactive conditional probability", 1)
    add_text(
        doc,
        "For a user-entered statement, the decoder finds k = 8 historical neighbors using cosine similarity over informative vocabulary. Let L be the number followed by a LargeMove. Instead of reporting the unstable raw ratio L/k, the tool starts with a uniform prior and updates a Bernoulli probability:",
    )
    add_equation(doc, "p ∼ Beta(1,1),     p | data ∼ Beta(L+1, k−L+1)")
    add_equation(doc, "E[p | data] = (L+1)/(k+2)")
    add_text(
        doc,
        "This posterior mean is the displayed “large-move probability.” It shrinks small samples toward 1/2 and makes the uncertainty explicit. It is a historical conditional frequency, not a real-time trading signal.",
    )
    add_page_break(doc)
    add_heading(doc, "6. Mutual information and the null model", 1)
    add_text(
        doc,
        "If X denotes HighSurprise and Y denotes LargeMove, mutual information measures how much knowing X reduces uncertainty about Y:",
    )
    add_equation(doc, "I(X;Y) = Σₓ∈{0,1} Σᵧ∈{0,1} p(x,y) log₂ [p(x,y)/(p(x)p(y))]")
    add_text(
        doc,
        "Under independence, I(X;Y) = 0. Finite samples generally produce a positive estimate even when variables are unrelated, so I compare the observed value with 5,000 random permutations of Y.",
        after=0,
    )

    # PAGE 3 (continues naturally after the mutual-information definition)
    add_heading(doc, "7. Results", 1)
    doc.add_picture(str(results), width=Inches(5.72))
    add_caption(
        doc,
        "Figure 2. The high-surprise group has a higher observed large-move rate, but the mutual-information statistic does not meet the conventional 5% threshold.",
    )
    meta = DATA["meta"]
    add_callout(
        doc,
        "Key results",
        f"P(LargeMove | low) = {meta['p_large_low_surprise']*100:.1f}%   ·   "
        f"P(LargeMove | high) = {meta['p_large_high_surprise']*100:.1f}%   ·   "
        f"I(X;Y) = {meta['mutual_information_bits']:.4f} bits   ·   "
        f"permutation p = {meta['permutation_p_value']:.3f}",
    )
    add_text(
        doc,
        "Interpretation. Large moves occurred after 31.8% of high-surprise statements versus 21.8% of low-surprise statements. However, the observed mutual information is only 0.0092 bits, and 13.0% of shuffled datasets produced at least as much information. Thus the sample suggests a direction, but does not provide strong evidence against independence.",
        bold_lead="Interpretation.",
        before=5,
        after=3,
        size=9.6,
    )
    add_heading(doc, "8. Limitations and next steps", 1)
    add_bullet(doc, "Markets react to surprises relative to investor expectations, which are not directly observed in the text.")
    add_bullet(doc, "Daily yields also reflect the rate decision, press conference, and concurrent news; intraday data would isolate the statement window more cleanly.")
    add_bullet(doc, "The unigram model ignores negation and word order, while thresholding discards magnitude. Changed-sentence scores and a preregistered out-of-sample test would be stronger.")
    add_heading(doc, "9. Conclusion", 1)
    add_text(
        doc,
        "FedSpeak Decoder makes subtle policy language measurable and interactive. Historical surprisal is more defensible than calling raw entropy “ambiguity,” and the Beta-Binomial neighbor model turns similar past statements into an honest probability distribution. The result is deliberately modest: unusual language may accompany larger rate moves, but this dataset does not establish a reliable predictive relationship.",
        after=4,
        size=9.6,
    )
    add_heading(doc, "Sources and AI-use disclosure", 2)
    add_text(
        doc,
        "Sources: Federal Reserve Board, FOMC Historical Materials (federalreserve.gov); FRED DGS2 (fred.stlouisfed.org); Shannon, C. E. (1948), “A Mathematical Theory of Communication.” AI use: I used Codex for code scaffolding, data cleaning, interface styling, and draft editing; I reviewed the definitions, calculations, interpretation, and final presentation.",
        after=0,
        size=8.1,
        color=GRAY,
    )

    path = OUT_DOC / "FedSpeak_Decoder_CS109_Writeup.docx"
    doc.save(path)
    return path


def main():
    scatter, results = make_charts()
    path = build_document(scatter, results)
    print(path)


if __name__ == "__main__":
    main()
