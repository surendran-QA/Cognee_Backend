import os
import asyncio
import time
from dotenv import load_dotenv

# 1. Load the original .env
load_dotenv()

# 2. Force OS Environ to local proxy
os.environ["LLM_PROVIDER"] = "openai"
os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:4000"
os.environ["OPENAI_API_KEY"] = "sk-1234"
os.environ["LLM_API_KEY"] = "sk-1234"
os.environ["LLM_MODEL"] = "openai/mistral-router"

# Embeddings
os.environ["EMBEDDING_PROVIDER"] = "openai"
os.environ["EMBEDDING_ENDPOINT"] = "http://127.0.0.1:4000"
os.environ["EMBEDDING_MODEL"] = "openai/text-embedding-3-small"
os.environ["EMBEDDING_API_KEY"] = "sk-1234"

os.environ["DATA_ROOT_DIRECTORY"] = "c:/Surendran/Fixed volume profile with congee/FVP_IB_Cognee_Backend/Benchmark/.benchmark_data"
os.environ["SYSTEM_ROOT_DIRECTORY"] = "c:/Surendran/Fixed volume profile with congee/FVP_IB_Cognee_Backend/Benchmark/.benchmark_system"

import cognee
from cognee.infrastructure.llm.config import get_llm_config
from cognee.infrastructure.databases.vector.embeddings.config import get_embedding_config

llm_config = get_llm_config()
embedding_config = get_embedding_config()

# 3. Patch Configs just to be absolutely sure
llm_config.llm_provider = "openai"
llm_config.llm_model = "openai/mistral-router"
llm_config.llm_endpoint = "http://127.0.0.1:4000"
llm_config.llm_api_key = "sk-1234"

embedding_config.embedding_provider = "openai"
embedding_config.embedding_model = "openai/text-embedding-3-small"
embedding_config.embedding_endpoint = "http://127.0.0.1:4000"
embedding_config.embedding_api_key = "sk-1234"

test_payload = '''[SESSION ID: NQ_2026-07-05_AM]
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
Math Logic: Price bounced from IB_Low and crossed above VAL towards POC.'''

async def main():
    print("1. Pruning Benchmark Environment...")
    await cognee.prune.prune_data()
    await cognee.prune.prune_system(metadata=True)

    print(f"2. Adding Payload to dataset 'benchmark_test_2_mistral'...")
    await cognee.add(test_payload, dataset_name="benchmark_test_2_mistral")

    print(f"3. Running Cognify using {llm_config.llm_model} via {llm_config.llm_endpoint}...")
    start_time = time.time()
    await cognee.cognify()
    end_time = time.time()
    
    print(f"\n[OK] Cognify Complete! Time taken: {round(end_time - start_time, 2)} seconds")
    
    print("4. Retrieving Graph Structure...")
    from cognee.api.v1.search import SearchType
    results = await cognee.search(query_text="FVP_IB_Strategy", query_type=SearchType.SUMMARIES)
    
    print("\n--- EXTRACTED KNOWLEDGE GRAPH DUMP ---")
    for r in results:
        print(r)
    print("--------------------------------------\n")

if __name__ == '__main__':
    asyncio.run(main())
