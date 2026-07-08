import os
import asyncio
import json
import uuid
from datetime import datetime
import cognee
from cognee.api.v1.search import SearchType
import openai
from dotenv import load_dotenv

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
    print(f"\n[!] ULTIMATE FALLBACK TRIGGERED:")
    print(f"[!] Payload safely written to {filename}\n")

async def process_memory_payload(payload: str, auto_cognify: bool, payload_counter: int):
    print("1. [+] Injecting Raw Payload into Cognee Memory Engine...")
    await cognee.add(payload, dataset_name="nq_live_trades")
    
    if auto_cognify:
        print("2. [>] Cognifying (Extracting Knowledge Graph via Mistral)...")
        await cognee.cognify()
        print("3. [OK] Trade Data Successfully Extracted into AI Knowledge Graph!")
        print("-> [INFO] Mistral LLM has mapped the new market relationships for future predictions.")
    else:
        print("2. [>>] Skipping Cognify (Saved for manual batch processing).")
        
    print(f"[Background Worker] Payload {payload_counter} received | data processing Completed")
    print("="*60 + "\n")

async def analyze_setup_payload(payload: str, payload_queue: asyncio.Queue, INGESTION_DIR: str):
    print("\n1. [?] Querying Knowledge Graph for Similar Historical Outcomes...")
    
    search_query = (
        "Find historical trading sessions with similar structural states to this payload. "
        "Look for matching Profile Shapes and similar Value Area/POC placement. "
        "Retrieve the final trade Result (e.g. SL Hit, TP Hit) and Exit Reason for those matches. "
        f"Current Payload Context: {payload}"
    )
    
    try:
        search_task = asyncio.create_task(cognee.search(query_text=search_query, query_type=SearchType.SUMMARIES))
        cognee_results = await asyncio.wait_for(search_task, timeout=15.0)
    except asyncio.TimeoutError:
        print("[!] LLM Search Timed Out (>15s). Slaughtering zombie task.")
        search_task.cancel()
        
        filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(filename, "w") as f:
            json.dump({"payload": payload, "auto_cognify": True}, f)
        await payload_queue.put(filename)
        
        return {
            "status": "error", 
            "win_probability": "50", 
            "historical_win_rate": "N/A",
            "narrative": "LLM Latency Timeout. Baseline 50% fallback applied.",
            "error_flag": True
        }
    except Exception as search_err:
        print(f"[!] Cognee Search Failed: {str(search_err)}")
        search_task.cancel()
        
        # We must queue the payload anyway so the background worker can run cognee.add() and initialize the DB!
        filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(filename, "w") as f:
            json.dump({"payload": payload, "auto_cognify": True}, f)
        await payload_queue.put(filename)
        
        return {
            "status": "error", 
            "win_probability": "50", 
            "historical_win_rate": "N/A",
            "narrative": f"Graph Error: {str(search_err)}",
            "error_flag": True
        }

    if not cognee_results:
        print("[!] Cognee Search Failed: Insufficient Historical Data.")
        print("-> [WARNING] Triggering Cold Start Fail-Safe.")
        
        filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(filename, "w") as f:
            json.dump({"payload": payload, "auto_cognify": True}, f)
        await payload_queue.put(filename)
        
        return {
            "status": "success", 
            "confidence_score": "50", 
            "historical_win_rate": "50%",
            "narrative": "Insufficient Historical Data. Cold Start."
        }
        
    condensed_results = [str(res)[:500] for res in cognee_results]
    optimized_context = " | ".join(condensed_results)
    
    if not optimized_context.strip():
        print("-> Extracted context is empty. Triggering Cold Start Fail-Safe.")
        
        filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(filename, "w") as f:
            json.dump({"payload": payload, "auto_cognify": True}, f)
        await payload_queue.put(filename)
        
        return {
            "status": "success", 
            "confidence_score": "50", 
            "historical_win_rate": "50%",
            "narrative": "Insufficient Historical Data. Cold Start."
        }
    
    print("2. [>] Mistral-Large AI Analyzing Historical Outcomes & Calculating Probabilities...")
    
    try:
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
        
        confidence_score = str(ai_evaluation.get("confidence_score", "50"))
        historical_win_rate = str(ai_evaluation.get("historical_win_rate", "50%"))
        narrative = str(ai_evaluation.get("narrative", "Evaluation successful."))
        
    except Exception as llm_err:
        print(f"[!] LLM Evaluation Failed (Timeout or Parsing Error): {str(llm_err)}")
        print("-> [WARNING] Triggering Cold Start Fail-Safe.")
        confidence_score = "50"
        historical_win_rate = "50%"
        narrative = "LLM Evaluation Failure. Cold Start Baseline applied."
        
    print(f"-> [OK] AI Suggestion Generated! Confidence Score: {confidence_score} | Historical Win Rate: {historical_win_rate}")
    print("-> [INFO] Suggestion Sent to Quantower C# Webhook.\n")
    
    print("3. [+] Queueing Active Payload for Background Graph Insertion...")
    filename = f"{INGESTION_DIR}/payload_analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
    with open(filename, "w") as f:
        json.dump({"payload": payload, "auto_cognify": True}, f)
    await payload_queue.put(filename)
    
    return {
        "status": "success", 
        "confidence_score": confidence_score, 
        "historical_win_rate": historical_win_rate,
        "narrative": narrative
    }
