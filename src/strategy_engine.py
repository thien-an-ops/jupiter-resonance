"""
Core strategy optimization engine for Jupiter Resonance.

Combines data from Price API, Tokens API, and Lend API to generate
yield-enhanced DCA strategies with Trigger order recommendations.
"""

import logging
import time
from typing import Optional

from .api_client import JupiterClient, TokenClient, PriceClient
from .utils import (
    KNOWN_TOKEN_MINTS,
    SIMULATED_LEND_POOLS,
    RISK_CATEGORIES,
    compute_volatility,
    calculate_yield_budget,
    entry_zone_score,
    format_usd,
)

logger = logging.getLogger("resonance.strategy")


class StrategyEngine:
    """Analyzes market data and generates optimized strategies."""

    # Default tokens to analyze (by mint address)
    DEFAULT_TOKENS = [
        "So11111111111111111111111111111111111111112",  # SOL
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
        "DEf3tEs4ahQPkLt1w4qxKq7tWxqYtZf5e3Y7Z5pQE3z",  # USDC...
    ]

    def __init__(self, client: JupiterClient, risk_profile: str = "moderate"):
        self.client = client
        self.token_client = TokenClient(client)
        self.price_client = PriceClient(client)
        self.risk_profile = risk_profile
        self.risk_config = RISK_CATEGORIES.get(risk_profile, RISK_CATEGORIES["moderate"])

    def analyze_market(self) -> dict:
        """Analyze overall market conditions across Jupiter ecosystem."""
        logger.info("Analyzing Jupiter market conditions...")

        # Get prices for major tokens
        major_mints = [
            KNOWN_TOKEN_MINTS["SOL"],
            KNOWN_TOKEN_MINTS["JUP"],
            KNOWN_TOKEN_MINTS["BONK"],
            KNOWN_TOKEN_MINTS["PYTH"],
            KNOWN_TOKEN_MINTS["WIF"],
        ]
        prices = self.price_client.get_prices(major_mints)
        time.sleep(1)

        # Get lend pool data
        lend_pools = self._get_lend_pools()

        # Determine market sentiment
        market_sentiment = self._compute_sentiment(prices)

        return {
            "prices": prices,
            "lend_pools": lend_pools,
            "sentiment": market_sentiment,
            "timestamp": time.time(),
        }

    def _get_lend_pools(self) -> dict:
        """Get lending pool data (simulated from real Jupiter Lend rates)."""
        # In production, this would call the Jupiter Lend Read SDK
        # For now, we use simulated data based on observed real rates
        return SIMULATED_LEND_POOLS

    def _compute_sentiment(self, prices: dict) -> str:
        """Compute market sentiment from price data."""
        if not prices:
            return "neutral"

        changes_24h = []
        for mint, data in prices.items():
            if isinstance(data, dict) and "change24h" in data:
                changes_24h.append(data["change24h"])

        if not changes_24h:
            return "neutral"

        avg_change = sum(changes_24h) / len(changes_24h)
        positive_count = sum(1 for c in changes_24h if c > 0)

        if avg_change > 3 and positive_count > len(changes_24h) * 0.7:
            return "bullish"
        elif avg_change > 1 and positive_count > len(changes_24h) * 0.5:
            return "slightly_bullish"
        elif avg_change < -3 and positive_count < len(changes_24h) * 0.3:
            return "bearish"
        elif avg_change < -1:
            return "slightly_bearish"
        else:
            return "neutral"

    def generate_strategies(self, target_tokens: Optional[list] = None,
                           stablecoin_deposit: float = 1000.0) -> list:
        """
        Generate yield-enhanced DCA strategies.

        Args:
            target_tokens: List of mint addresses to analyze. If None, uses defaults.
            stablecoin_deposit: Amount of stablecoins to deposit into lending pool.

        Returns:
            List of strategy dicts sorted by score.
        """
        if target_tokens is None:
            target_tokens = [
                KNOWN_TOKEN_MINTS["SOL"],
                KNOWN_TOKEN_MINTS["JUP"],
                KNOWN_TOKEN_MINTS["BONK"],
                KNOWN_TOKEN_MINTS["PYTH"],
                KNOWN_TOKEN_MINTS["WIF"],
            ]

        # 1. Get prices
        prices = self.price_client.get_multiple_prices(target_tokens)

        # 2. Find best stablecoin lend pool
        best_lend = self._find_best_stablecoin_pool()

        # 3. Calculate yield budget
        if best_lend:
            yield_budget = calculate_yield_budget(
                stablecoin_deposit, best_lend["supply_apy"], weeks=12
            )
        else:
            yield_budget = stablecoin_deposit * 0.05  # default ~5% APY

        # 4. Score each target token
        strategies = []
        for mint in target_tokens:
            price_data = prices.get(mint, {})
            if not price_data or not isinstance(price_data, dict):
                continue

            price_usd = price_data.get("price", 0)
            change_24h = price_data.get("change24h")
            volume_24h = price_data.get("volume24h", 0)

            if not price_usd or price_usd <= 0:
                continue

            # Estimate volatility from available data
            volatility = self._estimate_volatility(price_data)

            # Entry zone score
            entry_score = entry_zone_score(price_usd, change_24h, volatility)

            # Calculate trigger prices
            trigger_buy = price_usd * (1 - volatility * 0.5)  # entry trigger
            trigger_sell = price_usd * (1 + volatility * 1.5)  # take profit
            stop_loss = price_usd * (1 - volatility * 2.0)  # stop loss

            # Score the opportunity
            strategy_score = self._compute_strategy_score(
                entry_score, volatility, price_usd, volume_24h, change_24h
            )

            # Calculate budget allocation
            normalized_score = strategy_score / 100.0
            allocation = yield_budget * normalized_score

            strategies.append({
                "mint": mint,
                "symbol": self._mint_to_symbol(mint),
                "price_usd": price_usd,
                "change_24h": change_24h,
                "volatility": volatility,
                "entry_score": entry_score,
                "strategy_score": strategy_score,
                "trigger_buy": trigger_buy,
                "trigger_sell": trigger_sell,
                "stop_loss": stop_loss,
                "allocation_usd": allocation,
                "yield_budget": yield_budget,
                "volume_24h": volume_24h,
            })

        # Sort by score descending
        strategies.sort(key=lambda s: s["strategy_score"], reverse=True)
        return strategies

    def _find_best_stablecoin_pool(self) -> Optional[dict]:
        """Find the best stablecoin lending pool."""
        best_pool = None
        best_apy = 0

        for mint, pool in SIMULATED_LEND_POOLS.items():
            symbol = pool.get("symbol", "")
            if symbol in ("USDC", "USDT") and pool["supply_apy"] > best_apy:
                best_apy = pool["supply_apy"]
                best_pool = pool
                best_pool["mint"] = mint

        return best_pool

    def _mint_to_symbol(self, mint: str) -> str:
        """Try to convert mint to symbol."""
        reverse_map = {v: k for k, v in KNOWN_TOKEN_MINTS.items()}
        return reverse_map.get(mint, mint[:8])

    def _estimate_volatility(self, price_data: dict) -> float:
        """Estimate token volatility from available data."""
        # Use price and volume as proxy for volatility
        # In production, would use historical price data
        price = price_data.get("price", 0)
        change_24h = price_data.get("change24h", 0)
        volume_24h = price_data.get("volume24h", 0)

        # Higher 24h change = higher volatility
        vol = abs(change_24h or 0) / 100.0

        # Scale: typical crypto volatility 0.2-0.8
        # Minimum 0.05 for stablecoins, typical 0.3 for majors
        if vol < 0.01:
            vol = 0.05  # stablecoin noise floor
        elif vol < 0.1:
            vol = max(vol, 0.08)

        # Cap at reasonable max
        return min(vol, 1.5)

    def _compute_strategy_score(self, entry_score: float, volatility: float,
                                price: float, volume_24h: float,
                                change_24h: Optional[float]) -> float:
        """
        Compute overall strategy score (0-100).

        Factors:
        - Entry zone attractiveness (0-50 points)
        - Volatility opportunity (0-25 points)
        - Liquidity (0-15 points)
        - Risk profile alignment (0-10 points)
        """
        score = 0.0

        # Entry zone (0-50 pts)
        score += entry_score * 0.5

        # Volatility opportunity (0-25 pts)
        vol_max = self.risk_config["volatility_max"]
        if volatility <= vol_max:
            vol_score = (volatility / vol_max) * 25
            score += vol_score
        else:
            # Too volatile for this profile
            score += max(0, 25 - (volatility - vol_max) * 20)

        # Liquidity (0-15 pts)
        if volume_24h and volume_24h > 0:
            if volume_24h > 1_000_000_000:  # >$1B
                score += 15
            elif volume_24h > 100_000_000:
                score += 12
            elif volume_24h > 10_000_000:
                score += 8
            elif volume_24h > 1_000_000:
                score += 5
            else:
                score += 2

        # Dip bonus (0-10 pts)
        if change_24h is not None and change_24h < -5:
            score += 10
        elif change_24h is not None and change_24h < -2:
            score += 5

        return max(0, min(100, score))

    def generate_trigger_recommendations(self, strategies: list) -> list:
        """Generate Trigger API-compatible order recommendations."""
        triggers = []
        for s in strategies[:5]:  # Top 5 strategies
            triggers.append({
                "mint": s["mint"],
                "symbol": s["symbol"],
                "current_price": s["price_usd"],
                "entry_trigger_price": round(s["trigger_buy"], 6),
                "target_price": round(s["trigger_sell"], 6),
                "stop_loss_price": round(s["stop_loss"], 6),
                "allocated_budget_usd": round(s["allocation_usd"], 2),
                "trigger_type": "limit_order",
                "order_direction": "buy",
                "confidence": f"{s['strategy_score']:.0f}/100",
                "rationale": self._generate_rationale(s),
            })
        return triggers

    def _generate_rationale(self, strategy: dict) -> str:
        """Generate human-readable rationale for a strategy."""
        parts = []
        if strategy["change_24h"] and strategy["change_24h"] < 0:
            parts.append(f"Price dipped {abs(strategy['change_24h']):.1f}% in 24h")
        elif strategy["change_24h"] and strategy["change_24h"] > 0:
            parts.append(f"Price up {strategy['change_24h']:.1f}% (wait for dip)")

        if strategy["volatility"] > 0.3:
            parts.append("High volatility = good for limit orders")
        elif strategy["volatility"] > 0.1:
            parts.append("Moderate volatility = steady entry opportunities")

        parts.append(f"Entry score: {strategy['entry_score']:.0f}/100")
        parts.append(f"Budget: ${strategy['allocation_usd']:.2f} from yield")

        return " | ".join(parts)
