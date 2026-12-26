# Zippto Night Owl — Round 2 Data Analyst (Build)

End-to-end analysis, DuckDB SQL queries, interactive Streamlit dashboard, and CFO decision memo evaluating whether Zippto's late-night delivery (00:00–04:00 IST) makes or loses money.

## TL;DR Decision
**Modify & shrink — do NOT kill everywhere, do NOT subsidize.**
- **End the night free-delivery waiver immediately** (`+14.85%` aggregate lift decayed to **`-0.03%` by Week 16** — pure novelty — while destroying **₹24.73/order** in margin).
- **Pause/consolidate night ops in Hyderabad (`-₹52.14/order`) and Gurugram (`-₹50.65/order`).**
- **Retain & optimize Bengaluru (`-₹1.77/order`) and Mumbai (`-₹9.41/order`)** with MOV-gated delivery fees.

## Project Structure
```
zippto-night-owl/
├── app.py                        # Interactive Streamlit dashboard (+ Ask the Data chat)
├── requirements.txt              # Lightweight dependencies for Streamlit Cloud
├── sql/
│   ├── 01_cleaning.sql           # DuckDB cleaning pipeline (UTC->IST, dedup, cities, -R refunds)
│   └── 02_business_questions.sql # Exact SQL queries for all 12 business questions
├── scripts/
│   └── analyze.py                # Reproducible Python pipeline -> ./data & ./charts
├── data/                         # Pre-aggregated cubes/JSONs powering app.py (no 37MB raw CSV needed)
├── charts/                       # High-res charts embedded in the PDF report
└── report/
    ├── CFO_MEMO.md               # 1-page executive CFO memo (M6)
    ├── REPORT.md                 # Full report covering M1–M7 + Bonus
    ├── build_report_pdf.py       # Generates PDF report from charts & verified summary JSON
    └── Zippto_Night_Owl_Report.pdf
```

## The 12 Business Questions (Quick Reference)
| # | Question | Answer |
| :---: | :--- | :--- |
| 1 | Clean delivered orders (all 16 weeks) | **316,981** |
| 2 | Net GMV by city since launch (ranked) | 1. Bengaluru ₹32,123,771.74 · 2. Mumbai ₹29,164,027.49 · 3. Gurugram ₹17,017,372.66 · 4. Hyderabad ₹16,815,852.52 |
| 3 | Night order share since launch | **16.89%** (29,343 / 173,726) |
| 4 | AOV (night vs day) | Night **₹475.08** · Day **₹575.30** |
| 5 | On-time % (night vs day) | Night **80.31%** · Day **66.58%** |
| 6 | CM / order (night vs day, incl. all 896 store-nights) | Night **−₹21.52** · Day **+₹97.17** |
| 7 | Most negative night CM/order city | **Hyderabad (−₹52.14 / order)** |
| 8 | Night repeat rate (2+ night orders) | **85.72%** (7,687 / 8,968) |
| 9 | Refund rate (night vs day) | Night **2.72%** · Day **1.81%** |
| 10 | Duplicate order rows removed | **3,702** (vs 1,133 exact row dupes) |
| 11 | Raw UTC-stamped rows | **102,224** |
| 12 | Free-delivery lift (night orders/user) | **0.7467 vs 0.6501 (+14.85% lift)** |

## Run Locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Re-run Pipeline (with raw CSVs in parent folder or `--raw-dir`)
```bash
python scripts/analyze.py --raw-dir path/to/raw_data
python report/build_report_pdf.py
```

## Submission Links
- **Repository:** https://github.com/Pari-05/Zippto_Night_Owl
- **Report (PDF + CFO Memo):** `report/Zippto_Night_Owl_Report.pdf` (also [`report/REPORT.md`](report/REPORT.md) & [`report/CFO_MEMO.md`](report/CFO_MEMO.md))
- **Live Dashboard:** Deploy `app.py` via [Streamlit Community Cloud](https://zipptonightowl-dfcuwmc92288attfstcmro.streamlit.app/) (no login required)
