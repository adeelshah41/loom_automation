# Loom Quality Prediction System — Full Architecture
**SM Denim, Karachi | System Design Document for Antigravity**
**Version 3.0 — Agentic AI + RAG + LLM Pipeline**

---

## 1. Project Overview

### Goal
A planning supervisor fills a form during **loom allocation** to predict the expected fabric quality before assigning a set to a loom. The system predicts weaving quality points, explains the risk, and recommends better loom alternatives — all before the loom starts running.

### Critical Operational Context
- **Changes cannot be made once the loom is operating.** This system is strictly a planning tool. Predictions must happen during the allocation phase, before the set is assigned.
- **Looms run 24/7 and rarely stop.** Any stop recorded in INZ (warp break, mechanical, electrical) is a genuine quality/mechanical event — not routine downtime. Stop signals are highly meaningful and should be treated as strong predictors.
- **Article history is checked by planners before allocation.** Before assigning a loom to an article, planners already check which looms have run that article before. This is a key input point for the prediction system — article + loom history is a powerful feature.

### Business Impact
- Catch Grade B fabric before production — not at final inspection
- Reduce fabric waste and rework costs
- Give planners a data-driven loom allocation decision
- Build institutional knowledge about which loom + article combinations produce the best quality

### Quality Threshold
- **≤ 20 weaving points per 100 meters = Grade A (pass)**
- **> 20 weaving points per 100 meters = Grade B (reject)**

---

## 2. High-Level System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                   PLANNING SUPERVISOR UI                        │
│                  (Form — Web / APEX / Mobile)                   │
│          Loom No | Set No | Article auto-fetched                │
└─────────────────────────┬───────────────────────────────────────┘
                          │ Structured JSON
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                            │
│                   (Existing Fab AI Stack)                       │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    LangGraph Agent                              │
│                                                                 │
│   ┌─────────┐   ┌──────────┐   ┌──────────┐   ┌────────────┐  │
│   │Planning │──▶│  Tools   │──▶│   RAG    │──▶│  Response  │  │
│   │  LLM    │   │Execution │   │  Layer   │   │Generation  │  │
│   └─────────┘   └──────────┘   └──────────┘   └────────────┘  │
└─────────────────────────┬───────────────────────────────────────┘
                          │
          ┌───────────────┼───────────────┐
          ▼               ▼               ▼
   ┌─────────────┐ ┌────────────┐ ┌────────────────┐
   │   Oracle    │ │  ML Model  │ │  RAG Knowledge │
   │  Database   │ │ (XGBoost)  │ │      Base      │
   └─────────────┘ └────────────┘ └────────────────┘
```

---

## 3. Input — The Planning Form

The supervisor fills one form during allocation planning. The form is intentionally minimal — most data is auto-fetched by the system using the set number and loom ID.

| Field | Type | Source |
|---|---|---|
| `LOOM_NO` | Dropdown | 112 confirmed looms (301–357, 601–655) |
| `SET_NO` | Input / Dropdown | The set being planned for allocation |

**Auto-fetched by system using SET_NO + LOOM_NO (no manual entry needed):**

| Field | Fetched From |
|---|---|
| `ARTICLE_NO` (QLTYCODE) | `RPT_DAILY_LOOM_SUMMARY` — mapped via SETNO + LOOMID |
| `PICKS_PER_INCH` | `RPT_DAILY_LOOM_SUMMARY` |
| `TOTAL_ENDS` | `RPT_DAILY_LOOM_SUMMARY` |
| `BEAM_LENGTH` | `RPT_DAILY_LOOM_SUMMARY` |
| `CONTRACTION` | `RPT_DAILY_LOOM_SUMMARY` |
| `BEAM_NO` | `RPT_DAILY_LOOM_SUMMARY` |

> **Key insight:** QLTYCODE (article number) is stored in the INZ table and can be auto-fetched using SETNO + LOOMID. The planner only needs to provide two inputs — the rest is resolved automatically.

This submits as a clean JSON payload to FastAPI. No natural language parsing needed.

---

## 4. The Correct Join Key — Critical Design Decision

### Previous (Wrong) Assumption
Join was attempted on date: `DATE_OF_REPORT = TR_DATE - 1`

This was incorrect. A set does not complete in one day. One set can run on a loom across multiple days (e.g., set 036232 ran on loom 640 from 17/05 to 22/05). Inspection of the resulting rolls happened on 25–26/05 — 7–8 days after the set started. The lag is variable and depends entirely on how long the set takes to complete.

### Correct Join Key
```
RPT_DAILY_LOOM_SUMMARY.SETNO  =  DETAIL.LOT_NO
RPT_DAILY_LOOM_SUMMARY.LOOMID =  DETAIL.LOOM_NO
```

### Training Granularity Change
| | Old (wrong) | New (correct) |
|---|---|---|
| One training row = | one loom, one day | one loom, one complete set |
| INZ features = | single day values | aggregated across all days set ran on loom |
| Target = | weaving pts for that day | total weaving pts across all rolls from that set on that loom |

This is more meaningful: the model learns "given how loom X behaved throughout this entire set run, what quality did it produce?" rather than matching arbitrary daily snapshots with inconsistent lags.

---

## 5. The LangGraph Agent — Core Orchestration

The agent receives the form payload and orchestrates everything that follows. It plans, reasons, and decides which tools to call based on what it finds at each step.

### 5.1 Agent Nodes

```
Entry
  └──▶ Planning Node (LLM 1)
         └──▶ Tool Execution Node
                ├──▶ [fetch_set_config]           ← always
                ├──▶ [get_loom_history]            ← always
                ├──▶ [get_article_loom_history]    ← always (new)
                ├──▶ [predict_quality]             ← always
                ├──▶ [get_defect_history]          ← Grade B only
                ├──▶ [get_alternative_looms]       ← Grade B only
                └──▶ [query_rag_knowledge]         ← Grade B only
         └──▶ Response Generation Node (LLM 2)
                └──▶ Final structured output
```

### 5.2 Planning Node — LLM 1

Called before any tool runs. Receives the raw form payload (loom_no + set_no).

**Responsibilities:**
- Validate that the set number exists in Oracle
- Validate that the loom number is in the confirmed 112-loom scope
- Check if the loom has sufficient history (last N sets) to make a reliable prediction
- Flag if this loom has never run this article before (no article history available)
- Flag if the planned article configuration is outside normal ranges
- Output an execution plan: which tools to call, what to watch for, any pre-warnings

**Why LLM and not rule-based:** Edge cases are open-ended. A loom might have run 500 sets but none of this specific article. A set number might exist in Oracle but have no prior runs on any loom yet. The LLM handles novel situations gracefully and communicates them clearly.

**Model:** Claude via Anthropic API (same as Fab AI)

---

### 5.3 Tool Execution Node — The 6 Tools

---

**Tool 1 — `fetch_set_config`**

Fetches the article configuration for the given set from `RPT_DAILY_LOOM_SUMMARY` using SETNO + LOOMID. Returns QLTYCODE, PICKS_PER_INCH, TOTAL_ENDS, BEAM_LENGTH, CONTRACTION, BEAM_NO.

Always called first. Auto-populates the configuration the planner would otherwise enter manually.

---

**Tool 2 — `get_loom_history`**

Fetches the past N completed sets on this loom from `RPT_DAILY_LOOM_SUMMARY`. Aggregates per set: average efficiency, average RPM, total warp breaks, total weft breaks, stop counts by type (WPC, WFC, LNG1–LNG7, OSC, POC).

Since looms run 24/7, every stop in this history is a genuine signal. Returns rolling averages across the last N sets as the loom health snapshot.

Always called second.

---

**Tool 3 — `get_article_loom_history`** *(New)*

Fetches how this specific loom has historically performed on this specific article (QLTYCODE). Queries the joined training data for all past set runs where LOOMID = this loom AND QLTYCODE = this article. Returns:
- Number of times this loom has run this article
- Average weaving points per 100m achieved
- Average grade (% A vs % B)
- Best and worst set performance

This captures **loom-article compatibility** — some looms are mechanically better suited to certain constructions. If loom 315 has run article 9851-SS-HS eight times and averaged 28 pts every time, that is a strong signal regardless of current loom health.

If this loom has never run this article, returns a flag: "no article history available" — the planning LLM noted this, the prediction proceeds with reduced confidence.

Always called alongside Tool 2.

---

**Tool 4 — `predict_quality`**

Runs the trained XGBoost regression model. Input combines:
- Set configuration (from Tool 1)
- Loom health rolling averages (from Tool 2)
- Article-loom history summary (from Tool 3)

Output: predicted weaving points per 100m, predicted grade (A/B), top 3 contributing factors via SHAP values, prediction confidence level.

Always called after Tools 1–3.

---

**Tool 5 — `get_defect_history`**

Queries `DETAIL`, `DTL`, `DEFECT_SETUP` for the most frequent weaving defects produced by this loom across its last N set runs. Filtered to `PS = 'WEAVING'` only. Returns top 5 defect codes with frequency and average points contribution.

**Called conditionally:** Grade B predicted only.

---

**Tool 6 — `get_alternative_looms`**

Finds the 3 healthiest available looms that have successfully run this article before. Ranked by: lowest average weaving points on this article + highest recent efficiency + lowest average warp breaks.

Importantly, this tool queries **article-loom history** not just loom health — it finds looms that are both currently healthy AND have a proven track record with this specific article.

**Called conditionally:** Grade B predicted only.

---

**Tool 7 — `query_rag_knowledge`**

Queries the RAG knowledge base using the top risk factors from SHAP output and the defect codes from Tool 5. Retrieves relevant domain context: what causes these risk factors mechanically, what corrective actions apply, what the defect codes mean physically.

**Called conditionally:** Grade B predicted only.

---

### 5.4 Response Generation Node — LLM 2

After all tools have run, a second LLM call synthesizes everything into the final response.

**Input:** Set config + loom history summary + article-loom history + prediction result + defect history (if fetched) + alternatives (if fetched) + RAG context (if fetched)

**Output:** 3–5 sentence natural language explanation. Plain language. Actionable. Ends with a clear recommendation: proceed, or switch to a specific alternative loom.

**Model:** Claude via Anthropic API

---

## 6. RAG Layer — Knowledge Base

### What the RAG Stores

Expert weaving domain knowledge that connects INZ signals to mechanical causes to corrective actions. Three document types:

**Type 1 — Defect Cause Sheets (16 documents)**
One per weaving defect code. Content: defect name, visual description, primary loom-side cause, which INZ signals correlate with it, corrective action before set starts.

**Type 2 — Loom Condition Guides**
How to interpret INZ patterns mechanically:
- "High WPC with low beam balance = beam tension irregularity"
- "Frequent LNG2 stops with RPM deviation = main motor issue"
- "High OS stops + low efficiency = operator-related pattern"
- "Looms running 24/7 — any stop event is a genuine signal, not routine"

**Type 3 — Article Compatibility Notes** *(built over time)*
Known loom-article relationships: which constructions require specific loom settings, which articles are sensitive to RPM deviation, which articles amplify warp break risk.

### RAG Pipeline

```
Expert knowledge documents
          ↓
    Text chunking
          ↓
    BGE-M3 embeddings (existing Fab AI)
          ↓
    Oracle 23AI HNSW vector index (existing Fab AI)
          ↓
    At query time:
    Query = SHAP top factors + defect codes from history
          ↓
    Retrieve top 3 relevant chunks
          ↓
    Pass to LLM 2 as context
```

No new infrastructure. BGE-M3 and Oracle 23AI vector store already running in Fab AI. This is a new document collection within the same store.

### RAG Impact on Response Quality

**Without RAG:**
> "Loom 315 predicted Grade B. High warp breaks and low efficiency are main factors."

**With RAG:**
> "Loom 315 is predicted to produce Grade B fabric (28.4 pts/100m) for article 9851-SS-HS. Elevated warp breaks averaging 18 per set combined with 87.2% efficiency are the primary signals — this pattern is mechanically associated with warp tension irregularity and is a known cause of broken end defects in this article construction. Recommend switching to loom 330, which has run 9851-SS-HS six times averaging 14 pts/100m and is currently healthy."

---

## 7. ML Model — XGBoost Regressor

### Task
Regression. Predict `weaving_pts_per_100m` (continuous). Secondary: classify Grade A or B.

### Training Data

**Correct join:**
```sql
RPT_DAILY_LOOM_SUMMARY.SETNO  = DETAIL.LOT_NO
RPT_DAILY_LOOM_SUMMARY.LOOMID = DETAIL.LOOM_NO
```

**Aggregation:** All INZ rows for a given SETNO + LOOMID are aggregated (SUM for counts/durations, AVG for rates). All inspection rows for the same SETNO + LOOM_NO are aggregated into total weaving points and normalized per 100 meters.

**One training row = one complete set run on one loom.**

| Property | Detail |
|---|---|
| Scope | 112 looms, past 5 months |
| Tables | RPT_DAILY_LOOM_SUMMARY + DETAIL + DTL + DEFECT_SETUP |
| Join key | SETNO = LOT_NO, LOOMID = LOOM_NO |
| Target filter | PS = 'WEAVING' only |
| Row estimate | ~50,000–90,000 after join |

### Feature Categories

| Category | Features | Source |
|---|---|---|
| Set configuration | picks_per_inch, total_ends, beam_length, contraction | INZ (auto-fetched) |
| Article identity | quality_code (encoded) | INZ |
| Loom health (per set) | avg_eff, avg_rpm, total_warp_breaks, total_weft_breaks | INZ aggregated |
| Stop type totals | wpc, wfc, ln_count, os_count, po_count | INZ aggregated |
| Long stop categories | lng1–lng7 count and duration | INZ aggregated |
| Derived | rpm_deviation, eff_deviation | Computed |
| Article-loom history | historical avg pts for this loom + article pair | Joined query |

### Evaluation Targets
- MAE < 3 points/100m = excellent
- MAE < 5 points/100m = acceptable for production use
- Grade A/B classification accuracy > 85%
- R² > 0.70

### Split Strategy
**Time-based only.** Sort by set completion date. 70% train (oldest sets) → 15% validation → 15% test (newest sets). Never random split — data is temporal and leakage would produce falsely optimistic results.

### Explainability
SHAP values extracted per prediction. Top 3 contributing features passed directly to the RAG query and to LLM 2 for response generation. This makes the explanation meaningful and specific, not generic.

### Retraining
Monthly. New inspection results automatically extend the training set. Only deploy new model if MAE is not worse than current by more than 5%.

---

## 8. Data Architecture

### Oracle Tables Used

| Table | Role |
|---|---|
| `RPT_DAILY_LOOM_SUMMARY` | INZ loom data per day per set — features (X side) |
| `DETAIL` | Inspection roll results — target (Y side) |
| `DTL` | Defect line items per roll |
| `DEFECT_SETUP` | Defect master — process stage filter (PS = 'WEAVING') |
| `LOOM_CONVERT` | Maps old loom numbers to new (for future historical expansion) |
| `RPT_LOOM_WISE_DEF` | Pre-built loom-wise defect summary |

### Key Data Rules

1. **Join key:** `SETNO = LOT_NO` AND `LOOMID = LOOM_NO` — never date-based
2. **Target filter:** `PS = 'WEAVING'` only — YARN, DYE/SIZE, OTHER excluded
3. **Aggregation unit:** Per set per loom (SUM counts, AVG rates across all days)
4. **SRNO > 1:** Beam change mid-set — aggregate all SRNO rows, do not drop
5. **Negative durations:** Cap at 0 (data entry errors in OSMND, POD)
6. **24/7 operation:** Every stop in INZ is a genuine signal — no filtering of "routine" stops
7. **Article mapping:** QLTYCODE is available in INZ via SETNO + LOOMID — no separate input needed

### Confirmed Training Looms — 112 Total

**Section 1 (looms 301–357):**
301, 302, 303, 304, 305, 306, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317, 318, 319, 320, 321, 322, 323, 324, 325, 326, 327, 328, 329, 330, 331, 332, 333, 334, 335, 336, 337, 338, 339, 340, 341, 342, 343, 344, 345, 346, 347, 348, 349, 350, 351, 352, 353, 354, 355, 356, 357

**Section 2 (looms 601–655):**
601, 602, 603, 604, 605, 606, 607, 608, 609, 610, 611, 612, 613, 614, 615, 616, 617, 618, 619, 620, 621, 622, 623, 624, 625, 626, 627, 628, 629, 630, 631, 632, 633, 634, 635, 636, 637, 638, 639, 640, 641, 642, 643, 644, 645, 646, 647, 648, 649, 650, 651, 652, 653, 654, 655

---

## 9. Key SQL Queries

### Query 1 — Inspection Y Side (Aggregated per Set per Loom)
```sql
SELECT
    D.LOOM_NO,
    D.LOT_NO                              AS SET_NO,
    COUNT(DISTINCT D.ROLL_NO)             AS total_rolls,
    SUM(D.MTR)                            AS total_meters,
    SUM(CASE WHEN A.PS = 'WEAVING'
             THEN B.POINTS ELSE 0 END)    AS weaving_points_raw,
    ROUND(
        SUM(CASE WHEN A.PS = 'WEAVING'
                 THEN B.POINTS ELSE 0 END)
        / NULLIF(SUM(D.MTR), 0) * 100, 4
    )                                     AS weaving_pts_per_100m,
    CASE
        WHEN ROUND(
            SUM(CASE WHEN A.PS = 'WEAVING'
                     THEN B.POINTS ELSE 0 END)
            / NULLIF(SUM(D.MTR), 0) * 100, 4) > 20
        THEN 'B' ELSE 'A'
    END                                   AS weaving_grade
FROM DETAIL D
JOIN DTL B          ON D.DTR_CODE  = B.DTR_CODE
JOIN DEFECT_SETUP A ON A.DEF_CODE  = B.DEF_CODE
WHERE D.TR_DATE >= ADD_MONTHS(SYSDATE, -5)
GROUP BY D.LOOM_NO, D.LOT_NO
ORDER BY D.LOOM_NO, D.LOT_NO;
```

### Query 2 — INZ X Side (Aggregated per Set per Loom)
```sql
SELECT
    TO_CHAR(LOOMID)         AS LOOM_NO,
    SETNO                   AS SET_NO,
    MAX(QLTYCODE)           AS article_no,
    MAX(BEAMNO)             AS beam_no,
    -- Set duration
    MIN(DATE_OF_REPORT)     AS set_start_date,
    MAX(DATE_OF_REPORT)     AS set_end_date,
    COUNT(DISTINCT DATE_OF_REPORT) AS days_running,
    -- Performance (averaged across days)
    AVG(AVGEFF)             AS avg_eff,
    MAX(STDEFF) - AVG(AVGEFF) AS eff_deviation,
    AVG(AVGRPM)             AS avg_rpm,
    MAX(STDRPM) - AVG(AVGRPM) AS rpm_deviation,
    SUM(RUNTIME)            AS total_runtime,
    -- Warp breaks
    SUM(WPC)                AS warp_break_count,
    SUM(WPD)                AS warp_break_duration,
    SUM(WPMND)              AS warp_mending,
    -- Weft breaks
    SUM(WFC)                AS weft_break_count,
    SUM(WFD)                AS weft_break_duration,
    SUM(WFMND)              AS weft_mending,
    -- Stop types
    SUM(LNC)                AS ln_count,
    SUM(LND)                AS ln_duration,
    SUM(OSC)                AS os_count,
    SUM(GREATEST(OSD, 0))   AS os_duration,
    SUM(POC)                AS po_count,
    SUM(GREATEST(POD, 0))   AS po_duration,
    -- Long stop categories 1-7
    SUM(LNG1C) AS lng1_count,  SUM(LNG1D) AS lng1_duration,
    SUM(LNG2C) AS lng2_count,  SUM(LNG2D) AS lng2_duration,
    SUM(LNG3C) AS lng3_count,  SUM(LNG3D) AS lng3_duration,
    SUM(LNG4C) AS lng4_count,  SUM(LNG4D) AS lng4_duration,
    SUM(LNG5C) AS lng5_count,  SUM(LNG5D) AS lng5_duration,
    SUM(LNG6C) AS lng6_count,  SUM(LNG6D) AS lng6_duration,
    SUM(LNG7C) AS lng7_count,  SUM(LNG7D) AS lng7_duration,
    -- Configuration (static per set)
    MAX(PICKS_PER_INCH)     AS picks_per_inch,
    MAX(BEAMLENGTH)         AS beam_length,
    MAX(TOTALENDS)          AS total_ends,
    MAX(CONTRACTION)        AS contraction
FROM RPT_DAILY_LOOM_SUMMARY
WHERE DATE_OF_REPORT >= ADD_MONTHS(SYSDATE, -5)
GROUP BY TO_CHAR(LOOMID), SETNO
ORDER BY LOOM_NO, SET_NO;
```

### Query 3 — Full Training Join
```sql
WITH inspection_y AS (
    -- Query 1 above
),
inz_x AS (
    -- Query 2 above
),
article_loom_history AS (
    -- Historical average points per loom per article
    -- (used as a feature capturing loom-article compatibility)
    SELECT
        x.LOOM_NO,
        x.article_no,
        COUNT(*)                        AS times_run,
        AVG(y.weaving_pts_per_100m)     AS hist_avg_pts,
        MIN(y.weaving_pts_per_100m)     AS hist_best_pts,
        MAX(y.weaving_pts_per_100m)     AS hist_worst_pts,
        SUM(CASE WHEN y.weaving_grade = 'B'
                 THEN 1 ELSE 0 END)
        / COUNT(*)                      AS pct_grade_b
    FROM inz_x x
    JOIN inspection_y y
        ON x.LOOM_NO = TO_CHAR(y.LOOM_NO)
       AND x.SET_NO  = y.SET_NO
    GROUP BY x.LOOM_NO, x.article_no
)
SELECT
    y.LOOM_NO,
    y.SET_NO,
    y.total_rolls,
    y.total_meters,
    -- Targets
    y.weaving_pts_per_100m,
    y.weaving_grade,
    -- INZ features
    x.article_no,
    x.avg_eff,          x.eff_deviation,
    x.avg_rpm,          x.rpm_deviation,
    x.total_runtime,    x.days_running,
    x.warp_break_count, x.warp_break_duration, x.warp_mending,
    x.weft_break_count, x.weft_break_duration, x.weft_mending,
    x.ln_count,         x.ln_duration,
    x.os_count,         x.os_duration,
    x.po_count,         x.po_duration,
    x.lng1_count, x.lng1_duration,
    x.lng2_count, x.lng2_duration,
    x.lng3_count, x.lng3_duration,
    x.lng4_count, x.lng4_duration,
    x.lng5_count, x.lng5_duration,
    x.lng6_count, x.lng6_duration,
    x.lng7_count, x.lng7_duration,
    x.picks_per_inch,
    x.beam_length,
    x.total_ends,
    x.contraction,
    -- Article-loom history features
    COALESCE(h.times_run,        0)    AS article_loom_times_run,
    COALESCE(h.hist_avg_pts,     -1)   AS article_loom_hist_avg_pts,
    COALESCE(h.pct_grade_b,      -1)   AS article_loom_pct_grade_b
FROM inspection_y  y
JOIN inz_x         x ON  TO_CHAR(x.LOOM_NO) = TO_CHAR(y.LOOM_NO)
                     AND  x.SET_NO           = y.SET_NO
LEFT JOIN article_loom_history h
                     ON  h.LOOM_NO           = TO_CHAR(y.LOOM_NO)
                     AND h.article_no        = x.article_no
ORDER BY y.LOOM_NO, y.SET_NO;
```

> **Note:** Article-loom history uses a LEFT JOIN because a loom may be running an article for the first time. The COALESCE(-1) flags "no history" explicitly so the model can learn this as a distinct state, not as a zero.

---

## 10. Agent Decision Logic

```
Form submitted (LOOM_NO + SET_NO)
        │
        ▼
LLM 1 — Plan
        │
        ├── SET_NO exists in Oracle?
        │     No → return error: "Set not found"
        │
        ├── LOOM_NO in confirmed 112-loom scope?
        │     No → return error: "Loom not in prediction scope"
        │
        └── All valid → generate execution plan, note any flags
               (e.g. no prior article history, unusual config values)
        │
        ▼
Tool 1: fetch_set_config(set_no, loom_no)
        │
        ▼
Tool 2: get_loom_history(loom_no)
        │
        ├── Sufficient history (≥ 3 prior sets)?
        │     No → flag low confidence in state
        │     Yes → proceed normally
        │
        ▼
Tool 3: get_article_loom_history(loom_no, article_no)
        │
        ├── Has run this article before?
        │     No → flag "first time on this article" in state
        │     Yes → return historical performance stats
        │
        ▼
Tool 4: predict_quality(config + loom_history + article_history)
        │
        ├── Grade A predicted (pts ≤ 20)?
        │     Yes → skip Tools 5, 6, 7
        │           go to LLM 2 with green result
        │
        ├── Grade B predicted (pts > 20)?
        │     Yes → continue to Tools 5, 6, 7
        │
        ▼
Tool 5: get_defect_history(loom_no)        ← Grade B only
        │
        ▼
Tool 6: get_alternative_looms(             ← Grade B only
          loom_no, article_no
        )
        │
        ▼
Tool 7: query_rag_knowledge(               ← Grade B only
          top_shap_factors,
          defect_codes
        )
        │
        ▼
LLM 2 — Generate response
        │
        ▼
Return structured JSON to frontend
```

---

## 11. Output Schema (API Response)

```json
{
  "loom_no": 315,
  "set_no": "036232",
  "config": {
    "article_no": "9851-SS-HS",
    "beam_no": "P-554",
    "picks_per_inch": 98,
    "total_ends": 3200,
    "beam_length": 110.0,
    "contraction": 12.5
  },
  "loom_history": {
    "sets_analyzed": 7,
    "avg_efficiency": 87.2,
    "avg_warp_breaks_per_set": 18,
    "avg_weft_breaks_per_set": 4
  },
  "article_loom_history": {
    "times_run": 6,
    "historical_avg_pts": 26.1,
    "pct_grade_b": 0.67,
    "note": "This loom has historically struggled with this article"
  },
  "prediction": {
    "weaving_pts_per_100m": 28.4,
    "grade": "B",
    "status": "warning",
    "confidence": "high",
    "top_risk_factors": [
      "warp_break_count: avg 18/set (expected < 8)",
      "article_loom_hist_avg_pts: 26.1 (above threshold)",
      "avg_efficiency: 87.2% (expected > 90%)"
    ]
  },
  "defect_history": [
    {"def_code": "00300001", "name": "Broken End",    "frequency": 42},
    {"def_code": "00300006", "name": "Starting Mark", "frequency": 31}
  ],
  "alternatives": [
    {"loom_no": 330, "avg_eff": 95.1, "article_hist_avg_pts": 14.2, "times_run_article": 9},
    {"loom_no": 341, "avg_eff": 94.8, "article_hist_avg_pts": 16.7, "times_run_article": 5}
  ],
  "explanation": "Loom 315 is predicted to produce Grade B fabric for article 9851-SS-HS (28.4 pts/100m, threshold 20). This loom has run this article 6 times before and averaged 26.1 pts — a consistent pattern suggesting poor compatibility with this construction. Elevated warp breaks and 87.2% efficiency compound the risk, historically producing broken end defects caused by warp tension irregularity. Recommend allocating to loom 330 instead, which has run this article 9 times averaging 14.2 pts/100m and is currently the healthiest available option."
}
```

---

## 12. Technology Stack

| Layer | Technology | Status |
|---|---|---|
| Database | Oracle (cx_Oracle thick mode) | Existing |
| Agent framework | LangGraph | Existing (Fab AI) |
| LLM | Claude via Anthropic API | Existing (Fab AI) |
| Embeddings | BGE-M3 | Existing (Fab AI) |
| Vector store | Oracle 23AI HNSW | Existing (Fab AI) |
| ML model | XGBoost + SHAP | New — to build |
| API | FastAPI | Existing (Fab AI) |
| Frontend | React Native Expo / APEX | Existing (Fab AI) |

**Nothing new to install.** All infrastructure is reused from Fab AI. New components to build: trained XGBoost model, RAG document collection, LangGraph agent graph for this workflow.

---

## 13. RAG Knowledge Base — Build Plan

### Document Priority

**Priority 1 — Defect cause sheets (16 documents)**
Source: weaving expert interview. One document per weaving defect code covering: defect name, visual description, primary loom-side cause, INZ signals that predict it, corrective action before set starts.

**Priority 2 — LNG1–LNG7 stop category mapping**
What each long stop category means mechanically. Critical for model explainability. Source: INZ documentation + weaving expert.

**Priority 3 — Loom condition interpretation guide**
How to interpret INZ patterns: what high warp breaks mean, what RPM deviation indicates, what each stop combination suggests. Include note that all stops are genuine signals (looms run 24/7).

**Priority 4 — Article compatibility notes** *(built over time)*
Which articles are sensitive to which loom conditions. Which constructions amplify warp break risk. Built from accumulated prediction history and expert input.

### Expert Interview Questions (for RAG content population)
1. For each of the 16 weaving defects — primary loom cause and corrective action before set starts?
2. What does each LNG1–LNG7 stop category correspond to mechanically?
3. If warp breaks are high on a loom, what are the first three things to check before loading a new set?
4. Does switching a beam fix a defect or does the defect travel with the beam to the new loom?
5. Are there specific article constructions known to be more sensitive to loom condition?
6. Which combination of INZ signals is the strongest early warning of Grade B production?

---

## 14. Build Sequence for Antigravity

### Phase 1 — Data & Model (Weeks 1–3)
1. Run training dataset SQL (Query 3) against Oracle
2. Validate join: confirm SETNO = LOT_NO produces meaningful rows
3. Clean data (cap negatives, handle SRNO > 1, drop insufficient-history rows)
4. Encode QLTYCODE as categorical feature
5. Time-based split by set completion date (70/15/15)
6. Train XGBoost model, evaluate MAE and R²
7. Validate SHAP feature importance makes domain sense
8. Save model with joblib

### Phase 2 — RAG Knowledge Base (Week 2, parallel)
1. Interview weaving expert — capture priority question answers
2. Create 16 defect cause documents + LNG mapping + condition guide
3. Chunk, embed (BGE-M3), index into Oracle vector store
4. Test retrieval with sample SHAP-derived queries

### Phase 3 — Agent & Tools (Weeks 3–4)
1. Build 6 tool functions (Oracle queries + ML model call)
2. Build LangGraph graph (planning → tools → response)
3. Write system prompts for Planning LLM and Response LLM
4. Wire RAG retrieval into Tool 7
5. Test full agent flow end to end with real Oracle data

### Phase 4 — API & Frontend (Weeks 4–5)
1. Add FastAPI endpoint on existing Fab AI server
2. Build planning form (LOOM_NO dropdown + SET_NO input)
3. Auto-fetch config from Oracle on form submission
4. Display structured response: grade, explanation, alternatives
5. End-to-end integration test

### Phase 5 — Monitoring & Retrain (Ongoing)
1. Log every prediction with actual inspection outcome
2. Monthly model retrain on expanded dataset
3. Track MAE over time — alert on drift
4. Expand RAG as new defect-cause knowledge is captured

---

## 15. Open Items Before Development Starts

| Item | Owner | Priority |
|---|---|---|
| Confirm LNG1–LNG7 stop category names with weaving expert | Adeel | High |
| Collect 16 defect cause sheets from weaving expert (RAG seed) | Adeel | High |
| Validate SETNO = LOT_NO join produces expected row counts | Adeel / Antigravity | High |
| Confirm Oracle 23AI vector store accessible from new agent | Antigravity | High |
| Decide: APEX form or React Native screen for planning UI | Both | Medium |
| Confirm article list query for form dropdown population | Adeel | Medium |
| Define N for "last N sets" in loom history tool | Both | Medium |
| Confirm monthly retrain ownership and trigger mechanism | Both | Low |

---

## 16. CrewAI Agentic Integration (Version 4.0)

### 16.1 Agentic Orchestration Design
We transitioned the core detailed diagnostics engine from a sequential state graph to an autonomous, collaborative team of role-playing agents using the **CrewAI** framework. This models the workflow as a cooperative team of experts working on the loom allocation challenge.

### 16.2 Agent Team Definitions
The crew is composed of four specialized agents, each having a distinct backstory, goals, and set of tools:

1. **Weaving Production Data Analyst:**
   * **Role:** Retrieve set specifications, historical averages, and article compatibility.
   * **Tools:** `Fetch Set Configuration`, `Get Loom Health History`, `Get Article Compatibility`.
2. **Quality Predictive Engineer:**
   * **Role:** Run the XGBoost prediction model on the gathered metrics to output the expected defective roll rate and classify the grade.
   * **Tools:** `Predict Defect Rate & Classify Grade`.
3. **Weaving Troubleshooting Specialist:**
   * **Role:** Search defect histories, query alternative looms, and retrieve corrective guidelines from the RAG vector store.
   * **Tools:** `Get Weaving Defect History`, `Get Alternative Looms`, `Query RAG Knowledge Sheets`.
4. **Shift Production Supervisor:**
   * **Role:** Synthesize all technical agent logs and model outputs into clear, supervisor-level floor guidelines.
   * **Tools:** None (uses LLM natural language capabilities).

### 16.3 Task Structure & Execution
The workflow is divided into four sequential tasks:
1. **Task 1 (Gather):** Data Analyst retrieves the planned set specs and loom history.
2. **Task 2 (Predict):** ML Engineer receives the data and runs the XGBoost predictive model to evaluate the defect risk.
3. **Task 3 (Troubleshoot):** Troubleshooter runs conditionally if Grade B is predicted, fetching RAG sheets and suggesting alternative looms.
4. **Task 4 (Synthesize):** Supervisor combines all reports into a supervisors-friendly shift brief.

### 16.4 Fallback Execution Engine
To ensure high system reliability and zero offline downtime, we implemented a dual routing framework in [backend/agent.py](file:///c:/Adeel/AiWeave/backend/agent.py):
* **CrewAI Execution:** If `GROQ_API_KEY` is present in `.env`, the system automatically imports `agent_crew` and routes the allocation run to the CrewAI team using Groq's `llama-3.3-70b-specdec` model.
* **Simulator Fallback:** If `GROQ_API_KEY` is absent or the import fails (e.g. dependencies are not installed in the container), the system falls back to the local state-graph simulator, guaranteeing that predictions and UI dashboard cards render successfully under all conditions.

---

*Document prepared by: Muhammad Adeel Shah (AI Engineer, SM Denim)*
*Last updated: June 2026*
*Version: 4.0 — CrewAI Role-Playing Agent Team & Groq Integration*
*Handoff to: Antigravity Development Team*

