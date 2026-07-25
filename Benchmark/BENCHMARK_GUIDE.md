# Running the Offline Benchmark (Local LLM + Proxy)

If you ever need to reproduce the Knowledge Graph extraction benchmark using a local model (like `qwen2.5`) and your Litellm proxy (for Gemini embeddings), follow these exact steps to avoid API Key or proxy crashes!

## 1. Ensure the Proxy Has Valid Keys
If the `.env` file does not contain a valid `GEMINI_API_KEY`, the local proxy running on port `4000` will crash when asked to perform Embeddings.
- Open `FVP_IB_Cognee_Backend\.env`
- Ensure `GEMINI_API_KEY` is set to your actual key (e.g. `AQ.Ab8RN6...`).

## 2. Start the Servers
- Run the `0_STOP_ALL_SERVERS.bat` script to clear any lingering ghost Python processes.
- Run `1_START_ALL_SERVERS.bat` to spin up the Litellm proxy router and the Cognee backend.
- Ensure your local LM Studio instance is running and serving on port `1234`.

## 3. Run the Benchmark Script
The benchmark script is isolated to prevent polluting your live trading database. It will write temporary graph data to `.benchmark_data` and `.benchmark_system`.

- Open a terminal in the `FVP_IB_Cognee_Backend` folder.
- Activate your virtual environment: `.venv\Scripts\activate`
- Run the extraction script: `python Benchmark\benchmark_graph_extraction.py`

## 4. Troubleshooting
- **API_KEY_INVALID:** This means the Litellm proxy at `:4000` does not have a valid Gemini API key in the `.env` file. You must add it and restart the proxy (Step 2).
- **ModuleNotFoundError:** You forgot to activate the `.venv` virtual environment before running the python script.
- **Unexpected Endpoint (GET /):** If you see this in LM Studio, it is completely harmless. It is just the OpenAI SDK performing a health ping before sending the payload.


---

# Running the Simple Model Evaluation Benchmark

If you just want to test a local model's ability to evaluate a trade signal (bypassing the graph database entirely), use the enchmark_local.py script. This script directly pings your local LM Studio instance and asks it to generate a confidence_score.

## 1. Start LM Studio
- Ensure your local LM Studio instance is running and serving on port 1234.
- You do NOT need the Litellm proxy running for this test.

## 2. Run the Benchmark
- Open a terminal in the FVP_IB_Cognee_Backend folder.
- Activate your virtual environment: .venv\Scripts\activate
- Run the extraction script: python Benchmark\benchmark_local.py
- The results will be saved automatically as a JSON file in the same directory!
