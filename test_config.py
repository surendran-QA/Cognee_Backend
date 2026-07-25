from cognee.infrastructure.llm.config import get_llm_config
config = get_llm_config()
print("Before:", config.llm_provider, config.llm_model)

import os
os.environ["LLM_PROVIDER"] = "openai"
os.environ["LLM_MODEL"] = "qwen"

# Force reload
from cognee.infrastructure.llm.config import LLMConfig
config = LLMConfig()
print("After OS Environ:", config.llm_provider, config.llm_model)
