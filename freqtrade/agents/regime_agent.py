"""
Market Regime Agent

Detects market regimes using QwQ-32B LLM:
- TRENDING_UP
- TRENDING_DOWN
- SIDEWAYS
- VOLATILE

Provides risk multiplier based on regime.
"""

from base_agent import BaseAgent, AgentSignal
from typing import Dict, Any
from pathlib import Path
import json
from datetime import datetime, timedelta


class MarketRegimeAgent(BaseAgent):
    """
    Market regime detection specialist

    Uses QwQ-32B analysis to detect market conditions and adjust risk.
    """

    def __init__(self):
        super().__init__("MarketRegime")
        self.llm_cache_dir = Path(__file__).parent.parent / "user_data" / "llm_analysis"

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Multi-timeframe regime detection:
        - Daily: QwQ macro bias
        - 4H: Trend direction
        - 1H: Entry confirmation
        - 15min: Execution (handled by Technical agent)

        Args:
            market_data: Dict with keys: 'pair', 'dataframe' (with 4h_ and 1h_ columns)

        Returns:
            AgentSignal with multi-timeframe regime analysis
        """
        pair = market_data.get('pair', 'BTC/USDT')

        # === DAILY BIAS (QwQ) ===
        qwq_analysis = self._load_qwq_analysis()
        if not qwq_analysis:
            return self.create_signal(
                'HOLD',
                0.3,
                "No QwQ analysis - no daily bias available",
                metadata={
                    'regime': 'UNKNOWN',
                    'risk_multiplier': 0.5,
                    'has_qwq_data': False,
                    'data_quality': 'fallback',
                    'mtf_alignment': 'NONE'
                }
            )

        daily_regime = qwq_analysis.get('market_regime', 'SIDEWAYS')
        daily_sentiment = qwq_analysis.get('sentiment', 'NEUTRAL')
        risk_level = qwq_analysis.get('risk_level', 'MEDIUM')
        recommendation = qwq_analysis.get('recommendation', 'NORMAL')
        qwq_confidence = qwq_analysis.get('confidence', 0.5)

        # Block trading if daily conditions unfavorable
        if recommendation == 'PAUSE':
            return self.create_signal(
                'HOLD', 0.9, "QwQ daily analysis: PAUSE - unfavorable conditions",
                metadata={
                    'regime': daily_regime,
                    'risk_multiplier': 0.3,
                    'has_qwq_data': True,
                    'mtf_alignment': 'BLOCKED',
                    'daily_bias': 'PAUSE'
                }
            )

        # === 4H TREND DIRECTION ===
        dataframe = market_data.get('dataframe')

        # DEBUG: Check if dataframe has MTF data
        if dataframe is not None and len(dataframe) > 0:
            cols = dataframe.columns.tolist()
            has_4h = any('_4h' in str(c) for c in cols)
            has_1h = any('_1h' in str(c) for c in cols)
            self.logger.info(f"[MTF DEBUG] Dataframe columns: has_4h={has_4h}, has_1h={has_1h}, total_cols={len(cols)}")
        else:
            self.logger.warning(f"[MTF DEBUG] No dataframe or empty dataframe!")

        trend_4h, trend_4h_strength = self._analyze_4h_trend(dataframe)

        # === 1H CONFIRMATION ===
        confirmation_1h, conf_1h_strength = self._analyze_1h_confirmation(dataframe)

        # === MULTI-TIMEFRAME ALIGNMENT ===
        alignment_result = self._check_timeframe_alignment(
            daily_regime, daily_sentiment, trend_4h, confirmation_1h
        )

        # DEBUG: Log MTF results
        self.logger.info(f"[MTF] Daily: {daily_regime}, 4H: {trend_4h} ({trend_4h_strength:.2f}), 1H: {confirmation_1h} ({conf_1h_strength:.2f}), Alignment: {alignment_result}")

        # Calculate final signal
        signal, signal_confidence, reasoning = self._build_mtf_signal(
            daily_regime, daily_sentiment, trend_4h, confirmation_1h,
            trend_4h_strength, conf_1h_strength, alignment_result, qwq_confidence
        )

        # DEBUG: Log final signal
        self.logger.info(f"[MTF] Signal: {signal} @ {signal_confidence:.2f} - {reasoning}")

        # Calculate risk multiplier
        risk_multiplier = self._calculate_risk_multiplier(daily_regime, risk_level)

        # Reduce risk if timeframes not aligned
        if alignment_result != 'FULL':
            risk_multiplier *= 0.7

        metadata = {
            'regime': daily_regime,
            'sentiment': daily_sentiment,
            'risk_level': risk_level,
            'risk_multiplier': risk_multiplier,
            'qwq_confidence': qwq_confidence,
            'has_qwq_data': True,
            'data_quality': 'high',
            # Multi-timeframe data
            'daily_bias': daily_regime,
            'trend_4h': trend_4h,
            'trend_4h_strength': trend_4h_strength,
            'confirmation_1h': confirmation_1h,
            'conf_1h_strength': conf_1h_strength,
            'mtf_alignment': alignment_result
        }

        return self.create_signal(signal, signal_confidence, reasoning, metadata)

    def _load_qwq_analysis(self) -> Dict[str, Any]:
        """
        Load latest QwQ-32B analysis from cache

        Returns:
            Analysis dictionary or None
        """
        # Try today's analysis
        today = datetime.now().strftime("%Y-%m-%d")
        cache_file = self.llm_cache_dir / f"analysis_{today}.json"

        self.logger.info(f"Looking for QwQ analysis at: {cache_file}")

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return json.load(f)

        # Try yesterday's
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        cache_file = self.llm_cache_dir / f"analysis_{yesterday}.json"

        if cache_file.exists():
            self.logger.warning("Using yesterday's QwQ analysis - today's not available")
            with open(cache_file, 'r') as f:
                return json.load(f)

        # Try 2 days ago
        two_days_ago = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")
        cache_file = self.llm_cache_dir / f"analysis_{two_days_ago}.json"

        if cache_file.exists():
            self.logger.warning("Using 2-day-old QwQ analysis")
            with open(cache_file, 'r') as f:
                return json.load(f)

        self.logger.error("No recent QwQ analysis found")
        return None

    def _regime_to_signal(self, regime: str, sentiment: str, risk_level: str,
                         recommendation: str, coin_signal: str) -> tuple:
        """
        Convert regime analysis to trading signal

        Returns:
            (signal, confidence, reasoning)
        """
        # Block trading if PAUSE or AVOID
        if recommendation == 'PAUSE':
            return 'HOLD', 0.9, "QwQ recommends PAUSE - market conditions unfavorable"

        if coin_signal == 'AVOID':
            return 'HOLD', 0.9, "QwQ signals AVOID for this coin"

        # Generate signal based on regime
        if regime == 'TRENDING_UP' and sentiment in ['BULLISH', 'NEUTRAL']:
            if coin_signal == 'BUY':
                return 'BUY', 0.85, f"{regime} + {sentiment} + coin BUY signal"
            else:
                return 'BUY', 0.65, f"{regime} regime detected - trend-following favorable"

        elif regime == 'TRENDING_DOWN':
            if coin_signal == 'SELL':
                return 'SELL', 0.7, f"{regime} + {sentiment} - avoid longs"
            elif sentiment == 'BEARISH':
                return 'HOLD', 0.8, f"{regime} + BEARISH - defensive stance"
            else:
                return 'HOLD', 0.6, f"{regime} - mean reversion opportunities only"

        elif regime == 'SIDEWAYS':
            if coin_signal == 'BUY':
                return 'BUY', 0.6, f"{regime} + coin BUY - range trading"
            elif coin_signal == 'SELL':
                return 'SELL', 0.6, f"{regime} + coin SELL - range trading"
            else:
                return 'HOLD', 0.5, f"{regime} - range-bound, wait for clear signals"

        elif regime == 'VOLATILE':
            if risk_level == 'HIGH':
                return 'HOLD', 0.9, f"{regime} + HIGH risk - capital preservation mode"
            else:
                return 'HOLD', 0.7, f"{regime} - reduced position sizes recommended"

        # Default
        return 'HOLD', 0.5, f"Regime: {regime}, Sentiment: {sentiment} - neutral stance"

    def _calculate_risk_multiplier(self, regime: str, risk_level: str) -> float:
        """
        Calculate risk multiplier based on regime and risk level

        Returns:
            Float between 0.25 and 1.5
        """
        # Base multiplier from regime
        regime_multipliers = {
            'TRENDING_UP': 1.2,      # Favorable - increase size
            'SIDEWAYS': 0.8,         # Cautious - reduce size
            'TRENDING_DOWN': 0.6,    # Defensive - small size
            'VOLATILE': 0.4          # Very defensive - tiny size
        }

        base = regime_multipliers.get(regime, 0.8)

        # Adjust for risk level
        risk_adjustments = {
            'LOW': 1.2,
            'MEDIUM': 1.0,
            'HIGH': 0.7
        }

        adjustment = risk_adjustments.get(risk_level, 1.0)

        # Calculate final multiplier (clamped to reasonable range)
        multiplier = base * adjustment
        return max(0.25, min(1.5, multiplier))

    def _analyze_4h_trend(self, dataframe) -> tuple:
        """
        Analyze 4H trend direction

        Returns:
            (trend_direction, strength) - e.g. ('UP', 0.8)
        """
        if dataframe is None or len(dataframe) == 0:
            return 'UNKNOWN', 0.0

        try:
            # Get latest 4H candle data (merged into 15min dataframe)
            last_row = dataframe.iloc[-1]

            ema_20 = last_row.get('ema_20_4h', 0)
            ema_50 = last_row.get('ema_50_4h', 0)
            ema_200 = last_row.get('ema_200_4h', 0)
            close = last_row.get('close_4h', 0)
            rsi = last_row.get('rsi_4h', 50)
            macd = last_row.get('macd_4h', 0)
            macd_signal = last_row.get('macdsignal_4h', 0)

            # Check for missing data
            if ema_20 == 0 or ema_50 == 0:
                return 'UNKNOWN', 0.0

            # Trend determination
            trend_score = 0.0

            # EMA alignment (strong indicator)
            if ema_20 > ema_50 > ema_200:
                trend_score += 0.4
                trend = 'UP'
            elif ema_20 < ema_50 < ema_200:
                trend_score -= 0.4
                trend = 'DOWN'
            elif ema_20 > ema_50:
                trend_score += 0.2
                trend = 'UP'
            elif ema_20 < ema_50:
                trend_score -= 0.2
                trend = 'DOWN'
            else:
                trend = 'SIDEWAYS'

            # Price vs EMA
            if close > ema_50:
                trend_score += 0.2
            elif close < ema_50:
                trend_score -= 0.2

            # MACD confirmation
            if macd > macd_signal:
                trend_score += 0.2
            elif macd < macd_signal:
                trend_score -= 0.2

            # RSI confirmation (not overextended)
            if 40 < rsi < 70 and trend_score > 0:
                trend_score += 0.1
            elif 30 < rsi < 60 and trend_score < 0:
                trend_score += 0.1

            # Determine final trend
            if trend_score > 0.3:
                return 'UP', min(abs(trend_score), 0.9)
            elif trend_score < -0.3:
                return 'DOWN', min(abs(trend_score), 0.9)
            else:
                return 'SIDEWAYS', 0.4

        except Exception as e:
            self.logger.error(f"Error analyzing 4H trend: {e}")
            return 'UNKNOWN', 0.0

    def _analyze_1h_confirmation(self, dataframe) -> tuple:
        """
        Analyze 1H for entry zone confirmation

        Returns:
            (confirmation, strength) - e.g. ('BULLISH', 0.7)
        """
        if dataframe is None or len(dataframe) == 0:
            return 'NEUTRAL', 0.0

        try:
            last_row = dataframe.iloc[-1]

            ema_20 = last_row.get('ema_20_1h', 0)
            ema_50 = last_row.get('ema_50_1h', 0)
            close = last_row.get('close_1h', 0)
            rsi = last_row.get('rsi_1h', 50)
            macd = last_row.get('macd_1h', 0)
            macd_signal = last_row.get('macdsignal_1h', 0)

            if ema_20 == 0 or close == 0:
                return 'NEUTRAL', 0.0

            conf_score = 0.0

            # EMA alignment
            if ema_20 > ema_50 and close > ema_20:
                conf_score += 0.4
                confirmation = 'BULLISH'
            elif ema_20 < ema_50 and close < ema_20:
                conf_score -= 0.4
                confirmation = 'BEARISH'
            else:
                confirmation = 'NEUTRAL'

            # MACD
            if macd > macd_signal and macd > 0:
                conf_score += 0.3
            elif macd < macd_signal and macd < 0:
                conf_score -= 0.3

            # RSI (looking for entry zones, not extremes)
            if 35 < rsi < 65:  # Healthy range
                conf_score += 0.2

            # Final determination
            if conf_score > 0.4:
                return 'BULLISH', min(abs(conf_score), 0.9)
            elif conf_score < -0.4:
                return 'BEARISH', min(abs(conf_score), 0.9)
            else:
                return 'NEUTRAL', 0.3

        except Exception as e:
            self.logger.error(f"Error analyzing 1H confirmation: {e}")
            return 'NEUTRAL', 0.0

    def _check_timeframe_alignment(self, daily_regime, daily_sentiment,
                                   trend_4h, confirmation_1h) -> str:
        """
        Check if all timeframes are aligned

        Returns:
            'FULL', 'PARTIAL', or 'NONE'
        """
        bullish_count = 0
        bearish_count = 0

        # Daily
        if daily_regime == 'TRENDING_UP' or daily_sentiment == 'BULLISH':
            bullish_count += 1
        elif daily_regime == 'TRENDING_DOWN' or daily_sentiment == 'BEARISH':
            bearish_count += 1

        # 4H
        if trend_4h == 'UP':
            bullish_count += 1
        elif trend_4h == 'DOWN':
            bearish_count += 1

        # 1H
        if confirmation_1h == 'BULLISH':
            bullish_count += 1
        elif confirmation_1h == 'BEARISH':
            bearish_count += 1

        # Full alignment: all 3 agree
        if bullish_count >= 3:
            return 'FULL_BULLISH'
        elif bearish_count >= 3:
            return 'FULL_BEARISH'
        # Partial: 2 out of 3
        elif bullish_count >= 2:
            return 'PARTIAL_BULLISH'
        elif bearish_count >= 2:
            return 'PARTIAL_BEARISH'
        else:
            return 'NONE'

    def _build_mtf_signal(self, daily_regime, daily_sentiment, trend_4h,
                         confirmation_1h, trend_4h_strength, conf_1h_strength,
                         alignment, qwq_confidence) -> tuple:
        """
        Build final signal from multi-timeframe analysis

        Returns:
            (signal, confidence, reasoning)
        """
        # FULL alignment - strong signal
        if alignment == 'FULL_BULLISH':
            confidence = 0.75 + (trend_4h_strength * 0.1) + (conf_1h_strength * 0.1)
            confidence = min(confidence, 0.95)
            reasoning = f"MTF FULL ALIGN: Daily {daily_regime}, 4H {trend_4h}, 1H {confirmation_1h}"
            return 'BUY', confidence, reasoning

        elif alignment == 'FULL_BEARISH':
            confidence = 0.75 + (trend_4h_strength * 0.1) + (conf_1h_strength * 0.1)
            confidence = min(confidence, 0.95)
            reasoning = f"MTF FULL BEARISH: Daily {daily_regime}, 4H {trend_4h}, 1H {confirmation_1h} - SHORT SIGNAL"
            return 'SELL', confidence, reasoning

        # PARTIAL alignment - moderate signal
        elif alignment == 'PARTIAL_BULLISH':
            if trend_4h == 'UP' and confirmation_1h == 'BULLISH':
                # 4H and 1H agree, even if daily neutral
                confidence = 0.60 + (trend_4h_strength * 0.1)
                confidence = min(confidence, 0.75)
                reasoning = f"MTF PARTIAL: 4H {trend_4h} + 1H {confirmation_1h} aligned (Daily {daily_regime})"
                return 'BUY', confidence, reasoning
            else:
                confidence = 0.50
                reasoning = f"MTF PARTIAL: Mixed signals - Daily {daily_regime}, 4H {trend_4h}, 1H {confirmation_1h}"
                return 'HOLD', confidence, reasoning

        elif alignment == 'PARTIAL_BEARISH':
            if trend_4h == 'DOWN' and confirmation_1h == 'BEARISH':
                # 4H and 1H agree bearish, even if daily neutral
                confidence = 0.60 + (trend_4h_strength * 0.1)
                confidence = min(confidence, 0.75)
                reasoning = f"MTF PARTIAL BEARISH: 4H {trend_4h} + 1H {confirmation_1h} aligned (Daily {daily_regime}) - SHORT SIGNAL"
                return 'SELL', confidence, reasoning
            else:
                confidence = 0.50
                reasoning = f"MTF PARTIAL BEARISH: Mixed signals - Daily {daily_regime}, 4H {trend_4h}, 1H {confirmation_1h}"
                return 'HOLD', confidence, reasoning

        # NO alignment - hold
        else:
            confidence = 0.40
            reasoning = f"MTF NO ALIGN: Daily {daily_regime}, 4H {trend_4h}, 1H {confirmation_1h} - conflicting signals"
            return 'HOLD', confidence, reasoning
