"""Save real results for the sample policies: python make_samples.py (needs the PDFs in data/policies)."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.policy import analyse

SAMPLES = {
    "abhi": ("Arogya Sanjeevani, Aditya Birla", "https://www.adityabirlacapital.com/healthinsurance/assets/PDF/20250630T055903.pdf"),
    "star_fho": ("Family Health Optima, Star Health", "https://www.idfcfirstbank.com/content/dam/idfcfirstbank/pdf/insurance/01-FHO-Insurance-policy-wordings.pdf"),
    "sbi": ("Arogya Sanjeevani, SBI General", "https://content.sbigeneral.in/uploads/17e307c5769542a8b05d3f969bcbd9a6.pdf")}


def save(item):
    key, (name, source) = item
    out = {**analyse(Path(f"data/policies/{key}.pdf").read_bytes(), name), "source": source}
    Path(f"app/samples/{key}.json").write_text(json.dumps(out, ensure_ascii=False))
    img = lambda f: {k: v for k, v in f.items() if k != "proof"} | {"page": f["proof"]["page"], "marks": f["proof"]["marks"]} if f and "proof" in f else f
    return key, {"bands": [img(b) for b in out["bands"]], "rule": img(out["rule"]), "wait": img(out["wait"]), "copay": img(out["copay"])}


with ThreadPoolExecutor() as ex:
    for key, facts in ex.map(save, [(k, v) for k, v in SAMPLES.items() if not sys.argv[1:] or k in sys.argv[1:]]):
        print(key, json.dumps(facts, ensure_ascii=False, indent=1))
