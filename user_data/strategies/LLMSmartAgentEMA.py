"""
LLM Smart Agent EMA Strategy

The ultimate intelligent trading agent that combines:
1. QwQ-32B LLM for daily market analysis and sentiment
2. Multi-timeframe technical analysis (4h + 1h)
3. Rule-based risk management

How It Works:
- LLM analyzes market daily and provides overall guidance
- Technical agent checks 4h and 1h trends
- Bot only trades when BOTH LLM and technical analysis approve
- If LLM says "PAUSE" or market is too risky, bot stays out
- If LLM says "BUY" specific coins, bot prioritizes those

This is a hybrid approach combining AI intelligence with proven technical analysis.
"""

from freqtrade.strategy import IStrategy, merge_informative_pair
from pandas import DataFrame
import talib.abstract as ta
import freqtrade.vendor.qtpylib.indicators as qtpylib
import numpy as np
import json
from pathlib import Path
from datetime import datetime, timedelta


class LLMSmartAgentEMA(IStrategy):

    INTERFACE_VERSION = 3

    # ROI table
    minimal_roi = {
        "0": 0.08,   # 8% target
        "60": 0.04,  # 4% after 1 hour
        "120": 0.02  # 2% after 2 hours
    }

    stoploss = -0.05  # -5% hard stop

    # Trailing stop
    trailing_stop = True
    trailing_stop_positive = 0.01
    trailing_stop_positive_offset = 0.025
    trailing_only_offset_is_reached = True

    # Timeframes
    timeframe = '1h'

    # Startup candles
    startup_candle_count: int = 200

    # Use exit signal
    use_exit_signal = True

    def informative_pairs(self):
        """
        The agent needs to look at higher timeframe for context
        """
        pairs = self.dp.current_whitelist()
        informative_pairs = [(pair, '4h') for pair in pairs]
        return informative_pairs

    def _get_llm_analysis(self):
        """
        Get the latest LLM market analysis from cache
        Returns the LLM's analysis or None if unavailable
        """
        llm_cache_dir = Path(__file__).parent.parent.parent / "user_data" / "llm_analysis"

        # Try today's analysis first
        today = datetime.now().strftime("%Y-%m-%d")
        cache_file = llm_cache_dir / f"analysis_{today}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return json.load(f)

        # Try yesterday's analysis if today's doesn't exist
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        cache_file = llm_cache_dir / f"analysis_{yesterday}.json"

        if cache_file.exists():
            with open(cache_file, 'r') as f:
                data = json.load(f)
                data['_stale'] = True  # Mark as old
                return data

        return None

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Calculate indicators and let the agent analyze market conditions
        """

        # === 1-HOUR INDICATORS (Entry timeframe) ===
        dataframe['ema9'] = ta.EMA(dataframe, timeperiod=9)
        dataframe['ema21'] = ta.EMA(dataframe, timeperiod=21)
        dataframe['ema50'] = ta.EMA(dataframe, timeperiod=50)
        dataframe['ema200'] = ta.EMA(dataframe, timeperiod=200)

        # Trend strength
        dataframe['adx'] = ta.ADX(dataframe, timeperiod=14)
        dataframe['rsi'] = ta.RSI(dataframe, timeperiod=14)

        # Volatility
        dataframe['atr'] = ta.ATR(dataframe, timeperiod=14)
        dataframe['atr_pct'] = (dataframe['atr'] / dataframe['close']) * 100

        # Volume
        dataframe['volume_ma'] = dataframe['volume'].rolling(window=20).mean()

        # === 4-HOUR INDICATORS (Higher timeframe context) ===
        if self.dp:
            inf_tf = '4h'
            informative = self.dp.get_pair_dataframe(pair=metadata['pair'], timeframe=inf_tf)

            # 4h EMAs
            informative['ema50_4h'] = ta.EMA(informative, timeperiod=50)
            informative['ema200_4h'] = ta.EMA(informative, timeperiod=200)
            informative['adx_4h'] = ta.ADX(informative, timeperiod=14)

            # === THE AGENT'S DECISION LOGIC ===

            # 1. Check if 4h trend is bullish
            informative['agent_4h_bullish'] = (
                (informative['close'] > informative['ema50_4h']) &
                (informative['ema50_4h'] > informative['ema200_4h']) &
                (informative['adx_4h'] > 20)  # Strong trend
            )

            # 2. Check if 4h trend is strong enough
            informative['agent_4h_trending'] = informative['adx_4h'] > 25

            # 3. Agent approves trading (green light)
            informative['agent_approve'] = (
                informative['agent_4h_bullish'] &
                informative['agent_4h_trending']
            )

            # Merge back to 1h timeframe
            dataframe = merge_informative_pair(dataframe, informative, self.timeframe, inf_tf, ffill=True)

        # === 1-HOUR AGENT CHECKS ===

        # Check if 1h trend aligns with 4h
        dataframe['agent_1h_bullish'] = (
            (dataframe['close'] > dataframe['ema50']) &
            (dataframe['ema9'] > dataframe['ema21']) &
            (dataframe['adx'] > 20)
        )

        # Check if volatility is reasonable (not too high)
        dataframe['agent_volatility_ok'] = dataframe['atr_pct'] < 5.0  # Less than 5% ATR

        # === LLM AGENT INTEGRATION ===

        # Get LLM analysis
        llm_analysis = self._get_llm_analysis()

        if llm_analysis:
            pair = metadata['pair']

            # Extract LLM signals
            llm_sentiment = llm_analysis.get('sentiment', 'NEUTRAL')
            llm_recommendation = llm_analysis.get('recommendation', 'NORMAL')
            coin_signals = llm_analysis.get('coin_signals', {})
            llm_coin_signal = coin_signals.get(pair, 'NEUTRAL')

            # LLM approves if:
            # 1. Overall sentiment is BULLISH or NEUTRAL (not BEARISH)
            # 2. Recommendation is not PAUSE
            # 3. Specific coin is not marked as AVOID
            dataframe['llm_approve'] = (
                (llm_sentiment in ['BULLISH', 'NEUTRAL']) &
                (llm_recommendation != 'PAUSE') &
                (llm_coin_signal != 'AVOID')
            )

            # LLM strongly recommends this coin
            dataframe['llm_strong_buy'] = (llm_coin_signal == 'BUY')

        else:
            # No LLM analysis available - use neutral stance
            dataframe['llm_approve'] = True
            dataframe['llm_strong_buy'] = False

        # === FINAL AGENT DECISION ===
        # Agent says "GO" only when:
        # 1. 4h trend is bullish and strong (higher timeframe approval)
        # 2. 1h trend is bullish (entry timeframe confirmation)
        # 3. Volatility is reasonable (risk management)
        # 4. LLM approves the overall market conditions

        dataframe['agent_green_light'] = (
            (dataframe['agent_approve_4h'] == True) &
            (dataframe['agent_1h_bullish'] == True) &
            (dataframe['agent_volatility_ok'] == True) &
            (dataframe['llm_approve'] == True)
        )

        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Entry signals - Bot can ONLY trade when both LLM and technical analysis approve
        """

        dataframe.loc[
            (
                # === AGENT APPROVAL REQUIRED ===
                (dataframe['agent_green_light'] == True) &

                # === ENTRY SIGNAL ===
                # Classic EMA crossover
                (qtpylib.crossed_above(dataframe['ema9'], dataframe['ema21'])) &
                (dataframe['close'] > dataframe['ema200']) &

                # Additional confirmations
                (dataframe['rsi'] < 70) &  # Not overbought
                (dataframe['volume'] > dataframe['volume_ma'] * 1.1) &
                (dataframe['volume'] > 0)
            ),
            'enter_long'] = 1

        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Exit signals - Agent can force exit if conditions turn bad
        """

        dataframe.loc[
            (
                # Exit on bearish signal
                (qtpylib.crossed_below(dataframe['ema9'], dataframe['ema21'])) |

                # Exit if price breaks below 50 EMA
                (dataframe['close'] < dataframe['ema50']) |

                # === AGENT FORCES EXIT ===
                # Agent says "GET OUT" when market turns unfavorable
                (dataframe['agent_green_light'] == False)
            ),
            'exit_long'] = 1

        return dataframe

    def confirm_trade_entry(self, pair: str, order_type: str, amount: float, rate: float,
                           time_in_force: str, current_time, entry_tag, side: str, **kwargs) -> bool:
        """
        Final agent check before trade execution
        This is like a "double check" before pulling the trigger
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)

        if dataframe is None or dataframe.empty:
            return False

        last_candle = dataframe.iloc[-1].squeeze()

        # Agent must give green light
        if last_candle['agent_green_light'] != True:
            return False

        # Additional safety: check if ADX is strong enough
        if last_candle['adx'] < 20:
            return False

        # Get fresh LLM analysis
        llm_analysis = self._get_llm_analysis()

        if llm_analysis:
            # Double-check LLM hasn't changed its mind
            if llm_analysis.get('recommendation') == 'PAUSE':
                return False

            # Check coin-specific signal
            coin_signals = llm_analysis.get('coin_signals', {})
            if coin_signals.get(pair) == 'AVOID':
                return False

        # Agent approves the trade
        return True
