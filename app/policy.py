"""Turn a policy PDF into cover facts, each with a crop of the page that proves it."""
import base64
import re

import pymupdf

from . import sarvam

MAX_PAGES = 120
MAX_SENT = 8
MIN_CONFIDENCE = 0.8
# Words that name each treatment in a policy's waiting-period lists.
TERMS = {"cataract": ["cataract"], "knee": ["joint replacement", "arthroplasty"], "hernia": ["hernia"],
         "gallbladder": ["gall bladder", "gallbladder", "gall stone", "gallstone"]}
NAMES = {"cataract": "cataract", "knee": "joint replacement", "hernia": "hernia", "gallbladder": "gall bladder stones (calculi)"}
WAIT_HEAD = r"\d+\s*months\s*waiting\s+period|excluded\s+until\s+the\s+expiry\s+of\s+[\d/]+\s*months"
SCHEMA = {"type": "object", "properties": {
    "cataract_limits": {"type": "array", "description": "Every limit on cataract treatment. One row per sum insured band, or a single row if one rule covers all.", "items": {"type": "object", "properties": {
        "sum_insured": {"type": "string", "description": "Sum insured band this row applies to, if any"},
        "limit_per_eye": {"type": "string", "description": "Maximum payable per eye, verbatim"},
        "limit_per_policy_period": {"type": "string", "description": "Maximum payable per policy period, verbatim"}}}},
    "room_rent_limits": {"type": "array", "description": "Limits on normal room rent per day, not ICU. One row per sum insured band, or a single row if one rule covers all.", "items": {"type": "object", "properties": {
        "sum_insured": {"type": "string", "description": "Sum insured band this row applies to, if any"},
        "limit_per_day": {"type": "string", "description": "Maximum normal room rent per day, verbatim"}}}},
    "surgery_limits": {"type": "array", "description": "Separate rupee or percentage limits printed for joint replacement, hernia or gall bladder surgery. Empty if there are none.", "items": {"type": "object", "properties": {
        "treatment": {"type": "string", "enum": ["knee", "hernia", "gallbladder"]},
        "sum_insured": {"type": "string", "description": "Sum insured band this row applies to, if any"},
        "limit": {"type": "string", "description": "Maximum payable, verbatim"}}}},
    "copay_percent": {"type": "string", "description": "Co-payment percentage charged on claims"},
    "copay_applies_to": {"type": "string", "description": "Who or what the co-payment applies to, verbatim"}}}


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


def wait_pages(texts, terms=TERMS):
    """Pages holding waiting-period lists. A heading can sit on the page before the treatment it covers."""
    flats, found = [" ".join(t.split()) for t in texts], set()
    for i, flat in enumerate(flats):
        before = flats[i - 1][-2500:] if i else ""
        text = before + flat
        for m in re.finditer("|".join(rf"\b{re.escape(w)}" for words in terms.values() for w in words), flat, re.I):
            at = len(before) + m.start()
            start = max(0, at - 2500)
            heads = list(re.finditer(WAIT_HEAD, text[start:at], re.I))
            if heads:
                found |= {i} | ({i - 1} if start + heads[-1].start() < len(before) else set())
    return sorted(found)


def pick_pages(texts):
    """0-based pages worth sending to Document AI: treatment limits, room rent, then co-pay clauses."""
    def best(term, near, keep):
        scored = []
        for i, text in enumerate(texts):
            flat = " ".join(text.split())
            score = sum(len(re.findall(near, flat[max(0, m.start() - 250):m.end() + 400], re.I)) for m in re.finditer(term, flat, re.I))
            if score:
                scored.append((score, -i))
        return [-i for _, i in sorted(scored, reverse=True)[:keep]]

    pages = []
    for group in (best("cataract", r"per eye|each eye|limit|\d,\d{3}", 3),
                  best(r"room\s*rent|room,\s*boarding|room\s*charges", r"per day|/\s*day|sum insured|limits", 3),
                  best(r"co-?\s?pay(?:ment)?", r"\d+\s*%", 2),
                  best("|".join(w for t, words in TERMS.items() if t != "cataract" for w in words), r"up to (?:rs|inr|₹)|\d\d,\d{3}/", 1)):
        pages += [i for i in group if i not in pages]
    return sorted(pages[:MAX_SENT])


def nearby(texts, pattern, before=300, after=600):
    """Whole sentences around every match. A clipped clause made Prism confidently wrong."""
    flat, out, end = " ".join(" ".join(texts).split()), [], 0
    for m in re.finditer(pattern, flat, re.I):
        if m.end() + after > end:
            out.append(flat[max(end, m.start() - before):m.end() + after])
            end = m.end() + after
    return "\n".join(out)[:12000]


def crop(page, rects, pad=16):
    """A phone-width picture of the clause, with highlight boxes as percentages."""
    box = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        box |= r
    width = max(250, box.width + 24)
    x0 = max(page.rect.x0, min((box.x0 + box.x1 - width) / 2, page.rect.x1 - width))
    clip = pymupdf.Rect(x0, box.y0 - pad, x0 + width, box.y1 + pad) & page.rect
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


def waits(doc, texts, terms=TERMS, names=NAMES):
    """Months to wait for each treatment. Prism matches treatments to the lists, which can run over page breaks."""
    pages = wait_pages(texts, terms)
    state = "\n".join(texts[i] for i in pages)[:60000]
    months = sorted({m for h in re.findall(WAIT_HEAD, state, re.I) for m in re.findall(r"\d+", h)}, key=int)
    if not months:
        return {}
    options = {m: f"It is in the list that waits {m} months" for m in months} | {"none": "It is not in any waiting-period list"}
    picks = sarvam.choose_all(state, {t: f"Which specified disease waiting-period list includes {name}? Ignore the separate pre-existing disease rule." for t, name in names.items()}, options)
    found = {}
    for t, (pick, odds) in picks.items():
        if pick == "none" or odds < MIN_CONFIDENCE:
            continue
        spot = next(((i, r) for i in pages for word in terms[t] for r in words_at(doc[i], word)), None)
        heads = [(i, r) for i in pages for q in (f"{pick} months waiting", f"expiry of {pick} months") for r in phrase(doc[i], q)]
        heads = [h for h in heads if spot and h[0] <= spot[0]]
        if not heads:
            continue
        (i, word), (j, head) = spot, heads[-1]
        if i == j and abs(word.y0 - head.y0) < 150 and abs(word.x0 - head.x0) < 200:
            proofs = [crop(doc[i], [head, word])]
        else:
            proofs = [crop(doc[j], [head]), crop(doc[i], [word])]
        found[t] = {"months": int(pick), "proofs": proofs}
    return found


def phrase(page, text):
    """search_for splits justified text into words; join the pieces that sit side by side."""
    out = []
    for r in page.search_for(text):
        if out and abs(out[-1].y0 - r.y0) < 2 and 0 <= r.x0 - out[-1].x1 < 15:
            out[-1] |= r
        else:
            out.append(r)
    return out


def words_at(page, term):
    """Where a term is printed, on word boundaries: 'ent' must not match 'treatment'. Allows a plural ending."""
    clean = lambda t: re.sub(r"^\W+|\W+$", "", t).lower()
    want, words = [clean(w) for w in term.split()], page.get_text("words")
    have, out = [clean(w[4]) for w in words], []
    for i in range(len(words) - len(want) + 1):
        got = have[i:i + len(want)]
        if got[:-1] == want[:-1] and got[-1] in (want[-1], want[-1] + "s", want[-1] + "es"):
            box = pymupdf.Rect(words[i][:4])
            for w in words[i + 1:i + len(want)]:
                if abs(w[1] - box.y0) < 3:
                    box |= pymupdf.Rect(w[:4])
            out.append(box)
    return out


def same_cell(page, row, value):
    """False when a printed line runs between a row label and the value it was matched to.
    Document AI once gave Star's 5 lakh row the 5,000 room limit from the cell above, at high confidence."""
    x, (top, bottom) = (value.x0 + value.x1) / 2, sorted(((row.y0 + row.y1) / 2, (value.y0 + value.y1) / 2))
    for d in page.get_drawings():
        for item in d["items"]:
            if item[0] == "l":
                spans = [(item[1].x, item[2].x, item[1].y)] if abs(item[1].y - item[2].y) < 1 else []
            elif item[0] == "re":
                spans = [(item[1].x0, item[1].x1, y) for y in (item[1].y0, item[1].y1)]
            else:
                spans = []
            if any(min(a, b) <= x <= max(a, b) and top + 2 < y < bottom - 2 for a, b, y in spans):
                return False
    return True


def table(doc, sent, rows, notes, keys):
    """Limits as {'bands': [...]} per sum insured, or one {'rule': ...}. Rows without proof are dropped."""
    bands, rules = [], []
    for row, note in zip(rows or [], notes or []):
        for key in keys:
            text = row.get(key) or ""
            parsed, proof = limit_rule(text), prove(doc, sent, note.get(key), text)
            if parsed and proof:
                break
        else:
            continue
        total = rupees(row.get("sum_insured"))
        if total and sure(note.get("sum_insured")):
            page, rects = locate(doc, sent, note[key], text)
            # Find the printed label ourselves: Document AI sometimes points at the same number in another table.
            labels = [pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == row["sum_insured"].strip()]
            labels = labels or locate(doc, sent, note["sum_insured"], row["sum_insured"])[1]
            sum_rects = [x for x in labels if 0 < rects[0].x0 - x.x1 < 200 and abs(x.y0 - rects[0].y0) < 80 and same_cell(page, x, rects[0])][:1]
            if not sum_rects:
                continue
            proof = crop(page, sum_rects + rects)
            bands.append({"sum": total, **parsed, "text": text, "proofs": [proof]})
        elif not re.search(r"\d", row.get("sum_insured") or ""):
            rules.append({**parsed, "text": text, "proofs": [proof]})
    bands = sorted({b["sum"]: b for b in bands}.values(), key=lambda b: b["sum"])
    # Two different rules means we can't tell which one applies, so we use neither.
    rule = rules[0] if len({(x["pct"], x["amount"]) for x in rules}) == 1 else None
    return {"bands": bands, "rule": rule} if bands or rule else None


def maternity(doc, texts):
    """Excluded only when the policy uses IRDAI's standard exclusion code 18. We never claim it is covered:
    Prism once read an exclusion without its heading and called it cover."""
    flat = " ".join(" ".join(texts).split())
    code = re.search(r"maternity[^.]{0,40}excl\s*-?\s*18", flat, re.I)
    added = re.search(r"maternity\s+(cover|benefit)|except to the extent covered", flat[code.start():code.start() + 700] if code else "", re.I)
    if not code or added or re.search(r"(we will|company shall|we shall)[^.]{0,80}(maternity|childbirth|delivery expenses)", flat, re.I):
        return None
    hits = [(p, r) for p in doc for r in phrase(p, "traceable to childbirth")]
    return {"status": "excluded", "proofs": [crop(hits[0][0], [hits[0][1]])]} if hits else None


def open_policy(data):
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        texts = [p.get_text() for p in doc] if not doc.needs_pass else None
    except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError):
        raise PolicyError("This file couldn’t be opened as a PDF. Download it again and retry.")
    if texts is None:
        raise PolicyError("This PDF is locked with a password. Upload an unlocked copy.")
    if len(doc) > MAX_PAGES:
        raise PolicyError(f"This PDF has {len(doc)} pages. The limit is {MAX_PAGES}.")
    return doc, texts


# Names Indian policies print for conditions people call something else, taken from real wordings.
PRINTED = {
    r"gall|bile|cholecyst|cholelith": ["gall bladder"],
    r"(kidney|renal|urin\w*|ureter\w*)( \w+)? (stone|calcul)|nephrolith|urolith|pathri": ["kidney stones", "calculi in urinary system", "kidney calculi", "genitourinary tract calculi"],
    r"\bpiles|h(a)?emorr?hoid": ["piles", "hemorrhoids", "haemorrhoids"],
    r"lasik|refractive|spectacle|eye ?sight": ["refractive error"],
    r"ivf|vitro|infertil|reproduct": ["infertility", "ivf", "assisted reproduction"],
    r"hysterectomy|uterus|uterine|fibroid": ["hysterectomy", "uterus", "uterine bleeding"],
    r"tonsil|sinus|septum|ear surgery|\bent\b": ["tonsillectomy", "sinusitis", "benign ent disorder", "diseases of ent"],
    r"slip(ped)? dis[ck]|spin(e|al)|herniated": ["spinal diseases", "intervertebral disc", "inter vertebral disc", "vertebral diseases"],
    r"bariatric|obes|weight loss": ["obesity"],
    r"prostat": ["prostate", "benign prostate hypertrophy"],
    r"varicose": ["varicose veins"],
    r"chemo": ["chemotherapy"],
}


def printed_names(name):
    # Waiting lists for an organ usually leave out its cancers, so a cancer only matches cancer clauses.
    cancer = re.search(r"cancer|tumou?r|oncolog|carcinoma", name, re.I)
    return ["cancer"] if cancer else [w for pattern, words in PRINTED.items() if re.search(pattern, name, re.I) for w in words]


def exclusion_codes(words):
    """For each word, whether the policy's standard IRDAI exclusion section is about it: 'excluded', 'waiting' or None."""
    starts, flat = [], ""
    for w in words:
        starts.append(len(flat))
        flat += w + " "
    codes = []
    for m in re.finditer(r"Excl\W{0,3}(\d\d)", flat):
        # The heading, such as "15. Refractive Error", comes just before its code.
        numbers = list(re.finditer(r"\d+\. ?(?=[A-Z])", flat[max(0, m.start() - 60):m.start()]))
        codes.append((max(0, m.start() - 60) + numbers[-1].start() if numbers else m.start(), m.end(), int(m[1])))
    out = []
    for at in starts:
        kind = None
        for start, end, code in codes:
            # Only the subject of an exclusion counts. Clauses also name their exceptions, such as cancer under cosmetic surgery.
            if 4 <= code <= 18 and start <= at <= end + (600 if code == 17 else 90):
                kind = "excluded"
            elif code == 2 and end < at < end + 5000 and not any(end < s < at for s, _, _ in codes):
                kind = "waiting"
        out.append(kind)
    return out


def condition(data, name, terms):
    """What the policy prints about any condition. It reports clauses and never says 'covered'."""
    doc, texts = open_policy(data)
    if sum(map(len, texts)) < 100 * len(doc):
        raise PolicyError("This looks like a scan. For other conditions, upload a PDF with selectable text.")
    known = printed_names(name)
    terms = [t for t in dict.fromkeys(t.strip().lower() for t in [*known, name, *terms]) if len(t) > 2][:14]
    pages = [[w for w in p.get_text("words")] for p in doc]
    kinds = iter(exclusion_codes([w[4] for p in pages for w in p]))
    clauses, listed = [], False
    for page, words in zip(doc, pages):
        kind_at = {tuple(w[:2]): next(kinds) for w in words}
        boxes = sorted((b for t in terms for b in words_at(page, t)), key=lambda b: (b.y0, b.x0))
        last = {}
        for box in boxes:
            kind = next((k for (x, y), k in kind_at.items() if abs(x - box.x0) < 1 and abs(y - box.y0) < 3), None)
            listed = listed or kind == "waiting"
            if kind in last and abs(box.y0 - last[kind]) < 60:
                continue
            last[kind] = box.y0
            clauses.append({"kind": kind or "mention", "page": page, "box": box})
    wait = waits(doc, texts, {"it": terms}, {"it": name}).get("it") if listed else None
    if wait:
        clauses = [c for c in clauses if c["kind"] != "waiting"]
    # A waiting list also names what it leaves out ("other than due to Cancer"), so an unconfirmed hit is only a mention.
    clauses = [{**c, "kind": "excluded" if c["kind"] == "excluded" else "mention"} for c in clauses]
    clauses = sorted(clauses, key=lambda c: c["kind"] != "excluded")[:4]
    return {"condition": name, "pages": len(doc), "wait": wait,
            "clauses": [{"kind": c["kind"], "proofs": [crop(c["page"], [c["box"]], 34)]} for c in clauses]}


def analyse(data, name):
    doc, texts = open_policy(data)
    if sum(map(len, texts)) < 100 * len(doc):
        if len(doc) > MAX_SENT:
            raise PolicyError("This looks like a scan. Scans can have up to 8 pages for now.")
        sent = list(range(len(doc)))
    else:
        sent = pick_pages(texts)
    if not sent:
        raise PolicyError("We couldn’t find any cover limits here. Check that this is the full policy wording.")

    subset = pymupdf.open()
    for i in sent:
        subset.insert_pdf(doc, from_page=i, to_page=i)
    out = sarvam.extract(subset.tobytes(), SCHEMA)
    result, notes = out.get("result") or {}, out.get("annotations") or {}

    limits = {"cataract": table(doc, sent, result.get("cataract_limits"), notes.get("cataract_limits"), ("limit_per_eye", "limit_per_policy_period"))}
    rows = list(zip(result.get("surgery_limits") or [], notes.get("surgery_limits") or []))
    for t in ("knee", "hernia", "gallbladder"):
        mine = [x for x in rows if x[0].get("treatment") == t]
        limits[t] = table(doc, sent, [x[0] for x in mine], [x[1] for x in mine], ("limit",))
    room = table(doc, sent, result.get("room_rent_limits"), notes.get("room_rent_limits"), ("limit_per_day",))
    if room:
        flat = " ".join(" ".join(texts).split())
        room["proportionate"] = bool(re.search(r"same proportion as the admissible rate|in proportion to the eligible room rent|proportionate deduction will apply|subject to the proportionate deduction", flat, re.I))

    context, copay = nearby(texts, r"co-?\s?pay"), {"who": "nobody"}
    if context:
        who, odds = sarvam.choose(context, "Under this policy wording, who must pay a co-payment on a hospital claim?", {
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
                     "text": result.get("copay_applies_to") or "", "proofs": [proof]}
        elif who != "nobody":
            copay = {"who": "unclear"}

    waiting = waits(doc, texts)
    facts = [*limits.values(), room, copay, *waiting.values()]
    proofs = [p for f in facts if f for x in (f, f.get("rule"), *f.get("bands", [])[:1]) if x for p in x.get("proofs", [])]
    seen = list(dict.fromkeys(p["page"] for p in proofs))[:4]
    thumbs = [{"page": n, "img": data_url(doc[n - 1].get_pixmap(dpi=50))} for n in seen]
    return {"name": name, "pages": len(doc), "limits": limits, "room": room, "copay": copay, "waits": waiting,
            "maternity": maternity(doc, texts), "thumbs": thumbs}
