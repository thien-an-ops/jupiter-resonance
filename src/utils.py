"""
Utility functions for Jupiter Resonance.
"""

import math
import statistics
from typing import Optional


# Known token symbols to mint addresses for keyless fallback
KNOWN_TOKEN_MINTS = {
    "SOL": "So11111111111111111111111111111111111111112",
    "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
    "USDT": "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "PYTH": "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",
    "WIF": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
    "RENDER": "rndrizKT3MK1iimdxRdW2Fb4oA3m5zJqs4Jx7k5k6eU",
    "JTO": "jtojtQ8UqCfEZiMNMpXzTgCQmGmzRjYQC8LzGqsaBzZ",
    "HNT": "hntyVP6YFm1Hg25TN9WGLqM12b8TQmcknKrdu1oxWux",
    "RAY": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
    "JUPSOL": "JUPSoLZc6sYx3qWqYz3P8RQG7Qq6fW6JjAxYy6JoYzE",
    "MSOL": "mSoLzaC4Ft4hM5iK5V2vV7WxqYtZf5e3Y7Z5pQE3z",
}

# Simulated lending pool data (based on real Jupiter Lend rates)
SIMULATED_LEND_POOLS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": {  # USDC
        "supply_apy": 12.4,
        "borrow_apy": 18.7,
        "utilization": 0.85,
        "total_deposits_usd": 450_000_000,
        "symbol": "USDC",
    },
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": {  # USDT
        "supply_apy": 11.8,
        "borrow_apy": 16.5,
        "utilization": 0.78,
        "total_deposits_usd": 120_000_000,
        "symbol": "USDT",
    },
    "So11111111111111111111111111111111111111112": {  # SOL
        "supply_apy": 5.2,
        "borrow_apy": 8.1,
        "utilization": 0.72,
        "total_deposits_usd": 280_000_000,
        "symbol": "SOL",
    },
    "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN": {  # JUP
        "supply_apy": 8.8,
        "borrow_apy": 14.2,
        "utilization": 0.65,
        "total_deposits_usd": 45_000_000,
        "symbol": "JUP",
    },
    "JUPSoLZc6sYx3qWqYz3P8RQG7Qq6fW6JjAxYy6JoYzE": {  # JupSOL
        "supply_apy": 7.4,
        "borrow_apy": 9.5,
        "utilization": 0.55,
        "total_deposits_usd": 85_000_000,
        "symbol": "JupSOL",
    },
}

# Risk categories for volatility-based strategy scoring
RISK_CATEGORIES = {
    "conservative": {"volatility_max": 0.15, "min_organic_score": 80, "label": "Shield Conservative"},
    "moderate": {"volatility_max": 0.35, "min_organic_score": 60, "label": "Balance Moderate"},
    "aggressive": {"volatility_max": 0.70, "min_organic_score": 40, "label": "Rocket Aggressive"},
    "degen": {"volatility_max": 2.0, "min_organic_score": 10, "label": "Fire Degen"},
}


def compute_volatility(price_history: list) -> float:
    """Compute coefficient of variation from price history."""
    if len(price_history) < 2:
        return 0.0
    mean = statistics.mean(price_history)
    if mean == 0:
        return 0.0
    stdev = statistics.stdev(price_history) if len(price_history) > 1 else 0
    return stdev / mean


def calculate_yield_budget(deposit_amount: float, apy: float, weeks: int = 52) -> float:
    """Calculate the weekly yield budget from a deposit."""
    yearly_yield = deposit_amount * (apy / 100)
    weekly_yield = yearly_yield / 52
    return weekly_yield * weeks


def entry_zone_score(current_price: float,
                       change_24h: Optional[float],
                       volatility: float) -> float:
    """
    Score how attractive the current entry is (0-100).
    Higher = better entry point.
    """
    score = 50.0  # neutral

    # Price dip bonus
    if change_24h is not None and change_24h < 0:
        dip_bonus = min(abs(change_24h) * 3, 30)  # up to +30 points for dips
        score += dip_bonus
    elif change_24h is not None and change_24h > 5:
        # Avoid buying pumps
        score -= min(change_24h * 1.5, 25)

    # Volatility adjustment
    if volatility > 0:
        vol_bonus = min(volatility * 20, 20)
        score += vol_bonus

    return max(0, min(100, score))


def format_usd(value: float) -> str:
    """Format USD value with appropriate precision."""
    if value >= 1_000_000_000:
        return f"${value/1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"${value/1_000_000:.2f}M"
    if value >= 1_000:
        return f"${value/1_000:.2f}K"
    if value >= 1:
        return f"${value:.2f}"
    if value >= 0.01:
        return f"${value:.4f}"
    return f"${value:.8f}"


def format_apy(apy: float) -> str:
    """Format APY with ANSI color indicator."""
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    if apy >= 15:
        return f"{GREEN}{apy:.1f}%{RESET}"
    if apy >= 8:
        return f"{YELLOW}{apy:.1f}%{RESET}"
    return f"{RED}{apy:.1f}%{RESET}"
