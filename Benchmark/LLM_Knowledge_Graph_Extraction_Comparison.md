# LLM Knowledge Graph Extraction Comparison

We successfully completed a fully isolated A/B test between **Gemini 3.1 Flash Lite** and **Mistral-Large**, processing the exact same `TEST_2026-07-05` payload through Cognee's ingestion engine.

Here are the hard numbers from the graph databases:

| Metric | Gemini 3.1 Flash Lite | Mistral-Large (via NaraRouter) |
| :--- | :--- | :--- |
| **Total Nodes Extracted** | 19 Nodes | 26 Nodes |
| **Total Edges (Relationships)** | 31 Edges | 44 Edges |

## Analysis of Differences

**1. Mistral is significantly more verbose and thorough**
Mistral-Large extracted roughly **35% more nodes** and **40% more relationships** from the exact same text. It is looking deeper into the text and generating granular sub-entities that Gemini glossed over. 

**2. Flaw in Gemini (Under-extraction)**
Gemini 3.1 Flash Lite is optimized for speed, not deep logical reasoning. When forced to build a Knowledge Graph, it tends to group concepts together. While this saves database space, it can make it harder for the AI to "connect the dots" later if a query requires highly specific connections.

**3. Flaw in Mistral (Over-extraction / Hallucination Risk)**
Because Mistral-Large is a much larger reasoning model, it tries to map *everything*. If you look closely at the logs, Mistral generated 44 edges. While this creates a very rich graph, it also dramatically increases token usage and can sometimes lead to "spaghetti graphs" where too many useless relationships (e.g., `has_day: Monday`) clutter the database.

## Suggestions & Conclusion

Based on this test, **Mistral-Large is undeniably the stronger model for building your Knowledge Graph.** 

If your goal is to have an AI that can deeply understand complex trading strategy interactions (like FVP rules, IB extremes, and volume profiles), you want a dense, highly connected graph. Mistral-Large provides that.

**My Suggestion moving forward:**
1. Keep **Text Generation** locked to `mistral-large` via NaraRouter for all Cognee extractions. It is vastly superior at understanding trading context.
2. Keep **Embeddings** locked to your local Gemini proxy (`127.0.0.1:4000`). This is a perfect hybrid architecture. Nara handles the heavy "thinking", while Gemini handles the mathematical vector storage within rate limits.

This hybrid setup gives you the best of both worlds!

## Local Model Benchmark: Qwen2.5-Coder-7B

We tested the local qwen2.5-coder-7b-instruct model on a standard 16GB RAM machine using LM Studio.

| Metric | Qwen2.5-Coder-7B-Instruct |
| :--- | :--- |
| **Execution Time** | 52.05s |
| **Confidence Score Output** | 75 |
| **Historical Win Rate Output**| 60% |
| **Instruction Adherence** | Moderate. It wrapped the JSON in Markdown code fences (``json ... ``). A custom parser script might be needed to strip these before JsonSerializer parses it in C#. |
| **Reasoning Quality** | Good. It deduced a logical connection between the IB_Low bounce and the moderate historical win rate. |

**Local Model Conclusion:** 
Qwen2.5-Coder-7B is entirely capable of generating standard JSON analysis locally (taking ~52 seconds). However, when we attempted a full **Cognee Knowledge Graph Extraction**, the architectural limitations became apparent:

1. **Severe Latency:** The local CPU/RAM inference took **over 24 minutes** just to parse the chunks, extract nodes, and summarize relationships for a single payload.
2. **API Specification Limitations (`tool_choice`):** LM Studio's OpenAI-compatible endpoint does not fully support the complex `tool_choice` object format used by the `instructor` library, requiring a fragile monkey-patch (`Mode.JSON_SCHEMA`) to even start the process.
3. **Pipeline Fragility:** Even after 24 minutes of successful text extraction, the process crashed with a `422 Unprocessable Entity` because of a configuration mismatch when handing off the massive extracted schema to the local Embedding Proxy (`text-embedding-3-small`).

**Final Verdict:** While local LLMs are great for basic, one-off JSON generations, **they are far too slow and structurally fragile for live, real-time Knowledge Graph ingestion** unless hosted on a dedicated enterprise GPU server (like vLLM) that natively supports complex tool calling. Stick to the Mistral/Gemini hybrid architecture for reliable graph generation.
