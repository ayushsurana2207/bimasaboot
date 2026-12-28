"""Strings here are copied from the real policy wordings."""
import os

os.environ.setdefault("SARVAM_API_KEY", "unused")
import pytest
from fastapi.testclient import TestClient

from app import main, policy


@pytest.mark.parametrize("text,want", [
    ("25% of Sum Insured or Rs.40,000/-, whichever is lower", {"pct": 25.0, "amount": 40000}),
    ("Up to 12,000/- per eye, per policy period", {"pct": None, "amount": 12000}),
    ("10% or Rs.50,000, whichever is higher", None),
    ("Rs.25,000 to Rs.50,000", None),
    ("As per schedule", None)])
def test_limit_rule(text, want):
    assert policy.limit_rule(text) == want


def test_rupees():
    assert policy.rupees("10,00,000/-") == 1000000
    assert policy.rupees("5 lakh") == 500000
    assert policy.rupees("50,000 or 75,000") is None


def test_copay_context_keeps_whole_clause():
    clause = "This policy is subject to co-payment of 20% of each and every claim amount for insured persons whose age at the time of entry is 61 years and above."
    assert clause in policy.nearby(["x " * 400, clause, "y " * 400], "co-?pay")


def test_note_amounts_and_grouping():
    n = main.Note(lang="ta-IN", treatment="knee", state="covered", quote=160000, pays=38000, months=24)
    assert main.numbers(main.note_text(n)) == {160000, 38000, 122000}
    assert main.inr(160000) == "₹1,60,000" and main.inr(500) == "₹500" and main.inr(12345678) == "₹1,23,45,678"


def test_bad_uploads_never_reach_sarvam(monkeypatch):
    monkeypatch.setattr(main.sarvam, "call", lambda *a, **k: pytest.fail("called Sarvam"))
    c = TestClient(main.app)
    up = lambda b: c.post("/api/policy", files={"file": ("a.pdf", b, "application/pdf")})
    assert up(b"<html>").status_code == 415
    assert up(b"%PDF-1.7 broken").status_code == 422
    assert up(b"%PDF-" + b"0" * main.MAX_PDF).status_code == 413


def test_rate_limit(monkeypatch):
    monkeypatch.setitem(main.LIMITS, "ask", (1, 9))
    monkeypatch.setattr(main.sarvam, "understand", lambda t: {})
    main.hits.clear()
    c = TestClient(main.app)
    assert [c.post("/api/ask", json={"text": "cataract"}).status_code for _ in range(2)] == [200, 429]


def test_waiting_list_split_across_pages():
    pages = ["Definitions", "excluded until the expiry of 24/48 months of continuous coverage. i. 24 Months waiting period 1. Benign ENT disorders",
             "8. Benign prostate hypertrophy 9. Cataract and age-related eye ailments", "Contact us"]
    assert policy.wait_pages(pages) == [1, 2]


def test_value_without_a_position_is_not_used():
    assert policy.prove(None, [0], {"confidence": 1, "sources": [{"page_num": 1}]}, "Rs.40,000/-") is None


def test_every_note_fills_in():
    for lang in main.TREATMENT:
        for t in main.TREATMENT[lang]:
            for state in main.WORDS:
                assert "{" not in main.note_text(main.Note(lang=lang, treatment=t, state=state, quote=60000, pays=0, months=24))


@pytest.mark.parametrize("text,excluded", [
    ("18. Maternity Expenses (Code - Excl18): i. Medical treatment expenses traceable to childbirth", True),
    ("18. Maternity (Excl18) traceable to childbirth. Note: Except to the extent covered under Coverage 2", False),
    ("Maternity cover: we will pay delivery expenses traceable to childbirth", False)])
def test_maternity_is_only_ever_excluded_or_unknown(text, excluded):
    doc = policy.pymupdf.open()
    doc.new_page().insert_textbox((40, 40, 560, 300), text)
    found = policy.maternity(doc, [text])
    assert (found or {}).get("status") == ("excluded" if excluded else None)


def test_a_printed_line_separates_table_cells():
    page = policy.pymupdf.open().new_page()
    page.draw_line((200, 130), (300, 130))
    R = policy.pymupdf.Rect
    value = R(220, 105, 280, 115)
    assert policy.same_cell(page, R(50, 115, 90, 125), value)
    assert not policy.same_cell(page, R(50, 140, 90, 150), value)


def test_only_the_subject_of_an_exclusion_is_excluded():
    text = ("Specific waiting period Code Excl02 list 1. Calculi 8. Cosmetic or plastic Surgery (Code- Excl08) Expenses for cosmetic or plastic surgery or any "
            "treatment to change appearance unless for reconstruction following an Accident, Burns or Cancer 15. Refractive Error (Code- Excl15) Expenses")
    words = text.split()
    kind = dict(zip(words, policy.exclusion_codes(words)))
    assert kind["Calculi"] == "waiting" and kind["Refractive"] == "excluded"
    assert kind["Cancer"] is None


def test_condition_reports_clauses_and_absence(monkeypatch):
    doc = policy.pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(["15. Refractive Error (Code- Excl15) Expenses related to", "correction of eye sight. Treatment of dental problems."] + ["Filler text for this page."] * 6):
        page.insert_text((60, 80 + 20 * i), line)
    data = doc.tobytes()
    out = policy.condition(data, "LASIK", [])
    assert [c["kind"] for c in out["clauses"]] == ["excluded"] and out["wait"] is None
    assert policy.condition(data, "ENT", [])["clauses"] == []  # not the "ent" inside "Treatment"


@pytest.mark.parametrize("name,word,want", [("kidney stones", "calculi in urinary system", True), ("kidney failure", "calculi in urinary system", False),
                                            ("gallstones", "gall bladder", True), ("uterine cancer", "uterus", False), ("IVF treatment", "infertility", True)])
def test_printed_names(name, word, want):
    assert (word in policy.printed_names(name)) is want


def test_an_exception_in_a_waiting_list_is_not_a_wait(monkeypatch):
    doc = policy.pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(["2. Specific waiting period - Code Excl 02 Expenses excluded until the expiry of 24 months.", "8. Diseases of Uterus (other than due to Cancer)"] + ["Filler text for this page."] * 4):
        page.insert_text((40, 80 + 20 * i), line)
    monkeypatch.setattr(policy, "waits", lambda *a: {})
    out = policy.condition(doc.tobytes(), "uterine cancer", [])
    assert out["wait"] is None and [c["kind"] for c in out["clauses"]] == ["mention"]


def test_short_forms_are_spelled_out():
    assert main.sarvam.spell_out("Papa ko TB hai") == "Papa ko tuberculosis hai"
    assert main.sarvam.spell_out("subtle") == "subtle"
