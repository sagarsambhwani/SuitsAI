import json
import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from pydantic import BaseModel
from services.api.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class LLMResponse(BaseModel):
    content: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model_name: str
    raw_response: Optional[Dict[str, Any]] = None


class BaseLLMGateway(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        pass


class BedrockLLMGateway(BaseLLMGateway):
    """AWS Bedrock Claude 3.5 Sonnet / Haiku integration."""

    def __init__(self, model_id: str = "anthropic.claude-3-5-sonnet-20240620-v1:0"):
        self.model_id = model_id
        self.region = settings.BEDROCK_REGION

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        import boto3
        client = boto3.client("bedrock-runtime", region_name=self.region)
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            body["system"] = system_prompt

        response = client.invoke_model(
            modelId=self.model_id,
            body=json.dumps(body),
        )
        response_body = json.loads(response["body"].read())
        content = response_body["content"][0]["text"]
        usage = response_body.get("usage", {})

        return LLMResponse(
            content=content,
            prompt_tokens=usage.get("input_tokens", 0),
            completion_tokens=usage.get("output_tokens", 0),
            total_tokens=usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
            model_name=self.model_id,
            raw_response=response_body,
        )


def get_llm_gateway(provider: Optional[str] = None) -> BaseLLMGateway:
    selected_provider = provider or settings.DEFAULT_LLM_PROVIDER
    if selected_provider == "bedrock":
        return BedrockLLMGateway()
    raise ValueError(f"Unsupported LLM provider: {selected_provider}")


# Re-exports from ai.models.embeddings
from ai.models.embeddings import (
    BaseEmbeddingGateway,
    BedrockCohereEmbeddingGateway,
    MockEmbeddingGateway,
    BaseRerankerGateway,
    BedrockCohereRerankerGateway,
    MockRerankerGateway,
    get_embedding_gateway,
    get_reranker_gateway,
)

