# BimaSaboot

**Know what you'll pay before the hospital bill.** Upload an Indian health insurance policy, say what the hospital quoted, and see what the policy pays, what you pay, and the exact words on the page that prove it. Then send it to your family as a voice note in Hindi, Tamil or English.

<img src="docs/rooms.png" width="300" alt="A knee replacement quote of 2,50,000 rupees. With a 10,000 rupee room, the policy pays about 1,18,750 and you pay about 1,31,250.">

**[Try it live](https://bimasaboot.onrender.com)**: upload your own policy, or open an example without uploading anything. The first visit can take a minute while the free server wakes up.

It estimates rupees for cataract surgery, knee replacement, hernia surgery, gallbladder surgery and delivery. For any other condition, such as kidney stones or LASIK, it shows the waiting period, exclusion or mention printed in the policy, with the page.

**[Try it live](https://bimasaboot.onrender.com)**: upload your own policy, or open an example without uploading anything. The first visit can take a minute while the free server wakes up.

It works for cataract surgery today.

## What it found in three real policies

**A nicer room can cost you ten times more.** Take a ₹2,50,000 knee replacement with ₹5 lakh cover under Aditya Birla's Arogya Sanjeevani policy, for two nights, after the waiting period:

| Room | Policy pays | You pay |
|---|---|---|
| ₹5,000 a day | ₹2,37,500 | ₹12,500 |
| ₹10,000 a day | ₹1,18,750 | ₹1,31,250 |

The policy allows ₹5,000 a day for the room. Above that, it cuts the rest of the bill in the same proportion. Medicines are exempt, so the real cut may be smaller.

**The wait for the same knee replacement is 24, 36 or 48 months,** depending on the policy:

| Policy | Cataract limit | Knee wait | Co-pay | Delivery |
|---|---|---|---|---|
| Arogya Sanjeevani, Aditya Birla | ₹40,000 | 36 months | 5% | Not covered |
| Arogya Sanjeevani, SBI General | ₹40,000 | 48 months | 5% | Not covered |
| Family Health Optima, Star Health | ₹40,000 | 24 months | 20% if you joined at 61 or older | Not covered |

The clauses come from the insurers' published wordings, with ₹5 lakh cover. The surgery, quote and room are examples. Policies change, so check the current wording.

## How it uses Sarvam AI

| Product | Job |
|---|---|
| Document AI (Extract) | Reads treatment limits, room rent limits and co-pays, with the position and confidence of each |
| Prism | Decides who a co-pay applies to, and matches each treatment to its waiting-period list, even across pages |
| Sarvam 105B | Understands the question in any mix of languages |
| Saaras v4 | Turns speech into text, and listens back to each voice note |
| Bulbul v4 Flash | Speaks the voice note |

## Why you can trust the numbers

- Rupee sums are ordinary, tested code. No AI output is used as a total.
- A value is used only if it scores at least 80% confidence and has a position on the page.
- In tables, the app checks the printed lines, so a limit can't be matched to the wrong row.
- For other conditions, AI only suggests search words. A result needs those words printed in the policy, and the app never says a condition is covered.
- If something isn't found, the app says so and gives you the question to ask your insurer.
- Each voice note is transcribed again and is only played if every amount matches.

It gives an estimate, not a claim decision or insurance advice.

## Run it

```sh
pip install -r requirements.txt
SARVAM_API_KEY=your_key uvicorn app.main:app --reload
```

Open http://localhost:8000. The example policies work without uploading anything.

Tests: `pip install pytest && python -m pytest tests` and `node --test tests/calc.test.mjs`.

[Deploy to Render](https://render.com/deploy?repo=https://github.com/ayushsurana2207/bimasaboot)

## Privacy

Uploads are processed in memory and not written to disk. Results stay in memory until the server restarts. Sarvam keeps submitted documents for 8 days.

## Licence

AGPL-3.0. Policy excerpts belong to their insurers.
