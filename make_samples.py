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


def bare(x):
    """The same facts without pictures, for the side-by-side comparison."""
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items() if k not in ("proofs", "thumbs")}
    return [bare(v) for v in x] if isinstance(x, list) else x


def save(item):
    key, (name, source) = item
    out = {**analyse(Path(f"data/policies/{key}.pdf").read_bytes(), name), "source": source}
    Path(f"app/samples/{key}.json").write_text(json.dumps(out, ensure_ascii=False))
    return out


with ThreadPoolExecutor() as ex:
    list(ex.map(save, [(k, v) for k, v in SAMPLES.items() if not sys.argv[1:] or k in sys.argv[1:]]))
every = {k: bare(json.loads(Path(f"app/samples/{k}.json").read_text())) for k in SAMPLES}
Path("app/samples/compare.json").write_text(json.dumps(every, ensure_ascii=False))
for k, v in every.items():
    print(k, json.dumps(v, ensure_ascii=False), "\n")
