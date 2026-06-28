from dataclasses import dataclass


@dataclass(frozen=True)
class AIResponse:
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
