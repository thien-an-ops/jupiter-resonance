"""
Base API client for Jupiter API endpoints.
Supports both keyless (0.5 RPS) and keyed access.
"""

import os
import time
import json
import logging
from typing import Optional

import requests

logger = logging.getLogger("resonance")

# Jupiter API base URLs
API_BASE = "https://api.jup.ag"
TOKENS_API = f"{API_BASE}/tokens/v2"
PRICE_API = f"{API_BASE}/price/v3"
SWAP_API = f"{API_BASE}/swap/v2"
TRIGGER_API = f"{API_BASE}/trigger/v2"
LEND_API = f"{API_BASE}/lend/v1"
RECURRING_API = f"{API_BASE}/recurring/v1"
PREDICTION_API = f"{API_BASE}/prediction/v1"
PORTFOLIO_API = f"{API_BASE}/portfolio/v1"


class JupiterClient:
    """Rate-limited HTTP client for Jupiter APIs."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("JUPITER_API_KEY")
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "JupiterResonance/1.0",
            "Accept": "application/json",
        })
        if self.api_key:
            self.session.headers.update({"x-api-key": self.api_key})
        self._last_request = 0.0
        self._min_interval = 2.0  # 0.5 RPS for keyless
        if self.api_key:
            self._min_interval = 1.0  # 1 RPS for free tier

    def _rate_limit(self):
        """Enforce rate limiting."""
        elapsed = time.time() - self._last_request
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request = time.time()

    def get(self, url: str, params: Optional[dict] = None) -> Optional[dict]:
        """Make a rate-limited GET request."""
        self._rate_limit()
        try:
            resp = self.session.get(url, params=params, timeout=15)
            if resp.status_code == 429:
                logger.warning(f"Rate limited on {url}, retrying in 5s...")
                time.sleep(5)
                return self.get(url, params)
            if resp.status_code == 401:
                logger.warning(f"Auth error on {url} — trying keyless mode")
                return None
            if resp.status_code == 404:
                logger.debug(f"404 on {url} — endpoint may need API key")
                return None
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            logger.debug(f"Request failed: {e}")
            return None
        except json.JSONDecodeError:
            logger.debug(f"Invalid JSON from {url}")
            return None

    def post(self, url: str, json_data: Optional[dict] = None) -> Optional[dict]:
        """Make a rate-limited POST request."""
        self._rate_limit()
        try:
            resp = self.session.post(url, json=json_data, timeout=15)
            if resp.status_code == 429:
                logger.warning(f"Rate limited on POST {url}, retrying...")
                time.sleep(5)
                return self.post(url, json_data)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.RequestException as e:
            logger.debug(f"POST failed: {e}")
            return None


class TokenClient:
    """Wrapper for Jupiter Tokens API V2."""

    KNOWN_TOKENS = {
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
    }

    def __init__(self, client: JupiterClient):
        self.client = client

    def search(self, query: str) -> list:
        """Search tokens by name, symbol, or mint."""
        url = f"{TOKENS_API}/search"
        data = self.client.get(url, params={"query": query})
        if not data:
            return []
        return data.get("results", [])

    def get_by_tag(self, tag: str = "verified") -> list:
        """Get tokens by tag."""
        url = f"{TOKENS_API}/tag/{tag}"
        data = self.client.get(url)
        if not data:
            return []
        return data.get("results", [])

    def get_recent(self) -> list:
        """Get recently traded tokens."""
        url = f"{TOKENS_API}/recent"
        data = self.client.get(url)
        if not data:
            return []
        return data.get("results", [])

    def resolve_mint(self, symbol_or_mint: str) -> Optional[str]:
        """Resolve a symbol or mint to a mint address."""
        symbol_or_mint = symbol_or_mint.upper()
        if symbol_or_mint in self.KNOWN_TOKENS:
            return self.KNOWN_TOKENS[symbol_or_mint]
        if len(symbol_or_mint) >= 32 and len(symbol_or_mint) <= 44:
            return symbol_or_mint
        return None


class PriceClient:
    """Wrapper for Jupiter Price API V3."""

    def __init__(self, client: JupiterClient):
        self.client = client

    def get_prices(self, mint_addresses: list) -> dict:
        """Get USD prices for up to 50 token mints."""
        ids = ",".join(mint_addresses)
        url = f"{PRICE_API}"
        data = self.client.get(url, params={"ids": ids})
        if not data:
            return {}
        return data.get("data", {})

    def get_price(self, mint: str) -> Optional[dict]:
        """Get single token price."""
        prices = self.get_prices([mint])
        return prices.get(mint)

    def get_multiple_prices(self, mint_addresses: list) -> dict:
        """Batch get prices (batches of 50)."""
        result = {}
        for i in range(0, len(mint_addresses), 50):
            batch = mint_addresses[i:i + 50]
            prices = self.get_prices(batch)
            result.update(prices)
            time.sleep(1)
        return result
