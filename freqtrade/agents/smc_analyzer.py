"""
Smart Money Concepts (SMC) Analyzer

Implements institutional trading concepts:
1. Market Structure (BOS/ChoCh)
2. Fair Value Gaps (FVG)
3. Order Blocks (OB)
4. Premium/Discount Zones
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class SMCAnalyzer:
    """
    Smart Money Concepts analyzer for institutional-level price action
    """

    def __init__(self):
        self.swing_lookback = 5  # Candles to look back for swing points
        self.fvg_min_gap = 0.001  # Minimum 0.1% gap to qualify as FVG
        self.ob_lookback = 20  # Candles to look back for order blocks

    def detect_market_structure(self, df: pd.DataFrame) -> Dict:
        """
        Detect market structure: Higher Highs (HH), Higher Lows (HL), etc.
        Returns directional bias based on structure

        Returns:
            {
                'bias': 'BULLISH' | 'BEARISH' | 'NEUTRAL',
                'last_bos': 'BULLISH' | 'BEARISH' | None,
                'last_choch': 'BULLISH' | 'BEARISH' | None,
                'structure_strength': 0.0-1.0,
                'swing_highs': [...],
                'swing_lows': [...]
            }
        """
        if len(df) < self.swing_lookback * 2:
            return self._default_structure()

        # Detect swing highs and lows
        swing_highs = self._find_swing_highs(df)
        swing_lows = self._find_swing_lows(df)

        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return self._default_structure()

        # Determine structure bias
        bias, strength = self._determine_structure_bias(swing_highs, swing_lows)

        # Detect BOS (Break of Structure) and ChoCh (Change of Character)
        last_bos = self._detect_bos(df, swing_highs, swing_lows, bias)
        last_choch = self._detect_choch(df, swing_highs, swing_lows, bias)

        return {
            'bias': bias,
            'last_bos': last_bos,
            'last_choch': last_choch,
            'structure_strength': strength,
            'swing_highs': swing_highs,
            'swing_lows': swing_lows,
            'reasoning': self._build_structure_reasoning(bias, last_bos, last_choch, strength)
        }

    def detect_fvg(self, df: pd.DataFrame, structure_bias: str) -> List[Dict]:
        """
        Detect Fair Value Gaps (imbalances)

        FVG = 3-candle pattern where:
        - Bullish FVG: candle[0].high < candle[2].low (gap up)
        - Bearish FVG: candle[0].low > candle[2].high (gap down)

        Returns list of active FVGs that haven't been filled
        """
        if len(df) < 50:
            return []

        fvgs = []

        # Look back through recent candles
        for i in range(len(df) - 3, max(len(df) - 50, 2), -1):
            candle_0 = df.iloc[i - 2]
            candle_1 = df.iloc[i - 1]
            candle_2 = df.iloc[i]

            # Bullish FVG (gap up)
            if candle_0['high'] < candle_2['low']:
                gap_size = (candle_2['low'] - candle_0['high']) / candle_0['high']
                if gap_size >= self.fvg_min_gap:
                    # Check if gap still unfilled
                    filled = self._is_fvg_filled(df, i, candle_0['high'], candle_2['low'], 'bullish')
                    if not filled and structure_bias == 'BULLISH':
                        fvgs.append({
                            'type': 'bullish',
                            'top': candle_2['low'],
                            'bottom': candle_0['high'],
                            'index': i,
                            'size_pct': gap_size * 100,
                            'filled': False
                        })

            # Bearish FVG (gap down)
            elif candle_0['low'] > candle_2['high']:
                gap_size = (candle_0['low'] - candle_2['high']) / candle_2['high']
                if gap_size >= self.fvg_min_gap:
                    filled = self._is_fvg_filled(df, i, candle_2['high'], candle_0['low'], 'bearish')
                    if not filled and structure_bias == 'BEARISH':
                        fvgs.append({
                            'type': 'bearish',
                            'top': candle_0['low'],
                            'bottom': candle_2['high'],
                            'index': i,
                            'size_pct': gap_size * 100,
                            'filled': False
                        })

        return fvgs[:3]  # Return top 3 most recent unfilled FVGs

    def detect_order_blocks(self, df: pd.DataFrame, structure_bias: str) -> List[Dict]:
        """
        Detect Order Blocks (last bullish candle before bearish move, or vice versa)

        Order Block = institutional accumulation/distribution zone
        """
        if len(df) < self.ob_lookback:
            return []

        order_blocks = []

        # Look for strong moves followed by reversals
        for i in range(len(df) - self.ob_lookback, len(df) - 5):
            candle = df.iloc[i]
            next_candles = df.iloc[i+1:i+6]

            # Bullish Order Block (last down candle before strong up move)
            if structure_bias == 'BULLISH':
                if candle['close'] < candle['open']:  # Bearish candle
                    # Check if followed by strong bullish move
                    strong_move_up = (next_candles['close'] > next_candles['open']).sum() >= 3
                    if strong_move_up:
                        order_blocks.append({
                            'type': 'bullish',
                            'top': max(candle['open'], candle['close']),
                            'bottom': min(candle['open'], candle['close']),
                            'index': i,
                            'strength': self._calculate_ob_strength(candle, next_candles)
                        })

            # Bearish Order Block (last up candle before strong down move)
            elif structure_bias == 'BEARISH':
                if candle['close'] > candle['open']:  # Bullish candle
                    # Check if followed by strong bearish move
                    strong_move_down = (next_candles['close'] < next_candles['open']).sum() >= 3
                    if strong_move_down:
                        order_blocks.append({
                            'type': 'bearish',
                            'top': max(candle['open'], candle['close']),
                            'bottom': min(candle['open'], candle['close']),
                            'index': i,
                            'strength': self._calculate_ob_strength(candle, next_candles)
                        })

        # Return strongest order blocks
        order_blocks.sort(key=lambda x: x['strength'], reverse=True)
        return order_blocks[:2]

    def calculate_premium_discount(self, df: pd.DataFrame, structure: Dict) -> Dict:
        """
        Calculate if current price is in premium (upper 50%) or discount (lower 50%)
        based on recent swing high/low
        """
        if not structure['swing_highs'] or not structure['swing_lows']:
            return {'zone': 'NEUTRAL', 'level': 0.5}

        recent_high = max([h['price'] for h in structure['swing_highs'][-2:]])
        recent_low = min([l['price'] for l in structure['swing_lows'][-2:]])
        current_price = df.iloc[-1]['close']

        range_size = recent_high - recent_low
        if range_size == 0:
            return {'zone': 'NEUTRAL', 'level': 0.5}

        level = (current_price - recent_low) / range_size

        if level > 0.5:
            zone = 'PREMIUM'
        elif level < 0.5:
            zone = 'DISCOUNT'
        else:
            zone = 'EQUILIBRIUM'

        return {
            'zone': zone,
            'level': level,
            'high': recent_high,
            'low': recent_low,
            'current': current_price
        }

    # ===== HELPER METHODS =====

    def _find_swing_highs(self, df: pd.DataFrame) -> List[Dict]:
        """Find swing high points (local peaks)"""
        swing_highs = []

        for i in range(self.swing_lookback, len(df) - self.swing_lookback):
            is_swing_high = True
            current_high = df.iloc[i]['high']

            # Check if highest in lookback window
            for j in range(i - self.swing_lookback, i + self.swing_lookback + 1):
                if j != i and df.iloc[j]['high'] >= current_high:
                    is_swing_high = False
                    break

            if is_swing_high:
                swing_highs.append({
                    'index': i,
                    'price': current_high,
                    'time': df.iloc[i].get('date', i)
                })

        return swing_highs

    def _find_swing_lows(self, df: pd.DataFrame) -> List[Dict]:
        """Find swing low points (local troughs)"""
        swing_lows = []

        for i in range(self.swing_lookback, len(df) - self.swing_lookback):
            is_swing_low = True
            current_low = df.iloc[i]['low']

            # Check if lowest in lookback window
            for j in range(i - self.swing_lookback, i + self.swing_lookback + 1):
                if j != i and df.iloc[j]['low'] <= current_low:
                    is_swing_low = False
                    break

            if is_swing_low:
                swing_lows.append({
                    'index': i,
                    'price': current_low,
                    'time': df.iloc[i].get('date', i)
                })

        return swing_lows

    def _determine_structure_bias(self, swing_highs: List[Dict], swing_lows: List[Dict]) -> Tuple[str, float]:
        """
        Determine if market is making HH/HL (bullish) or LH/LL (bearish)
        """
        if len(swing_highs) < 2 or len(swing_lows) < 2:
            return 'NEUTRAL', 0.5

        # Check last 2 swing highs
        recent_highs = swing_highs[-2:]
        hh = recent_highs[-1]['price'] > recent_highs[-2]['price']  # Higher High

        # Check last 2 swing lows
        recent_lows = swing_lows[-2:]
        hl = recent_lows[-1]['price'] > recent_lows[-2]['price']  # Higher Low
        ll = recent_lows[-1]['price'] < recent_lows[-2]['price']  # Lower Low

        # Check last 2 swing highs for LH
        lh = recent_highs[-1]['price'] < recent_highs[-2]['price']  # Lower High

        # Bullish structure: HH + HL
        if hh and hl:
            strength = 0.8
            return 'BULLISH', strength

        # Bearish structure: LH + LL
        if lh and ll:
            strength = 0.8
            return 'BEARISH', strength

        # Mixed structure
        return 'NEUTRAL', 0.5

    def _detect_bos(self, df: pd.DataFrame, swing_highs: List[Dict],
                    swing_lows: List[Dict], current_bias: str) -> Optional[str]:
        """
        Detect Break of Structure (price breaks previous swing high/low in direction of trend)
        """
        if len(df) < 10:
            return None

        current_price = df.iloc[-1]['close']

        if current_bias == 'BULLISH' and swing_highs:
            # Check if broke previous swing high
            recent_high = swing_highs[-1]['price']
            if current_price > recent_high:
                return 'BULLISH'

        elif current_bias == 'BEARISH' and swing_lows:
            # Check if broke previous swing low
            recent_low = swing_lows[-1]['price']
            if current_price < recent_low:
                return 'BEARISH'

        return None

    def _detect_choch(self, df: pd.DataFrame, swing_highs: List[Dict],
                      swing_lows: List[Dict], current_bias: str) -> Optional[str]:
        """
        Detect Change of Character (price breaks structure in opposite direction)
        """
        if len(df) < 10:
            return None

        current_price = df.iloc[-1]['close']

        if current_bias == 'BULLISH' and swing_lows:
            # Check if broke previous swing low (change to bearish)
            recent_low = swing_lows[-1]['price']
            if current_price < recent_low:
                return 'BEARISH'

        elif current_bias == 'BEARISH' and swing_highs:
            # Check if broke previous swing high (change to bullish)
            recent_high = swing_highs[-1]['price']
            if current_price > recent_high:
                return 'BULLISH'

        return None

    def _is_fvg_filled(self, df: pd.DataFrame, fvg_index: int,
                       gap_bottom: float, gap_top: float, fvg_type: str) -> bool:
        """Check if FVG has been filled by price returning to the gap"""
        if fvg_index >= len(df) - 1:
            return False

        # Check candles after FVG formation
        for i in range(fvg_index + 1, len(df)):
            candle_low = df.iloc[i]['low']
            candle_high = df.iloc[i]['high']

            # Bullish FVG filled if price drops back into gap
            if fvg_type == 'bullish' and candle_low <= gap_bottom:
                return True

            # Bearish FVG filled if price rises back into gap
            if fvg_type == 'bearish' and candle_high >= gap_top:
                return True

        return False

    def _calculate_ob_strength(self, ob_candle: pd.Series, next_candles: pd.DataFrame) -> float:
        """Calculate order block strength based on reaction"""
        # Measure strength of move after OB
        ob_range = abs(ob_candle['high'] - ob_candle['low'])
        reaction_range = abs(next_candles['high'].max() - next_candles['low'].min())

        if ob_range == 0:
            return 0.5

        strength = min(reaction_range / ob_range, 2.0) / 2.0  # Normalize to 0-1
        return strength

    def _build_structure_reasoning(self, bias: str, last_bos: Optional[str],
                                   last_choch: Optional[str], strength: float) -> str:
        """Build human-readable reasoning for structure analysis"""
        parts = []

        if bias == 'BULLISH':
            parts.append("HH/HL structure (bullish)")
        elif bias == 'BEARISH':
            parts.append("LH/LL structure (bearish)")
        else:
            parts.append("No clear structure")

        if last_bos:
            parts.append(f"BOS {last_bos}")

        if last_choch:
            parts.append(f"ChoCh to {last_choch}")

        parts.append(f"strength: {strength:.0%}")

        return " | ".join(parts)

    def _default_structure(self) -> Dict:
        """Return default structure when insufficient data"""
        return {
            'bias': 'NEUTRAL',
            'last_bos': None,
            'last_choch': None,
            'structure_strength': 0.5,
            'swing_highs': [],
            'swing_lows': [],
            'reasoning': 'Insufficient data for structure analysis'
        }
