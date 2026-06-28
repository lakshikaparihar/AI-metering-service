import math

def estimate_tokens(prompt: str) -> int:
    """Heuristic: ~4 English chars per token. Minimum 1 token."""
    return max(1, math.ceil(len(prompt) / 4))

def calculate_max_estimated_cost(prompt: str, multiplier: float, output_buffer: int = 50) -> float:
    est_in = estimate_tokens(prompt)
    return (est_in + output_buffer) * multiplier

def calculate_actual_cost(total_tokens: int, multiplier: float) -> float:
    return total_tokens * multiplier

def calculate_rebate(held_amount: float, actual_cost: float) -> float:
    """Returns the positive refund amount to give back to the user."""
    return abs(held_amount) - actual_cost