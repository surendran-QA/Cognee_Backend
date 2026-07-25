import os
import asyncio
import json
import uuid
from datetime import datetime
import cognee
from cognee.api.v1.search import SearchType
import openai
from dotenv import load_dotenv
import sys
import logging
sys.path.append(os.path.join(os.path.dirname(__file__), "Signoz_Hackathon"))
import telemetry
import time

load_dotenv()


llm_client = openai.AsyncOpenAI(
    api_key=os.getenv("OPENAI_API_KEY", "sk-1234"),
    base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:4000")
)

def save_failed_payload(payload: str, endpoint: str):
    os.makedirs("FailedPayloads", exist_ok=True)
    filename = f"FailedPayloads/failed_{endpoint}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.txt"
    with open(filename, "w") as f:
        f.write(payload)
    logging.error(f"ULTIMATE FALLBACK TRIGGERED: Payload safely written to {filename}")

async def process_memory_payload(payload: str, auto_cognify: bool, payload_counter: int, fields: dict = None):
    logging.info("Injecting Raw Payload into Cognee Memory Engine...")
    
    with telemetry.tracer.start_as_current_span("cognee_add_memory") as span:
        await cognee.add(payload, dataset_name="nq_live_trades")
    
    is_eod = False
    if fields and fields.get("trade_result") == "EOD Flatten":
        is_eod = True

    if auto_cognify and is_eod:
        logging.info("End of Day Detected! Batch Cognifying the entire day's dataset...")
        with telemetry.tracer.start_as_current_span("cognee_cognify") as span:
            await cognee.cognify()
        logging.info("Trade Data Successfully Extracted into AI Knowledge Graph!")
    elif auto_cognify and not is_eod:
        logging.info("Skipping Cognify (Delayed until End of Day EOD Flatten).")
    else:
        logging.info("Skipping Cognify (auto_cognify disabled).")
        
    logging.info(f"[Background Worker] Payload {payload_counter} received | data processing Completed")

async def analyze_setup_payload(payload: str, payload_queue: asyncio.Queue, INGESTION_DIR: str):
    logging.info("Querying Knowledge Graph for Similar Historical Outcomes...")
    
    search_query = (
        "Find historical trading sessions with similar structural states to this payload. "
        "Look for matching Profile Shapes and similar Value Area/POC placement. "
        "Retrieve the final trade Result (e.g. SL Hit, TP Hit) and Exit Reason for those matches. "
        f"Current Payload Context: {payload}"
    )
    
    # Measure SQLite Graph Database File Size
    try:
        db_root = os.getenv("DATA_ROOT_DIRECTORY", "FVP_IB_Strategy/CONGEE/.cognee_data")
        db_path = os.path.join(db_root, "cognee.db")
        if os.path.exists(db_path):
            telemetry.graph_database_size_gauge.set(os.path.getsize(db_path), {"db_type": "graph"})
    except Exception as ex:
        logging.warning(f"Could not record DB size metric: {ex}")
    
    start_search = time.perf_counter()
    try:
        with telemetry.tracer.start_as_current_span("cognee_vector_search") as span:
            search_task = asyncio.create_task(cognee.search(query_text=search_query, query_type=SearchType.CHUNKS))
            cognee_results = await asyncio.wait_for(search_task, timeout=15.0)
            span.set_attribute("cognee.results_count", len(cognee_results) if cognee_results else 0)
    except asyncio.TimeoutError:
        logging.error("LLM Search Timed Out (>15s). Slaughtering zombie task.")
        search_task.cancel()
        
        return {
            "status": "error", 
            "win_probability": "50", 
            "historical_win_rate": "N/A",
            "narrative": "LLM Latency Timeout. Baseline 50% fallback applied.",
            "error_flag": True
        }
    except Exception as search_err:
        logging.error(f"Cognee Search Failed: {str(search_err)}", exc_info=True)
        search_task.cancel()
        
        return {
            "status": "error", 
            "win_probability": "50", 
            "historical_win_rate": "N/A",
            "narrative": f"Graph Error: {str(search_err)}",
            "error_flag": True
        }

    search_duration = (time.perf_counter() - start_search) * 1000.0
    telemetry.vector_search_duration_histogram.record(search_duration, {"vector_provider": "gemini-embedding-2"})

    if not cognee_results:
        logging.warning("Cognee Search Failed: Insufficient Historical Data (Triggering Cold Start).")
        return {
            "status": "success", 
            "confidence_score": "50", 
            "historical_win_rate": "50%",
            "narrative": "Insufficient Historical Data. Cold Start."
        }
        
    condensed_results = []
    for res in cognee_results:
        res_str = str(res)
        
        outcome_lines = []
        for line in res_str.split('\n'):
            if "Result:" in line or "Exit Reason:" in line:
                outcome_lines.append(line.strip())
                
        condensed = res_str[:500]
        if outcome_lines:
            condensed += "\n[Extracted Outcome: " + " | ".join(outcome_lines) + "]"
            
        condensed_results.append(condensed)
    optimized_context = " | ".join(condensed_results)
    
    if not optimized_context.strip():
        logging.warning("Extracted context is empty. Triggering Cold Start Fail-Safe.")
        return {
            "status": "success", 
            "confidence_score": "50", 
            "historical_win_rate": "50%",
            "narrative": "Insufficient Historical Data. Cold Start."
        }
    
    ai_provider = os.getenv("LLM_PROVIDER", "Gemini").capitalize()
    logging.info(f"{ai_provider} AI Analyzing Historical Outcomes & Calculating Probabilities...")
    
    try:
        with telemetry.tracer.start_as_current_span("gemini_api_call") as span:
            span.set_attribute("llm.model", "gemini-3.1-flash-lite")
            response_coro = llm_client.chat.completions.create(
                model="antigravity-router",
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": (
                        "You are a quantitative trading AI. Analyze the historical graph facts provided. "
                        "Determine the overall success rate based on past Results (e.g. SL Hit = Loss, TP Hit = Win). "
                        "Calculate a Historical Win Rate % and a Confidence Score out of 100. "
                        "ADVANCED INSTRUCTIONS: "
                        "1. Weight recent dates heavier. "
                        "2. Lower the score significantly if past trades show heavy Stop Loss clusters. "
                        "3. Return strict JSON: {\"confidence_score\": \"XX\", \"historical_win_rate\": \"XX%\", \"narrative\": \"brief explanation\"}"
                    )},
                    {"role": "user", "content": f"Graph Results:\n{optimized_context}"}
                ],
                timeout=15.0
            )
            
            response = await asyncio.wait_for(response_coro, timeout=15.0)
            ai_evaluation = json.loads(response.choices[0].message.content)
            
            # Record LLM token metrics
            if hasattr(response, "usage") and response.usage:
                prompt_toks = response.usage.prompt_tokens
                comp_toks = response.usage.completion_tokens
                telemetry.token_usage_counter.add(prompt_toks, {"model": "gemini-3.1-flash-lite", "token_type": "prompt"})
                telemetry.token_usage_counter.add(comp_toks, {"model": "gemini-3.1-flash-lite", "token_type": "completion"})
                span.set_attribute("llm.prompt_tokens", prompt_toks)
                span.set_attribute("llm.completion_tokens", comp_toks)
            
            confidence_score = str(ai_evaluation.get("confidence_score", "50"))
            historical_win_rate = str(ai_evaluation.get("historical_win_rate", "50%"))
            narrative = str(ai_evaluation.get("narrative", "Evaluation successful."))
        
    except Exception as llm_err:
        logging.error(f"LLM Evaluation Failed (Timeout or Parsing Error): {str(llm_err)}", exc_info=True)
        confidence_score = "50"
        historical_win_rate = "50%"
        narrative = "LLM Evaluation Failure. Cold Start Baseline applied."
        
    logging.info(f"AI Suggestion Generated! Confidence Score: {confidence_score} | Win Rate: {historical_win_rate}")
    
    return {
        "status": "success", 
        "confidence_score": confidence_score, 
        "historical_win_rate": historical_win_rate,
        "narrative": narrative
    }

