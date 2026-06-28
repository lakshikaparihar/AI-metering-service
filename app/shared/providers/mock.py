import asyncio
import math
import random

from app.shared.providers.base import AIResponse


class MockLLMProvider:
    """Deterministic-enough mock LLM that returns realistic token usage."""

    def __init__(self, latency: float = 0.1, error_rate: float = 0.2):
        self.latency = latency
        self.error_rate = error_rate

    async def generate(self, prompt: str, max_tokens: int = 50) -> AIResponse:
        await asyncio.sleep(self.latency)

        if self.error_rate > 0 and random.random() < self.error_rate:
            raise RuntimeError("Mock AI provider failure")

        prompt_tokens = max(1, math.ceil(len(prompt) / 4))
        
        # 1. Calculate what the mock naturally "wanted" to say
        intended_completion = max(5, prompt_tokens + len(prompt.split()) // 3)
        
        # 2. Hard-cap it at the ceiling authorized by the user
        completion_tokens = min(max_tokens, intended_completion)
        
        total_tokens = prompt_tokens + completion_tokens

        content = (
            f"[Mock response to: {prompt[:60]}{'...' if len(prompt) > 60 else ''}] "
            f"Generated {completion_tokens} completion tokens."
        )

        return AIResponse(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
