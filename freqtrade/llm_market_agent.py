"""
LLM Market Analysis Agent

A flexible LLM agent that analyzes market conditions daily and provides
trading guidance to the bot.

Supports multiple LLM backends:
- Ollama (local)
- LM Studio (local)
- OpenAI API
- Anthropic Claude API

The agent analyzes:
- Overall market sentiment
- Trend strength and direction
- Risk levels
- Specific coin recommendations

Results are saved daily and read by the trading strategy.
"""

import json
import requests
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional
import os


class LLMMarketAgent:
    """
    Flexible LLM agent for market analysis
    """

    def __init__(self, llm_backend: str = "ollama", model_name: str = "qwen2.5:7b"):
        """
        Initialize the LLM agent

        Args:
            llm_backend: "ollama", "lmstudio", "openai", or "claude"
            model_name: Model to use (varies by backend)
        """
        self.backend = llm_backend
        self.model = model_name
        self.cache_dir = Path(__file__).parent / "user_data" / "llm_analysis"
        self.cache_dir.mkdir(exist_ok=True, parents=True)

        # Backend configurations
        self.backends = {
            "ollama": {
                "url": "http://host.docker.internal:11434/api/generate",
                "default_model": "qwen2.5:7b"
            },
            "lmstudio": {
                "url": "http://host.docker.internal:1234/v1/chat/completions",
                "default_model": "qwen2.5"
            },
            "openai": {
                "url": "https://api.openai.com/v1/chat/completions",
                "default_model": "gpt-4o-mini"
            },
            "claude": {
                "url": "https://api.anthropic.com/v1/messages",
                "default_model": "claude-3-5-sonnet-20241022"
            }
        }

    def _call_ollama(self, prompt: str) -> str:
        """Call Ollama API"""
        response = requests.post(
            self.backends["ollama"]["url"],
            json={
                "model": self.model,
                "prompt": prompt,
                "stream": False
            }
        )
        return response.json()["response"]

    def _call_lmstudio(self, prompt: str) -> str:
        """Call LM Studio API"""
        try:
            response = requests.post(
                self.backends["lmstudio"]["url"],
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,  # Lower temp for more consistent reasoning
                    "max_tokens": 2000  # Allow QwQ to reason through the problem
                },
                timeout=900  # 15 minutes for QwQ deep reasoning (chain-of-thought)
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"LM Studio API error: {e}")
            raise

    def _call_openai(self, prompt: str) -> str:
        """Call OpenAI API"""
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")

        response = requests.post(
            self.backends["openai"]["url"],
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.7
            }
        )
        return response.json()["choices"][0]["message"]["content"]

    def _call_claude(self, prompt: str) -> str:
        """Call Anthropic Claude API"""
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable not set")

        response = requests.post(
            self.backends["claude"]["url"],
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            },
            json={
                "model": self.model,
                "max_tokens": 2048,
                "messages": [{"role": "user", "content": prompt}]
            }
        )
        return response.json()["content"][0]["text"]

    def analyze_market(self, pairs: List[str], market_data: Dict) -> Dict:
        """
        Perform daily market analysis using LLM

        Args:
            pairs: List of trading pairs (e.g., ["BTC/USDT", "ETH/USDT"])
            market_data: Current market data (prices, volumes, etc.)

        Returns:
            Analysis results with recommendations
        """

        # Build analysis prompt
        prompt = self._build_analysis_prompt(pairs, market_data)

        # Call appropriate LLM backend
        try:
            if self.backend == "ollama":
                analysis = self._call_ollama(prompt)
            elif self.backend == "lmstudio":
                analysis = self._call_lmstudio(prompt)
            elif self.backend == "openai":
                analysis = self._call_openai(prompt)
            elif self.backend == "claude":
                analysis = self._call_claude(prompt)
            else:
                raise ValueError(f"Unknown backend: {self.backend}")

            # Save raw response for debugging
            debug_file = Path(__file__).parent / "user_data" / "llm_analysis" / "last_llm_response.txt"
            debug_file.parent.mkdir(exist_ok=True, parents=True)
            with open(debug_file, 'w') as f:
                f.write(f"=== LLM Response at {datetime.now()} ===\n\n")
                f.write(analysis)

            # Parse LLM response into structured format
            result = self._parse_analysis(analysis)

            # Cache the result
            self._cache_result(result)

            return result

        except Exception as e:
            print(f"LLM analysis failed: {e}")
            import traceback
            traceback.print_exc()
            fallback = self._get_fallback_analysis()
            self._cache_result(fallback)  # Cache fallback so agents can use it
            return fallback

    def _build_analysis_prompt(self, pairs: List[str], market_data: Dict) -> str:
        """Build the analysis prompt for the LLM"""

        prompt = f"""You are an expert cryptocurrency trading analyst. Analyze the current market conditions and provide trading guidance.

**Current Date:** {datetime.now().strftime("%Y-%m-%d %H:%M")}

**Trading Pairs:** {', '.join(pairs)}

**Market Data:**
"""

        for pair, data in market_data.items():
            prompt += f"\n{pair}:"
            prompt += f"\n  - Current Price: ${data.get('price', 'N/A')}"
            prompt += f"\n  - 24h Change: {data.get('change_24h', 'N/A')}%"
            prompt += f"\n  - Volume: ${data.get('volume', 'N/A')}"
            prompt += f"\n  - 7d Trend: {data.get('trend_7d', 'N/A')}"

        prompt += """

Analyze the market conditions and provide trading guidance.

First, determine the MARKET REGIME by looking at price trends and volatility:
- TRENDING_UP: Most coins showing positive momentum (use trend-following)
- TRENDING_DOWN: Bearish decline (avoid longs, defensive)
- SIDEWAYS: Range-bound, mixed signals (use mean reversion)
- VOLATILE: High price swings, choppy (use tight stops, DCA)

Then provide sentiment, risk assessment, and coin-specific signals.

Respond ONLY with this JSON (no other text):
{
  "market_regime": "TRENDING_UP",
  "sentiment": "BULLISH",
  "risk_level": "MEDIUM",
  "recommendation": "NORMAL",
  "reasoning": "Market showing upward trend with moderate volatility",
  "coin_signals": {
    "BTC/USDT": "BUY",
    "ETH/USDT": "BUY"
  },
  "confidence": 0.85
}"""

        return prompt

    def _parse_analysis(self, llm_response: str) -> Dict:
        """Parse LLM response into structured data"""

        try:
            # Try to extract JSON from response
            import re

            # Strip whitespace
            llm_response = llm_response.strip()

            # Try to find JSON in code blocks first (```json ... ```)
            json_block_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', llm_response, re.DOTALL)
            if json_block_match:
                data = json.loads(json_block_match.group(1))
            # Try direct JSON parse (entire response is JSON)
            elif llm_response.startswith('{') and llm_response.endswith('}'):
                data = json.loads(llm_response)
            else:
                # Try to find ALL JSON objects (QwQ may think first, answer last)
                json_matches = list(re.finditer(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', llm_response, re.DOTALL))
                if json_matches:
                    # Try from last match to first (QwQ puts final answer last)
                    for match in reversed(json_matches):
                        try:
                            potential_json = match.group()
                            data = json.loads(potential_json)
                            # Check if it looks like our analysis format
                            if "sentiment" in data or "risk_level" in data:
                                break
                        except json.JSONDecodeError:
                            continue
                    else:
                        print(f"No valid analysis JSON found in LLM response")
                        return self._get_fallback_analysis()
                else:
                    print(f"No JSON found in LLM response")
                    return self._get_fallback_analysis()

            # Validate required fields
            required = ["sentiment", "risk_level", "recommendation", "reasoning"]
            if all(k in data for k in required):
                data["timestamp"] = datetime.now().isoformat()
                data["llm_backend"] = self.backend
                data["llm_model"] = self.model
                return data
            else:
                print(f"LLM response missing required fields. Got: {list(data.keys())}")
        except Exception as e:
            print(f"Failed to parse LLM response: {e}")
            import traceback
            traceback.print_exc()

        # Fallback: return conservative analysis
        return self._get_fallback_analysis()

    def _get_fallback_analysis(self) -> Dict:
        """Return conservative analysis if LLM fails"""
        return {
            "market_regime": "SIDEWAYS",
            "sentiment": "NEUTRAL",
            "risk_level": "MEDIUM",
            "recommendation": "NORMAL",
            "reasoning": "LLM analysis unavailable - using default conservative approach",
            "coin_signals": {},
            "confidence": 0.5,
            "timestamp": datetime.now().isoformat(),
            "llm_backend": "fallback",
            "llm_model": "none"
        }

    def _cache_result(self, result: Dict):
        """Save analysis result to cache"""
        today = datetime.now().strftime("%Y-%m-%d")
        cache_file = self.cache_dir / f"analysis_{today}.json"

        with open(cache_file, 'w') as f:
            json.dump(result, f, indent=2)

    def get_latest_analysis(self) -> Optional[Dict]:
        """Get the most recent analysis from cache"""
        today = datetime.now().strftime("%Y-%m-%d")
        cache_file = self.cache_dir / f"analysis_{today}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return json.load(f)

        # Try yesterday's analysis if today's doesn't exist
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        cache_file = self.cache_dir / f"analysis_{yesterday}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                data = json.load(f)
                data["_stale"] = True  # Mark as old
                return data

        return None


def test_llm_agent():
    """Test the LLM agent with sample data"""

    # Load configuration from llm_config.json
    config_path = Path(__file__).parent / "llm_config.json"
    with open(config_path, 'r') as f:
        config = json.load(f)

    # Example usage - test with configured backend
    agent = LLMMarketAgent(
        llm_backend=config["llm_backend"],
        model_name=config["model_name"]
    )

    # Sample market data
    market_data = {
        "BTC/USDT": {
            "price": 98450.23,
            "change_24h": 2.3,
            "volume": 28500000000,
            "trend_7d": "UPTREND"
        },
        "ETH/USDT": {
            "price": 3420.45,
            "change_24h": 1.8,
            "volume": 12300000000,
            "trend_7d": "UPTREND"
        }
    }

    pairs = list(market_data.keys())

    print("Analyzing market with LLM...")
    result = agent.analyze_market(pairs, market_data)

    print("\n=== LLM Market Analysis ===")
    print(json.dumps(result, indent=2))

    return result


if __name__ == "__main__":
    # Run test
    test_llm_agent()
