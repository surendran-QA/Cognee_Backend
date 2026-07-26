import sys
import os
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.append(parent_dir)
    sys.path.append(os.path.join(parent_dir, "Signoz_Hackathon"))

import asyncio
from fastapi import FastAPI, Request
import uvicorn
import glob
import json
import uuid
from datetime import datetime
import console_ui
from queue_manager import payload_queue, background_worker, INGESTION_DIR
from llm_service import analyze_setup_payload, save_failed_payload
import os

import telemetry
import logging
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

ARCHIVE_DIR = "ArchivedPayloads"
os.makedirs(ARCHIVE_DIR, exist_ok=True)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Starting up FastAPI Ninaivaatral Quant Server...")
    console_ui.print_logo()
    
    pending_files = glob.glob(f"{INGESTION_DIR}/*.json")
    for file in pending_files:
        await payload_queue.put(file)
    if pending_files:
        logging.info(f"[Startup] Recovered {len(pending_files)} pending payloads from disk!")
        
    asyncio.create_task(background_worker())
    yield

app = FastAPI(title="Ninaivaatral Quant - Cognee Integration", lifespan=lifespan)

# Auto-instrument the FastAPI app using the telemetry provider
FastAPIInstrumentor.instrument_app(app)


@app.post("/memory")
async def add_memory(request: Request):
    """
    Receives JSON payload from the Quantower C# Indicator, 
    adds it to the graph, and immediately cognifies it.
    """
    try:
        data = await request.json()
        payload = data.get("payload")
        fields = data.get("fields") or {}
        
        # Log incoming memory payload with structured fields
        logging.info("Received /memory payload", extra={"extra_context": fields})
        
        # L2 Idempotency Bouncer
        session_id = fields.get("session_id")
        if session_id:
            processed_file = "Processed_Sessions.txt"
            if os.path.exists(processed_file):
                with open(processed_file, "r") as f:
                    processed_ids = set(line.strip() for line in f)
                if session_id in processed_ids:
                    logging.warning(f"Bouncer Blocked Duplicate /memory payload for {session_id}", extra={"extra_context": {"session_id": session_id}})
                    return {"status": "error", "message": f"Duplicate session_id detected: {session_id}. Payload rejected to protect graph."}
            
            with open(processed_file, "a") as f:
                f.write(f"{session_id}\n")
                
        # M4 Quantitative Math Ledger
        if fields:
            ledger_file = "Quantitative_Trade_Log.jsonl"
            with open(ledger_file, "a") as f:
                f.write(json.dumps(fields) + "\n")
                
            # Record slippage metric if present
            if "slippage_ticks" in fields:
                try:
                    slippage = float(fields["slippage_ticks"])
                    telemetry.trade_slippage_ticks_histogram.record(slippage, {"symbol": fields.get("symbol", "Unknown")})
                except Exception as ex:
                    logging.warning(f"Failed to record slippage metric: {ex}")
        
        # Archiving (Batch 1 feature)
        archive_file = f"{ARCHIVE_DIR}/Memory_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(archive_file, "w") as f:
            json.dump(data, f)
            
        if not payload:
            return {"status": "error", "message": "No payload provided"}
            
        filename = f"{INGESTION_DIR}/payload_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(filename, "w") as f:
            json.dump(data, f)
            
        await payload_queue.put(filename)
        
        # Update queue length gauge
        telemetry.pacing_queue_length_gauge.set(payload_queue.qsize(), {"status": "pending"})
        
        return {"status": "success", "message": "Payload securely queued for processing."}
        
    except Exception as e:
        logging.error(f"Error queueing memory: {str(e)}", exc_info=True)
        return {"status": "error", "message": str(e)}

analyze_counter = 0

@app.post("/analyze")
async def analyze_setup(request: Request):
    """
    Receives Morning Setup JSON payload from Indicator at 10:00 AM, 
    queries the graph for AI Score, and queues the payload for background cognification.
    """
    global analyze_counter
    try:
        data = await request.json()
        payload = data.get("payload")
        fields = data.get("fields") or {}
        
        # Log incoming analysis setup
        logging.info("Received /analyze request", extra={"extra_context": fields})
        
        # Archiving (Batch 1 feature)
        archive_file = f"{ARCHIVE_DIR}/Analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(archive_file, "w") as f:
            json.dump(data, f)
            
        if not payload:
            return {"status": "error", "message": "No payload provided"}
            
        analyze_counter += 1
        logging.info(f"Active setup analysis request #{analyze_counter} started")
        
        # Call backend logic to query graph & get LLM confidence score
        response = await analyze_setup_payload(payload, payload_queue, INGESTION_DIR)
        
        # Parse profile shape and response status for telemetry metrics
        shape = "Unknown"
        for line in payload.split("\n"):
            if "Profile Shape:" in line:
                shape = line.split("Profile Shape:")[-1].strip()
                
        status = "approved"
        try:
            prob = int(response.get("win_probability", response.get("confidence_score", 50)))
            if prob < 40 or response.get("status") == "vetoed":
                status = "vetoed"
        except Exception:
            pass
            
        telemetry.trade_decisions_counter.add(1, {"status": status, "shape": shape})
        logging.info(f"Setup analysis complete. Result: {status}", extra={"extra_context": response})
        
        # Update queue length gauge
        telemetry.pacing_queue_length_gauge.set(payload_queue.qsize(), {"status": "pending"})
        
        return response
        
    except Exception as e:
        logging.error(f"Error analyzing setup: {str(e)}", exc_info=True)
        if 'payload' in locals() and payload:
            save_failed_payload(payload, "analyze")
        return {"status": "error", "message": str(e), "win_probability": "50", "error_flag": True}

if __name__ == "__main__":
    logging.info("Starting uvicorn server on http://127.0.0.1:8000...")
    uvicorn.run(app, host="127.0.0.1", port=8000)

