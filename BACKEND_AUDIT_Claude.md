# FVP_IB_Cognee_Backend — Audit & Fix Report

_Author: Claude Code · Date: 2026-07-10 · Scope: the local Python AI service at
`http://127.0.0.1:8000` that backs the C# strategy's AI approval gate (Cognee knowledge-graph +
LiteLLM router → Gemini). Method: read `main.py`, `llm_service.py`, `queue_manager.py`, `.env`,
`router_config.yaml`; traced the `/analyze` response contract against the C# consumer. Python
compiles clean after the fix; I could not run the live LLM/Cognee stack here, so the test steps
at the end are how you confirm end-to-end._

---

## 1. What this service is

| Endpoint | Purpose | Returns |
|----------|---------|---------|
| `POST /analyze` | Pre-trade gate. Queries the graph for similar historical setups, asks the LLM for a confidence score, and queues the payload for background ingestion. | `confidence_score` (or `win_probability` on error) |
| `POST /memory` | Post-trade. Persists the outcome payload to disk and queues it for cognification into the graph. | `status` |

**Flow:** C# strategy → `/analyze` → `cognee.search` (15s timeout) → if hits, LLM eval via
`antigravity-router` (LiteLLM → Gemini) → returns a 0–100 confidence. The C# side vetoes the
trade when the score `< 40`. A background worker (`queue_manager.py`) ingests payloads into the
graph, paced to ~1/minute for RPM safety.

**Key dependency chain:** `/analyze` → LiteLLM proxy (`127.0.0.1:4000`) → Gemini. If any link in
that chain is down, the value `/analyze` returns is what decides whether real money trades.

---

## 2. `/analyze` response contract vs. the (hardened) C# gate

| Backend situation | Response body | `error_flag` | C# result now |
|-------------------|---------------|--------------|---------------|
| Real AI score returned | `confidence_score: "NN"` | – | uses NN |
| Cold start — no history in graph | `confidence_score: "50"` | – | **trades** (intended) |
| Cognee search timeout (>15s) | `win_probability: "50"` | ✅ | **veto** |
| Cognee search error (exception) | `win_probability: "50"` | ✅ | **veto** |
| Top-level exception (`main.py`) | `win_probability: "50"` | ✅ | **veto** |
| **LLM / router eval failure** | `confidence_score: "50"` | **✗ (was missing)** | was **TRADE** → now **veto** |

The C# side (post-fix) vetoes on `error_flag == true` OR `score < 40`, and treats a genuinely
unreachable service (connection refused / HTTP error / its own timeout) as a veto sentinel. The
one hole was the last row.

---

## 3. 🔴 B1 — LLM failure faked a tradeable "50" (FIXED)

**File:** `llm_service.py`, the `except Exception as llm_err:` block around the LLM call.

**Before:** when the LiteLLM router / Gemini call failed (proxy down, keys exhausted, timeout,
malformed JSON) the handler set `confidence_score = "50"` and fell through to the **success**
return — `{"status":"success","confidence_score":"50", ...}` with **no `error_flag`**.

**Impact:** a total AI/LLM outage was indistinguishable from a real neutral score. The C# gate
saw `50 ≥ 40` and **placed the trade**. This is the same fail-open class as C1 on the C# side,
one layer down — and it would have silently defeated the C# C1 fix. The AI "approval" was a
no-op precisely when the AI was broken.

**After (applied):** the branch now returns a distinct fail-closed response and still queues the
payload for background graph ingestion:

```python
except Exception as llm_err:
    print(f"[!] LLM Evaluation Failed (Timeout or Parsing Error): {str(llm_err)}")
    print("-> [SAFETY] LLM/router failure. Returning fail-closed error_flag (NOT a tradeable cold-start 50).")

    # Still queue the payload so the graph ingests it in the background.
    filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
    with open(filename, "w") as f:
        json.dump({"payload": payload, "auto_cognify": True}, f)
    await payload_queue.put(filename)

    return {
        "status": "error",
        "win_probability": "50",
        "historical_win_rate": "N/A",
        "narrative": f"LLM Evaluation Failure: {str(llm_err)}",
        "error_flag": True
    }
```

**Why this is correct:** a genuine LLM failure now carries `error_flag: True` → the C# strategy
vetoes (fail-closed). A **cold start** (empty graph, no history yet) deliberately keeps
`confidence_score: "50"` with **no** `error_flag`, so it still trades on pure math. The two cases
are now distinguishable, which they were not before.

---

## 4. 🟢 B2 — Live API keys in plaintext `.env` (YOUR ACTION)

`.env` contains **real** provider keys in plaintext: `GROQ_API_KEY`, `GEMINI_API_KEY`,
`DEEPSEEK_API_KEY` (plus commented-out alternate Gemini keys).

- ✅ `.env` **is** gitignored and **not** tracked in git (verified with `git ls-files`).
- ⚠️ The keys still sit readable on disk and have been surfaced during this review.

**Recommended:** rotate the Groq, Gemini, and DeepSeek keys; delete the commented-out alternates
rather than leaving them in the file; prefer OS-user environment variables or a secrets manager
over an on-disk `.env`. (No code change made here — this is an operational action.)

---

## 5. 🟡 B3 — Minor / informational (no change made)

- **Field-name inconsistency:** success returns `confidence_score`; error paths return
  `win_probability`. The C# consumer reads both and `error_flag` short-circuits, so it works —
  but unifying on one field name would remove a future foot-gun.
- **No router fallbacks:** `router_config.yaml` has every fallback model commented out, so any
  `antigravity-router` (Gemini) failure = full eval failure. Post-B1 that correctly **vetoes**
  rather than trading blind. Uncomment a fallback model if you'd prefer resilience over a veto.
- **Cold-start = trade** is a deliberate design choice: until the graph accumulates history,
  every setup passes the gate on pure math. Fine if intended — just be aware the AI filter is
  inert early in a symbol's life.
- **Search timeout path** already fails closed correctly (`error_flag: True`) and re-queues the
  payload — no change needed.

---

## 6. Test checklist (backend)

1. **B1 — LLM down, backend up:** start the Cognee engine but stop the LiteLLM proxy (or use a
   bad key). Hit `/analyze` with a test payload → response must contain `"error_flag": true`.
   In the strategy, that setup should **veto**, not trade.
2. **Cold start still trades:** clear the brain (`4_CLEAR_BRAIN.bat`) and hit `/analyze` → expect
   `confidence_score:"50"` with **no** `error_flag` → strategy trades on pure math.
3. **Happy path:** with proxy + graph healthy and history present, `/analyze` returns a real
   `confidence_score` and the narrative reflects the graph facts.
4. **Backend fully stopped:** the C# side (its own HTTP exception → `-1` sentinel) vetoes; verify
   the `[SAFETY] … fail-closed` log appears in the strategy.
5. **Key rotation:** after rotating keys in `.env`, re-run steps 1–3 to confirm the new keys work.

---

## 7. Files changed
- `FVP_IB_Cognee_Backend/llm_service.py` — B1 fail-closed `error_flag` on LLM/router failure.

_Nothing else in the backend was modified. B2 (key rotation) and B3 (field naming, router
fallbacks) are recommendations left to you. This pairs with `COMPLETE_FIX_REPORT_Claude.md` in the
parent folder, which covers the C# strategy fixes (C1–C3, H-series, M-series) and how C1 now fails
closed end-to-end across both services._
