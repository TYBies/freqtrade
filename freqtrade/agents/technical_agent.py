"""
Technical Analysis Agent

Generates signals based on technical indicators:
- RSI
- MACD
- Moving Averages (EMA)
- VWAP (when available)
- SMC Concepts (Market Structure, FVG, Order Blocks)
"""

from base_agent import BaseAgent, AgentSignal
from typing import Dict, Any, List
import pandas as pd
from smc_analyzer import SMCAnalyzer


class TechnicalAnalysisAgent(BaseAgent):
    """
    Technical analysis specialist agent

    Analyzes price action and indicators to generate trade signals.
    Enhanced with Smart Money Concepts (SMC).
    """

    def __init__(self):
        super().__init__("TechnicalAnalysis")
        self.rsi_oversold = 30
        self.rsi_overbought = 70
        self.rsi_moderate_oversold = 40
        self.rsi_moderate_overbought = 60
        self.smc = SMCAnalyzer()  # SMC analyzer for institutional concepts

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Analyze technical indicators and generate signal

        Args:
            market_data: Dict with keys: 'dataframe' (pandas DataFrame)

        Returns:
            AgentSignal with BUY/SELL/HOLD recommendation
        """
        # Validate input
        if not self.validate_data(market_data, ['dataframe']):
            return self.create_signal('HOLD', 0.0, "Missing required data")

        df = market_data['dataframe']

        # Get latest candle
        if df.empty:
            return self.create_signal('HOLD', 0.0, "Empty dataframe")

        last = df.iloc[-1]

        # === SMC ANALYSIS (HIGHEST PRIORITY) ===
        structure = self.smc.detect_market_structure(df)
        fvgs = self.smc.detect_fvg(df, structure['bias'])
        order_blocks = self.smc.detect_order_blocks(df, structure['bias'])
        premium_discount = self.smc.calculate_premium_discount(df, structure)

        # Calculate technical score
        signals = []
        confidence_weights = []

        # === MARKET STRUCTURE (30% weight) ===
        struct_signal, struct_confidence, struct_reason = self._analyze_structure(
            structure, premium_discount, last['close']
        )
        signals.append(struct_signal)
        confidence_weights.append((struct_confidence, 0.30))

        # === FVG & ORDER BLOCKS (20% weight) ===
        smc_signal, smc_confidence, smc_reason = self._analyze_smc_zones(
            fvgs, order_blocks, last['close'], structure['bias']
        )
        signals.append(smc_signal)
        confidence_weights.append((smc_confidence, 0.20))

        # === RSI ANALYSIS (20% weight) ===
        rsi_signal, rsi_confidence, rsi_reason = self._analyze_rsi(last)
        signals.append(rsi_signal)
        confidence_weights.append((rsi_confidence, 0.20))

        # === MACD ANALYSIS (15% weight) ===
        macd_signal, macd_confidence, macd_reason = self._analyze_macd(df)
        signals.append(macd_signal)
        confidence_weights.append((macd_confidence, 0.15))

        # === EMA ANALYSIS (15% weight) ===
        ema_signal, ema_confidence, ema_reason = self._analyze_ema(last)
        signals.append(ema_signal)
        confidence_weights.append((ema_confidence, 0.15))

        # === AGGREGATE SIGNALS ===
        final_signal, final_confidence = self._aggregate_signals(signals, confidence_weights)

        reasoning = f"SMC: {struct_reason} | {smc_reason} | RSI: {rsi_reason} | MACD: {macd_reason}"

        metadata = {
            'rsi': float(last.get('rsi', 0)),
            'macd': float(last.get('macd', 0)),
            'ema9': float(last.get('ema9', 0)),
            'ema21': float(last.get('ema21', 0)),
            'ema50': float(last.get('ema50', 0)),
            'close': float(last.get('close', 0)),
            'structure_bias': structure['bias'],
            'structure_strength': structure['structure_strength'],
            'fvg_count': len(fvgs),
            'ob_count': len(order_blocks),
            'premium_discount': premium_discount['zone']
        }

        return self.create_signal(final_signal, final_confidence, reasoning, metadata)

    def _analyze_rsi(self, candle: pd.Series) -> tuple:
        """
        Analyze RSI indicator

        Returns:
            (signal, confidence, reasoning)
        """
        rsi = candle.get('rsi', 50)

        if rsi < self.rsi_oversold:
            return 'BUY', 0.8, f"RSI oversold ({rsi:.1f})"
        elif rsi < self.rsi_moderate_oversold:
            return 'BUY', 0.5, f"RSI moderately oversold ({rsi:.1f})"
        elif rsi > self.rsi_overbought:
            return 'SELL', 0.8, f"RSI overbought ({rsi:.1f})"
        elif rsi > self.rsi_moderate_overbought:
            return 'SELL', 0.5, f"RSI moderately overbought ({rsi:.1f})"
        else:
            return 'HOLD', 0.3, f"RSI neutral ({rsi:.1f})"

    def _analyze_macd(self, df: pd.DataFrame) -> tuple:
        """
        Analyze MACD crossovers

        Returns:
            (signal, confidence, reasoning)
        """
        if len(df) < 2:
            return 'HOLD', 0.0, "Insufficient data for MACD"

        current = df.iloc[-1]
        previous = df.iloc[-2]

        macd = current.get('macd', 0)
        signal = current.get('macdsignal', 0)
        prev_macd = previous.get('macd', 0)
        prev_signal = previous.get('macdsignal', 0)

        # Bullish crossover
        if prev_macd <= prev_signal and macd > signal:
            return 'BUY', 0.7, "MACD bullish crossover"

        # Bearish crossover
        if prev_macd >= prev_signal and macd < signal:
            return 'SELL', 0.7, "MACD bearish crossover"

        # Continuation
        if macd > signal:
            return 'BUY', 0.4, "MACD above signal (bullish)"
        elif macd < signal:
            return 'SELL', 0.4, "MACD below signal (bearish)"
        else:
            return 'HOLD', 0.2, "MACD neutral"

    def _analyze_ema(self, candle: pd.Series) -> tuple:
        """
        Analyze EMA alignment and crossovers

        Returns:
            (signal, confidence, reasoning)
        """
        ema9 = candle.get('ema9', 0)
        ema21 = candle.get('ema21', 0)
        ema50 = candle.get('ema50', 0)
        close = candle.get('close', 0)

        # Strong bullish: All EMAs aligned + price above all
        if ema9 > ema21 > ema50 and close > ema9:
            return 'BUY', 0.9, "Strong bullish EMA alignment"

        # Moderate bullish: Price above EMA50
        if close > ema50:
            return 'BUY', 0.6, "Price above EMA50 (bullish)"

        # Strong bearish: All EMAs aligned bearish
        if ema9 < ema21 < ema50 and close < ema9:
            return 'SELL', 0.9, "Strong bearish EMA alignment"

        # Moderate bearish: Price below EMA50
        if close < ema50:
            return 'SELL', 0.6, "Price below EMA50 (bearish)"

        return 'HOLD', 0.3, "EMA mixed signals"

    def _aggregate_signals(self, signals: list, confidence_weights: list) -> tuple:
        """
        Aggregate multiple signals with weighted confidence

        Args:
            signals: List of 'BUY', 'SELL', 'HOLD' signals
            confidence_weights: List of (confidence, weight) tuples

        Returns:
            (final_signal, final_confidence)
        """
        # Count votes
        buy_score = 0
        sell_score = 0
        hold_score = 0

        for signal, (confidence, weight) in zip(signals, confidence_weights):
            weighted_confidence = confidence * weight

            if signal == 'BUY':
                buy_score += weighted_confidence
            elif signal == 'SELL':
                sell_score += weighted_confidence
            else:
                hold_score += weighted_confidence

        # Determine final signal
        max_score = max(buy_score, sell_score, hold_score)

        if max_score == buy_score:
            return 'BUY', buy_score
        elif max_score == sell_score:
            return 'SELL', sell_score
        else:
            return 'HOLD', hold_score

    def _analyze_structure(self, structure: Dict, premium_discount: Dict, current_price: float) -> tuple:
        """
        Analyze market structure for directional bias

        Returns:
            (signal, confidence, reasoning)
        """
        bias = structure['bias']
        strength = structure['structure_strength']
        last_bos = structure['last_bos']
        last_choch = structure['last_choch']

        # ChoCh (Change of Character) indicates potential reversal - lower confidence
        if last_choch:
            confidence = strength * 0.6  # Reduced confidence during structure change
            if last_choch == 'BULLISH':
                return 'BUY', confidence, f"ChoCh to bullish (weak {strength:.0%})"
            else:
                return 'SELL', confidence, f"ChoCh to bearish (weak {strength:.0%})"

        # BOS (Break of Structure) confirms trend continuation - higher confidence
        if last_bos:
            confidence = strength * 0.9
            if last_bos == 'BULLISH':
                # Only buy in discount zone
                if premium_discount['zone'] == 'DISCOUNT':
                    return 'BUY', confidence, f"BOS bullish + discount ({strength:.0%})"
                else:
                    return 'HOLD', confidence * 0.5, f"BOS bullish but premium zone"
            else:
                # Only sell in premium zone
                if premium_discount['zone'] == 'PREMIUM':
                    return 'SELL', confidence, f"BOS bearish + premium ({strength:.0%})"
                else:
                    return 'HOLD', confidence * 0.5, f"BOS bearish but discount zone"

        # No BOS/ChoCh - use pure structure bias
        if bias == 'BULLISH':
            if premium_discount['zone'] == 'DISCOUNT':
                return 'BUY', strength * 0.7, f"Bullish structure in discount ({strength:.0%})"
            else:
                return 'HOLD', strength * 0.4, f"Bullish but premium zone"
        elif bias == 'BEARISH':
            if premium_discount['zone'] == 'PREMIUM':
                return 'SELL', strength * 0.7, f"Bearish structure in premium ({strength:.0%})"
            else:
                return 'HOLD', strength * 0.4, f"Bearish but discount zone"
        else:
            return 'HOLD', 0.3, "Neutral structure"

    def _analyze_smc_zones(self, fvgs: List[Dict], order_blocks: List[Dict],
                           current_price: float, structure_bias: str) -> tuple:
        """
        Analyze FVG and Order Block zones for entry signals

        Returns:
            (signal, confidence, reasoning)
        """
        # Check if price is near FVG
        near_fvg = False
        fvg_type = None
        for fvg in fvgs:
            # Check if current price is within or near FVG
            if fvg['bottom'] <= current_price <= fvg['top']:
                near_fvg = True
                fvg_type = fvg['type']
                break
            # Check if price is within 0.5% of FVG
            distance = min(
                abs(current_price - fvg['bottom']) / current_price,
                abs(current_price - fvg['top']) / current_price
            )
            if distance < 0.005:  # Within 0.5%
                near_fvg = True
                fvg_type = fvg['type']
                break

        # Check if price is near Order Block
        near_ob = False
        ob_type = None
        for ob in order_blocks:
            if ob['bottom'] <= current_price <= ob['top']:
                near_ob = True
                ob_type = ob['type']
                break
            # Check if price is within 0.5% of OB
            distance = min(
                abs(current_price - ob['bottom']) / current_price,
                abs(current_price - ob['top']) / current_price
            )
            if distance < 0.005:
                near_ob = True
                ob_type = ob['type']
                break

        # HIGH QUALITY SETUP: Price in FVG + Order Block
        if near_fvg and near_ob:
            if fvg_type == 'bullish' and ob_type == 'bullish' and structure_bias == 'BULLISH':
                return 'BUY', 0.9, "FVG + OB confluence (bullish)"
            elif fvg_type == 'bearish' and ob_type == 'bearish' and structure_bias == 'BEARISH':
                return 'SELL', 0.9, "FVG + OB confluence (bearish)"
            else:
                return 'HOLD', 0.3, "FVG/OB conflict"

        # GOOD SETUP: Price in FVG
        if near_fvg:
            if fvg_type == 'bullish' and structure_bias == 'BULLISH':
                return 'BUY', 0.7, f"In bullish FVG ({len(fvgs)} total)"
            elif fvg_type == 'bearish' and structure_bias == 'BEARISH':
                return 'SELL', 0.7, f"In bearish FVG ({len(fvgs)} total)"
            else:
                return 'HOLD', 0.3, "FVG against structure"

        # MODERATE SETUP: Price near Order Block
        if near_ob:
            if ob_type == 'bullish' and structure_bias == 'BULLISH':
                return 'BUY', 0.6, f"Near bullish OB ({len(order_blocks)} total)"
            elif ob_type == 'bearish' and structure_bias == 'BEARISH':
                return 'SELL', 0.6, f"Near bearish OB ({len(order_blocks)} total)"
            else:
                return 'HOLD', 0.3, "OB against structure"

        # No SMC zones nearby
        return 'HOLD', 0.2, "No FVG/OB zones"
