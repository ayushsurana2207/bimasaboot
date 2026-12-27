# BimaSaboot

**Know what you'll pay before the hospital bill.** Upload an Indian health insurance policy, say what the hospital quoted, and see what the policy pays, what you pay, and the exact words on the page that prove it. Then send it to your family as a voice note in Hindi, Tamil or English.

**[Try it live](https://bimasaboot.onrender.com)**: pick a sample policy, no upload or login needed. The first visit can take a minute while the free server wakes up.

It works for cataract surgery today.

## The same surgery, three real policies

One eye, a ₹60,000 quote, ₹5 lakh sum insured, past the waiting period:

| Policy | Cataract limit | Co-pay | Policy pays | You pay |
|---|---|---|---|---|
| Arogya Sanjeevani, Aditya Birla | ₹40,000 | 5% | ₹38,000 | ₹22,000 |
| Arogya Sanjeevani, SBI General | ₹40,000 | 5% | ₹38,000 | ₹22,000 |
| Family Health Optima, Star Health | ₹40,000 | none if you joined before 61 | ₹40,000 | ₹20,000 |
| Family Health Optima, Star Health | ₹40,000 | 20% if you joined at 61 or older | ₹32,000 | ₹28,000 |

The clauses come from the insurers' published policy wordings. The surgery and quote are an example. Policies change, so check the current wording.

## How it uses Sarvam AI

| Product | Job |
|---|---|
| Document AI (Extract) | Reads limits, co-pays and waiting periods, with the position and confidence of each |
| Prism | Decides who a co-pay applies to, and reads waiting lists that run across two pages |
| Sarvam 105B | Understands the question in any mix of languages |
| Saaras v4 | Turns speech into text, and listens back to each voice note |
| Bulbul v4 Flash | Speaks the voice note |

## Why you can trust the numbers

- Rupee sums are ordinary, tested code. No AI output is used as a total.
- A value is used only if it scores at least 80% confidence and has a position on the page.
- If something isn't found, the app says so and gives you the question to ask your insurer.
- Each voice note is transcribed again and is only played if every amount matches.

It gives an estimate, not a claim decision or insurance advice.

## Run it

```sh
pip install -r requirements.txt
SARVAM_API_KEY=your_key uvicorn app.main:app --reload
```

Open http://localhost:8000. The sample policies work without uploading anything.

Tests: `pip install pytest && python -m pytest tests` and `node --test tests/calc.test.mjs`.

[Deploy to Render](https://render.com/deploy?repo=https://github.com/ayushsurana2207/bimasaboot)

## Privacy

Uploads are processed in memory and not written to disk. Results stay in memory until the server restarts. Sarvam keeps submitted documents for 8 days.

## Licence

AGPL-3.0. Policy excerpts belong to their insurers.
