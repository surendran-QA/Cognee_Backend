import os
from dotenv import load_dotenv
load_dotenv()
os.environ["LLM_PROVIDER"] = "openai"
os.environ["LLM_MODEL"] = "qwen"

import cognee
from cognee.infrastructure.llm.config import get_llm_config
config = get_llm_config()
print("Provider:", config.llm_provider, "Model:", config.llm_model)
