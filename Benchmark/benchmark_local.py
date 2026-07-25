import requests
import json
import time
import os

url = "http://127.0.0.1:1234/v1/chat/completions"

system_prompt = '''You are a quantitative trading AI. Analyze the historical graph facts provided. Determine the overall success rate based on past Results (e.g. SL Hit = Loss, TP Hit = Win). Calculate a Historical Win Rate % and a Confidence Score out of 100. 
ADVANCED INSTRUCTIONS: 
1. Weight recent dates heavier. 
2. Lower the score significantly if past trades show heavy Stop Loss clusters. 
3. Return strict JSON: {"confidence_score": "XX", "historical_win_rate": "XX%", "narrative": "brief explanation"}'''

user_payload = '''Graph Results:
[SESSION ID: NQ_2026-07-05_AM]
[MARKET CONTEXT NODE]
Strategy: FVP_IB_Strategy
Event Tag: PRE_TRADE: Signal Generated
Day of Week: Wednesday
Asset Group: NQ
Asset: MNQU4
Timeframe: 1 Min
Timestamp: 2026-07-05 10:35:00

[STRUCTURAL STATE NODE]
Profile Shape: Normal Variation
Total Session Volume: 45200
Session Extremes: IB_High 19850.50 | IB_Low 19780.25
Value Area: VAH 19830.00 (Upper) | POC 19815.50 (Center) | VAL 19790.25 (Lower)
Microstructure: HVN1 19825.00 | HVN2 19805.00 | LVN_Gap 19810.00

[TRADE SIGNAL NODE]
Direction: LONG
Math Logic: Price bounced from IB_Low and crossed above VAL towards POC.
'''

payload = {
    "model": "qwen2.5-coder-7b-instruct",
    "messages": [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_payload}
    ],
    "temperature": 0.1
}

print("Sending request to LM Studio...")
start_time = time.time()
response = requests.post(url, json=payload)
end_time = time.time()

if response.status_code == 200:
    data = response.json()
    data['benchmark_metadata'] = {
        "execution_time_seconds": round(end_time - start_time, 2),
        "model_tested": "qwen2.5-coder-7b-instruct"
    }
    output_path = r"C:\Users\Admin\.gemini\antigravity-ide\brain\d73a65c3-aa03-4d94-879f-186bfa8257f9\qwen_output.json"
    with open(output_path, "w") as f:
        json.dump(data, f, indent=4)
    print(f"Success! Captured response in {data['benchmark_metadata']['execution_time_seconds']}s")
else:
    print(f"Error: {response.status_code}")
    print(response.text)
