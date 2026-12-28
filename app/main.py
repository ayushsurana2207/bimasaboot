import base64
import json
import logging
import re
import time
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Literal

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import policy, sarvam

HERE = Path(__file__).parent
MAX_PDF, MAX_AUDIO = 10_000_000, 3_000_000
# (per visitor per hour, everyone per day): protects the Sarvam credits behind a public link.
LIMITS = {"policy": (6, 80), "ask": (30, 500), "voice": (20, 300)}

log = logging.getLogger("bimasaboot")
app = FastAPI(title="BimaSaboot", docs_url=None, redoc_url=None, openapi_url=None)
hits, lock = defaultdict(list), Lock()
results = {}  # shortcut: in memory, lost on restart; upgrade if we run more than one server


def allow(kind, request):
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or request.client.host
    mine, everyone = LIMITS[kind]
    now = time.time()
    with lock:
        for key, window, cap in (((kind, ip), 3600, mine), ((kind, None), 86400, everyone)):
            hits[key] = [t for t in hits[key] if now - t < window]
            if len(hits[key]) >= cap:
                raise HTTPException(429, "Too many checks right now. Try a sample policy, or come back in an hour.")
        hits[(kind, ip)].append(now)
        hits[(kind, None)].append(now)


@app.exception_handler(sarvam.SarvamError)
def sarvam_failed(_, e):
    log.error("sarvam: %s", e)
    return JSONResponse({"detail": "The reading service didn’t respond. Try again in a minute."}, 502)


@app.exception_handler(policy.PolicyError)
def policy_failed(_, e):
    return JSONResponse({"detail": str(e)}, 422)


def pdf_bytes(file):
    data = file.file.read(MAX_PDF + 1)
    if len(data) > MAX_PDF:
        raise HTTPException(413, "This file is over 10 MB. Upload a smaller PDF.")
    if b"%PDF-" not in data[:1024]:
        raise HTTPException(415, "Upload the policy as a PDF.")
    return data


@lru_cache(maxsize=8)
def sample_pdf(key):
    """The insurer's own published PDF. We link to these files instead of copying them into the repo."""
    source = json.loads((HERE / "samples/compare.json").read_text())[key]["source"]
    try:
        r = httpx.get(source, timeout=25, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
    except httpx.HTTPError as e:
        log.error("sample %s: %s", key, e)
        raise HTTPException(502, "The insurer’s website didn’t respond. Try another example.")
    if b"%PDF-" not in r.content[:1024]:
        raise HTTPException(502, "The insurer has moved this policy. Try another example.")
    return r.content


@app.post("/api/condition")
def any_condition(request: Request, name: str = Form(min_length=3, max_length=80), terms: list[str] = Form([], max_length=8),
                  sample: Literal["abhi", "star_fho", "sbi"] | None = Form(None), file: UploadFile | None = File(None)):
    if not sample and not file:
        raise HTTPException(422, "Upload your policy PDF first.")
    data = sample_pdf(sample) if sample else pdf_bytes(file)
    allow("ask", request)
    return policy.condition(data, name, [t[:60] for t in terms])


@app.post("/api/policy")
def read_policy(request: Request, file: UploadFile = File()):
    data = pdf_bytes(file)
    key = sha256(data).hexdigest()
    if key not in results:
        allow("policy", request)
        name = re.sub(r"\.pdf$", "", file.filename or "Your policy", flags=re.I)[:60]
        if len(results) >= 50:
            results.pop(next(iter(results)))
        results[key] = policy.analyse(data, name)
    return results[key]


class Ask(BaseModel):
    text: str = Field(min_length=2, max_length=500)


@app.post("/api/ask")
def ask(request: Request, body: Ask):
    allow("ask", request)
    text = sarvam.spell_out(body.text)
    r = sarvam.understand(text)
    if r.get("treatment") in ("other", "unclear"):
        r["condition"], r["words"] = sarvam.search_words(text)
        r["treatment"] = "other" if r["condition"] else "unclear"
    return r


@app.post("/api/hear")
def hear(request: Request, file: UploadFile = File()):
    audio = file.file.read(MAX_AUDIO + 1)
    if len(audio) > MAX_AUDIO:
        raise HTTPException(413, "That recording is too long. Keep it under 30 seconds.")
    allow("ask", request)
    return {"text": sarvam.transcribe(audio, (file.content_type or "audio/webm").split(";")[0])}


class Note(BaseModel):
    lang: Literal["hi-IN", "ta-IN", "en-IN"]
    treatment: Literal["cataract", "knee", "hernia", "gallbladder", "maternity"]
    state: Literal["covered", "waiting", "excluded"]
    quote: int = Field(ge=1000, le=1_000_000)
    pays: int = Field(ge=0, le=1_000_000)
    months: int = Field(ge=0, le=120)


# Fixed wording: Mayura turned "about ₹38,000" into "up to ₹38,000" in Tamil, so amounts never go through translation.
TREATMENT = {
    "en-IN": {"cataract": "the cataract surgery", "knee": "the knee replacement", "hernia": "the hernia surgery", "gallbladder": "the gallbladder surgery", "maternity": "the delivery"},
    "hi-IN": {"cataract": "मोतियाबिंद के ऑपरेशन", "knee": "घुटना बदलने के ऑपरेशन", "hernia": "हर्निया के ऑपरेशन", "gallbladder": "पित्त की थैली के ऑपरेशन", "maternity": "डिलीवरी"},
    "ta-IN": {"cataract": "கண்புரை அறுவை சிகிச்சைக்கு", "knee": "முழங்கால் மூட்டு மாற்று அறுவை சிகிச்சைக்கு", "hernia": "குடலிறக்க அறுவை சிகிச்சைக்கு", "gallbladder": "பித்தப்பை அறுவை சிகிச்சைக்கு", "maternity": "பிரசவத்திற்கு"}}
WORDS = {
    "covered": {
        "en-IN": "The hospital quoted {q} for {t}. The policy may pay about {p}. We may need to pay about {y}. Ask the hospital to get pre-authorisation first.",
        "hi-IN": "{t} के लिए अस्पताल ने {q} बताए हैं। पॉलिसी से लगभग {p} मिल सकते हैं। हमें लगभग {y} देने पड़ सकते हैं। पहले अस्पताल से प्री-ऑथराइज़ेशन करवा लें।",
        "ta-IN": "{t} மருத்துவமனை {q} கேட்டுள்ளது. பாலிசி சுமார் {p} தரலாம். நாம் சுமார் {y} செலுத்த வேண்டியிருக்கலாம். முதலில் மருத்துவமனை மூலம் முன் அனுமதி பெறுங்கள்."},
    "waiting": {
        "en-IN": "The policy does not cover {t} yet. It must run for {m} months first. For now we may need to pay the full {q}. Ask the insurer for the exact date cover starts.",
        "hi-IN": "पॉलिसी में {t} का खर्च अभी कवर नहीं है। इसके लिए पॉलिसी के {m} महीने पूरे होने चाहिए। अभी पूरे {q} हमें देने पड़ सकते हैं। कवर शुरू होने की सही तारीख बीमा कंपनी से पूछ लें।",
        "ta-IN": "இந்த பாலிசியில் {t} இப்போது காப்பீடு இல்லை. முதலில் {m} மாதங்கள் முடிய வேண்டும். இப்போது முழு {q} நாமே செலுத்த வேண்டியிருக்கலாம். சரியான தேதியை காப்பீட்டு நிறுவனத்திடம் கேளுங்கள்."},
    "excluded": {
        "en-IN": "The policy does not cover {t}. We may need to pay the full {q}. Ask the insurer to confirm before the hospital booking.",
        "hi-IN": "पॉलिसी में {t} का खर्च कवर नहीं है। पूरे {q} हमें देने पड़ सकते हैं। अस्पताल बुक करने से पहले बीमा कंपनी से पक्का कर लें।",
        "ta-IN": "இந்த பாலிசியில் {t} காப்பீடு இல்லை. முழு {q} நாமே செலுத்த வேண்டியிருக்கலாம். மருத்துவமனையில் பதிவு செய்வதற்கு முன் காப்பீட்டு நிறுவனத்திடம் உறுதி செய்யுங்கள்."}}


def inr(n):
    s = str(int(n))
    head, tail = s[:-3], s[-3:]
    head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
    return "₹" + (head + "," if head else "") + tail


def note_text(n):
    return WORDS[n.state][n.lang].format(t=TREATMENT[n.lang][n.treatment], q=inr(n.quote), p=inr(n.pays), y=inr(n.quote - n.pays), m=n.months)


def numbers(text):
    return {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text) if x.strip(",")}


@lru_cache(maxsize=200)
def voice(text, lang):
    """Speak the note, then listen back: audio is only returned if every number is heard correctly."""
    for _ in range(2):
        audio = sarvam.speak(text, lang)
        heard = sarvam.transcribe(audio, "audio/mpeg")
        if numbers(text) <= numbers(heard):
            return base64.b64encode(audio).decode()
        log.warning("voice check failed: %s heard as %s", numbers(text), numbers(heard))
    return None


@app.post("/api/text")
def message(body: Note):
    return {"text": note_text(body)}


@app.post("/api/voice")
def voice_note(request: Request, body: Note):
    allow("voice", request)
    audio = voice(note_text(body), body.lang)
    if not audio:
        raise HTTPException(502, "The voice note didn’t pass our amount check. Share the text instead.")
    return {"audio": audio}


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/")
def home():
    return FileResponse(HERE / "static/index.html")


app.mount("/samples", StaticFiles(directory=HERE / "samples"))
app.mount("/static", StaticFiles(directory=HERE / "static"))
