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

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

ARCHIVE_DIR = "ArchivedPayloads"
os.makedirs(ARCHIVE_DIR, exist_ok=True)

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    console_ui.print_logo()
    
    pending_files = glob.glob(f"{INGESTION_DIR}/*.json")
    for file in pending_files:
        await payload_queue.put(file)
    if pending_files:
        print(f"[Startup] Recovered {len(pending_files)} pending payloads from disk!")
        
    asyncio.create_task(background_worker())
    yield

app = FastAPI(title="Ninaivaatral Quant - Cognee Integration", lifespan=lifespan)

# --- OTel / SigNoz Observability Boilerplate ---
# 1. Define the service name that will appear in SigNoz
resource = Resource(attributes={
    "service.name": "ninaivaatral-brain"
})

# 2. Set up the tracer provider
provider = TracerProvider(resource=resource)
trace.set_tracer_provider(provider)

# 3. Configure the OTLP Exporter to send traces to the local SigNoz instance
otlp_exporter = OTLPSpanExporter(endpoint="http://localhost:4317", insecure=True)
span_processor = BatchSpanProcessor(otlp_exporter)
provider.add_span_processor(span_processor)

# 4. Auto-instrument the FastAPI app
FastAPIInstrumentor.instrument_app(app)
# -----------------------------------------------

@app.post("/memory")
async def add_memory(request: Request):
    """
    Receives JSON payload from the Quantower C# Indicator, 
    adds it to the graph, and immediately cognifies it.
    """
    try:
        data = await request.json()
        payload = data.get("payload")
        fields = data.get("fields")
        
        # L2 Idempotency Bouncer
        session_id = fields.get("session_id") if fields else None
        if session_id:
            processed_file = "Processed_Sessions.txt"
            if os.path.exists(processed_file):
                with open(processed_file, "r") as f:
                    processed_ids = set(line.strip() for line in f)
                if session_id in processed_ids:
                    print(f"\n[!] Bouncer Blocked Duplicate /memory payload for {session_id}")
                    return {"status": "error", "message": f"Duplicate session_id detected: {session_id}. Payload rejected to protect graph."}
            
            with open(processed_file, "a") as f:
                f.write(f"{session_id}\n")
                
        # M4 Quantitative Math Ledger
        if fields:
            ledger_file = "Quantitative_Trade_Log.jsonl"
            with open(ledger_file, "a") as f:
                f.write(json.dumps(fields) + "\n")
        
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
        
        return {"status": "success", "message": "Payload securely queued for processing."}
        
    except Exception as e:
        print(f"Error queueing memory: {str(e)}")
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
        
        # Archiving (Batch 1 feature)
        archive_file = f"{ARCHIVE_DIR}/Analyze_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.json"
        with open(archive_file, "w") as f:
            json.dump(data, f)
            
        if not payload:
            return {"status": "error", "message": "No payload provided"}
            
        analyze_counter += 1
        print("\n" + "="*60)
        print(f">>> [PAYLOAD {analyze_counter}] ACTIVE ANALYSIS REQUEST RECEIVED")
        print("="*60)
        print(payload)
        print("="*60)
        
        return await analyze_setup_payload(payload, payload_queue, INGESTION_DIR)
        
    except Exception as e:
        print(f"Error analyzing setup: {str(e)}")
        if 'payload' in locals() and payload:
            save_failed_payload(payload, "analyze")
        return {"status": "error", "message": str(e), "win_probability": "50", "error_flag": True}

if __name__ == "__main__":
    print("Starting Cognee Memory Webhook on http://127.0.0.1:8000...")
    uvicorn.run(app, host="127.0.0.1", port=8000)
