"""
Sentiment Analysis Agent

Extracts market sentiment from QwQ-32B analysis.
Provides additional context beyond technical indicators.
"""

from base_agent import BaseAgent, AgentSignal
from typing import Dict, Any
from pathlib import Path
import json
from datetime import datetime, timedelta


class SentimentAnalysisAgent(BaseAgent):
    """
    Sentiment analysis specialist

    Extracts and interprets market sentiment from QwQ-32B.
    """

    def __init__(self):
        super().__init__("SentimentAnalysis")
        self.llm_cache_dir = Path(__file__).parent.parent / "user_data" / "llm_analysis"

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Analyze market sentiment

        Args:
            market_data: Dict with keys: 'pair' (str)

        Returns:
            AgentSignal with sentiment-based recommendation
        """
        # Load QwQ analysis
        qwq_analysis = self._load_qwq_analysis()

        if not qwq_analysis:
            return self.create_signal(
                'HOLD',
                0.2,
                "No sentiment data available",
                metadata={
                    'sentiment': 'UNKNOWN',
                    'sentiment_score': 0.0,
                    'has_qwq_data': False,  # Flag for dynamic weight normalization
                    'data_quality': 'fallback'
                }
            )

        # Extract sentiment
        sentiment = qwq_analysis.get('sentiment', 'NEUTRAL')
        reasoning = qwq_analysis.get('reasoning', 'No reasoning provided')
        confidence = qwq_analysis.get('confidence', 0.5)

        # Get pair-specific signal
        pair = market_data.get('pair', 'BTC/USDT')
        coin_signals = qwq_analysis.get('coin_signals', {})
        coin_signal = coin_signals.get(pair, 'NEUTRAL')

        # Convert sentiment to signal
        signal, signal_confidence, signal_reasoning = self._sentiment_to_signal(
            sentiment, coin_signal, confidence
        )

        # Convert sentiment to numerical score
        sentiment_score = self._sentiment_to_score(sentiment)

        metadata = {
            'sentiment': sentiment,
            'sentiment_score': sentiment_score,
            'coin_signal': coin_signal,
            'qwq_reasoning': reasoning[:200],  # Truncate for brevity
            'qwq_confidence': confidence,
            'has_qwq_data': True,  # Flag for dynamic weight normalization
            'data_quality': 'high'
        }

        return self.create_signal(signal, signal_confidence, signal_reasoning, metadata)

    def _load_qwq_analysis(self) -> Dict[str, Any]:
        """Load latest QwQ-32B analysis"""
        # Try today
        today = datetime.now().strftime("%Y-%m-%d")
        cache_file = self.llm_cache_dir / f"analysis_{today}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return json.load(f)

        # Try yesterday
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        cache_file = self.llm_cache_dir / f"analysis_{yesterday}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return json.load(f)

        return None

    def _sentiment_to_signal(self, sentiment: str, coin_signal: str, confidence: float) -> tuple:
        """
        Convert sentiment to trading signal

        Returns:
            (signal, confidence, reasoning)
        """
        # Strong bullish
        if sentiment == 'BULLISH' and coin_signal == 'BUY':
            return 'BUY', 0.8, "Strong bullish sentiment + coin BUY signal"

        # Moderate bullish
        elif sentiment == 'BULLISH':
            return 'BUY', 0.6, "Bullish sentiment detected"

        # Strong bearish
        elif sentiment == 'BEARISH' and coin_signal == 'SELL':
            return 'SELL', 0.8, "Strong bearish sentiment + coin SELL signal"

        # Moderate bearish
        elif sentiment == 'BEARISH':
            return 'SELL', 0.6, "Bearish sentiment detected"

        # Neutral with coin signal
        elif sentiment == 'NEUTRAL' and coin_signal == 'BUY':
            return 'BUY', 0.5, "Neutral sentiment but coin has BUY signal"

        elif sentiment == 'NEUTRAL' and coin_signal == 'SELL':
            return 'SELL', 0.5, "Neutral sentiment but coin has SELL signal"

        # Pure neutral
        else:
            return 'HOLD', 0.4, f"Neutral sentiment ({sentiment}, {coin_signal})"

    def _sentiment_to_score(self, sentiment: str) -> float:
        """
        Convert sentiment to numerical score

        Returns:
            Score between -1.0 (very bearish) and +1.0 (very bullish)
        """
        sentiment_scores = {
            'BULLISH': 0.8,
            'NEUTRAL': 0.0,
            'BEARISH': -0.8
        }
        return sentiment_scores.get(sentiment, 0.0)
