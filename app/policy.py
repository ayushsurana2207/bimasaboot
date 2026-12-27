"""Turn a policy PDF into cataract cover facts, each with a crop of the page that proves it."""
import base64
import re

import pymupdf

from . import sarvam

MAX_PAGES = 120
MAX_SENT = 7
MIN_CONFIDENCE = 0.8
SCHEMA = {"type": "object", "properties": {
    "cataract_limits": {"type": "array", "description": "Every limit on cataract treatment. One row per sum insured band, or a single row if one rule covers all.", "items": {"type": "object", "properties": {
        "sum_insured": {"type": "string", "description": "Sum insured band this row applies to, if any"},
        "limit_per_eye": {"type": "string", "description": "Maximum payable per eye, verbatim"},
        "limit_per_policy_period": {"type": "string", "description": "Maximum payable per policy period, verbatim"}}}},
    "copay_percent": {"type": "string", "description": "Co-payment percentage charged on claims"},
    "copay_applies_to": {"type": "string", "description": "Who or what the co-payment applies to, verbatim"},
    "cataract_waiting_period_months": {"type": "string", "description": "Months of continuous cover needed before cataract is covered. Often a list titled '24 Months waiting period' that includes cataract, and the list may continue on the next page. Null if not stated."}}}


class PolicyError(Exception):
    """A problem the user can fix; the message is shown to them."""


def percent(text):
    found = re.findall(r"(\d+(?:\.\d+)?)\s*%", text or "")
    return float(found[0]) if len(set(found)) == 1 else None


def rupees(text):
    """The single rupee amount in text, or None when there is none or more than one."""
    found = set()
    for num, unit in re.findall(r"(\d[\d,]*(?:\.\d+)?)(?!\d*\s*%)\s*(lakhs?|lacs?)?", text or "", re.I):
        value = float(num.replace(",", "")) * (100000 if unit else 1)
        if value >= 1000:
            found.add(int(value))
    return found.pop() if len(found) == 1 else None


def limit_rule(text):
    """'25% of Sum Insured or Rs.40,000/-, whichever is lower' -> {'pct': 25.0, 'amount': 40000}"""
    rule = {"pct": percent(text), "amount": rupees(text)}
    if not any(rule.values()) or re.search(r"higher|greater", text, re.I):
        return None
    return rule


def pick_pages(texts):
    """0-based pages worth sending to Document AI: waiting lists, cataract limits, then co-pay clauses."""
    waits, flats = set(), [" ".join(t.split()) for t in texts]
    for i, flat in enumerate(flats):
        before = flats[i - 1][-2500:] if i else ""
        for m in re.finditer("cataract", flat, re.I):
            # The list's heading can be on the previous page, so look back across the page break.
            text, at = before + flat, len(before) + m.start()
            start = max(0, at - 2500)
            heads = list(re.finditer(r"\d+\s*months\s*waiting\s+period|excluded\s+until\s+the\s+expiry\s+of\s+[\d/]+\s*months", text[start:at], re.I))
            if heads and len(waits) < 3:
                waits |= {i} | ({i - 1} if start + heads[-1].start() < len(before) else set())
    waits = sorted(waits)
    scored = []
    for i, text in enumerate(texts):
        flat, score = " ".join(text.split()), 0
        for m in re.finditer("cataract", flat, re.I):
            near = flat[max(0, m.start() - 250):m.end() + 400]
            score += len(re.findall(r"per eye|each eye|limit|months|\d,\d{3}", near, re.I))
        if score:
            scored.append((score, i))
    pages = waits + [i for _, i in sorted(scored, reverse=True) if i not in waits][:max(2, 4 - len(waits))]
    copay = [i for i, t in enumerate(texts) if re.search(r"co-?\s?pay(ment)?.{0,300}?\d+\s*%", t, re.I | re.S) and i not in pages]
    return sorted(pages + copay[:MAX_SENT - len(pages)])


def copay_context(texts):
    """Whole sentences around every co-pay mention. A clipped clause made Prism confidently wrong."""
    flat, out, end = " ".join(" ".join(texts).split()), [], 0
    for m in re.finditer(r"co-?\s?pay", flat, re.I):
        start = max(end, m.start() - 300)
        if m.end() + 600 > end:
            out.append(flat[start:m.end() + 600])
            end = m.end() + 600
    return "\n".join(out)[:12000]


def crop(page, rects):
    """A phone-width picture of the clause, with highlight boxes as percentages."""
    box = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        box |= r
    width = max(250, box.width + 24)
    x0 = max(page.rect.x0, min((box.x0 + box.x1 - width) / 2, page.rect.x1 - width))
    clip = pymupdf.Rect(x0, box.y0 - 16, x0 + width, box.y1 + 16) & page.rect
    pix = page.get_pixmap(clip=clip, dpi=220)
    pct = lambda r: [round(100 * v, 1) for v in ((r.x0 - clip.x0) / clip.width - .008, (r.y0 - clip.y0) / clip.height - .02,
                                                 r.width / clip.width + .016, r.height / clip.height + .04)]
    return {"page": page.number + 1, "img": data_url(pix), "ratio": f"{pix.width} / {pix.height}", "marks": [pct(r) for r in rects]}


def data_url(pix):
    return "data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg", jpg_quality=82)).decode()


def locate(doc, sent, note, value):
    """(page, rects) for an extracted value, tightened to its numbers when the source box is a paragraph."""
    for src in (note or {}).get("sources", []):
        norm = src.get("bbox_norm") or src.get("region_norm")
        if not norm:
            continue
        page = doc[sent[src["page_num"] - 1]]
        w, h = page.rect.width, page.rect.height
        area = pymupdf.Rect(norm[0] * w, norm[1] * h, norm[2] * w, norm[3] * h)
        tight = [r for tok in re.findall(r"\d[\d,]*%?", value or "") for r in page.search_for(tok, clip=area + (-3, -3, 3, 3))]
        return page, (tight if tight and area.width > 200 else [area])
    return None, []


def prove(doc, sent, note, value):
    """A crop for one extracted value, or None. Without proof on the page, a value is not used."""
    page, rects = locate(doc, sent, note, value) if sure(note) else (None, [])
    return crop(page, rects) if rects else None


def sure(note):
    return (note or {}).get("confidence", 0) >= MIN_CONFIDENCE and bool((note or {}).get("sources"))


def split_wait(doc, texts, sent):
    """Waiting period when its list runs over a page break, which Document AI doesn't join up."""
    for i in sent:
        joined = " ".join((texts[i] + " " + (texts[i + 1] if i + 1 < len(texts) else "")).split())
        if not re.search("cataract", joined, re.I) or not re.search(r"months\s+waiting\s+period", texts[i], re.I):
            continue
        months = sorted(set(re.findall(r"(\d+)\s*months\s+waiting\s+period", joined, re.I)), key=int)
        options = {m: f"Cataract is listed under the {m} months waiting period" for m in months}
        pick, odds = sarvam.choose(joined, "Which waiting period list includes cataract?", {**options, "none": "The text does not say"})
        hits = doc[i].search_for(f"{pick} months waiting period")
        if pick != "none" and odds >= MIN_CONFIDENCE and hits:
            return {"months": int(pick), "proof": crop(doc[i], hits[:1])}
    return None


def analyse(data, name):
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        texts = [p.get_text() for p in doc] if not doc.needs_pass else None
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError):
        raise PolicyError("This file couldn’t be opened as a PDF. Download it again and retry.")
    if texts is None:
        raise PolicyError("This PDF is locked with a password. Upload an unlocked copy.")
    if len(doc) > MAX_PAGES:
        raise PolicyError(f"This PDF has {len(doc)} pages. The limit is {MAX_PAGES}.")
    if sum(map(len, texts)) < 100 * len(doc):
        if len(doc) > MAX_SENT:
            raise PolicyError("This looks like a scan. Scans can have up to 7 pages for now.")
        sent = list(range(len(doc)))
    else:
        sent = pick_pages(texts)
    if not sent:
        raise PolicyError("This document doesn’t mention cataract. Check that it’s the full policy wording.")

    subset = pymupdf.open()
    for i in sent:
        subset.insert_pdf(doc, from_page=i, to_page=i)
    out = sarvam.extract(subset.tobytes(), SCHEMA)
    result, notes = out.get("result") or {}, out.get("annotations") or {}

    bands, rules = [], []
    for row, note in zip(result.get("cataract_limits") or [], notes.get("cataract_limits") or []):
        for key in ("limit_per_eye", "limit_per_policy_period"):
            text = row.get(key) or ""
            parsed, proof = limit_rule(text), prove(doc, sent, note.get(key), text)
            if parsed and proof:
                break
        else:
            continue
        total = rupees(row.get("sum_insured"))
        if total and sure(note.get("sum_insured")):
            page, rects = locate(doc, sent, note[key], text)
            sum_page, sum_rects = locate(doc, sent, note["sum_insured"], row["sum_insured"])
            # Merged table cells can sit far from their row; then only the limit is highlighted.
            if sum_rects and sum_page.number == page.number and abs(sum_rects[0].y0 - rects[0].y0) < 80:
                proof = crop(page, sum_rects + rects)
            bands.append({"sum": total, **parsed, "text": text, "proof": proof})
        elif not row.get("sum_insured"):
            rules.append({**parsed, "text": text, "proof": proof})
    # Two different rules means we can't tell which one applies, so we use neither.
    rule = rules[0] if len({(x["pct"], x["amount"]) for x in rules}) == 1 else None
    bands = sorted({b["sum"]: b for b in bands}.values(), key=lambda b: b["sum"])

    wait, note = None, notes.get("cataract_waiting_period_months")
    months = re.findall(r"\d+", str(result.get("cataract_waiting_period_months") or ""))
    if len(months) == 1 and sure(note):
        page, rects = locate(doc, sent, note, months[0])
        named = [r for r in (page.search_for("cataract") if rects else []) if 0 < r.y0 - rects[0].y0 < 170 and abs(r.x0 - rects[0].x0) < 150]
        wait = {"months": int(months[0]), "proof": crop(page, rects + named[:1])} if rects else None

    wait = wait or split_wait(doc, texts, sent)

    context, copay = copay_context(texts), {"who": "nobody"}
    if context:
        who, odds = sarvam.choose(context, "Under this policy wording, who must pay a co-payment on a cataract claim?", {
            "everyone": "Every insured person on every claim",
            "some": "Only some people, for example those who joined above a certain age",
            "optional": "Only if the customer chose a co-payment option",
            "nobody": "Co-payment is only defined, not charged"})
        note, pct = notes.get("copay_percent"), percent(str(result.get("copay_percent") or ""))
        if pct is None and re.fullmatch(r"\d+(\.\d+)?", str(result.get("copay_percent") or "")):
            pct = float(result["copay_percent"])
        proof = prove(doc, sent, note, f"{pct:g}%") if pct else None
        if proof:
            # Below 0.8 we never assume: the app asks the user whether it applies.
            copay = {"who": "everyone" if who == "everyone" and odds >= 0.8 else "some", "pct": pct,
                     "text": result.get("copay_applies_to") or "", "proof": proof}
        elif who != "nobody":
            copay = {"who": "unclear"}

    facts = [f for f in (rule or (bands[0] if bands else None), wait, copay if "proof" in copay else None) if f]
    thumbs = []
    for f in facts:
        page = doc[f["proof"]["page"] - 1]
        thumbs.append({"page": page.number + 1, "img": data_url(page.get_pixmap(dpi=50))})
    return {"name": name, "pages": len(doc), "bands": bands, "rule": rule, "wait": wait, "copay": copay, "thumbs": thumbs}
