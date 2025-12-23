"""
Smart Agent EMA Strategy

An intelligent agent that:
1. Analyzes market conditions on multiple timeframes
2. Decides if conditions are favorable for trading
3. Only allows the bot to trade when the "agent" gives approval
4. Stays out of the market during unfavorable conditions

The Agent's Decision Making:
- Checks 1h trend (is it bullish, bearish, or choppy?)
- Checks 4h trend (what's the bigger picture?)
- Checks volatility (is market too chaotic?)
- Only approves trades when ALL conditions align

Think of it as a "risk manager" that protects your capital.
"""

from freqtrade.strategy import IStrategy, merge_informative_pair
from pandas import DataFrame
import talib.abstract as ta
import freqtrade.vendor.qtpylib.indicators as qtpylib
import numpy as np


class SmartAgentEMA(IStrategy):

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

        # === FINAL AGENT DECISION ===
        # Agent says "GO" only when:
        # 1. 4h trend is bullish and strong (higher timeframe approval)
        # 2. 1h trend is bullish (entry timeframe confirmation)
        # 3. Volatility is reasonable (risk management)

        dataframe['agent_green_light'] = (
            (dataframe['agent_approve_4h'] == True) &
            (dataframe['agent_1h_bullish'] == True) &
            (dataframe['agent_volatility_ok'] == True)
        )

        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Entry signals - Bot can ONLY trade when agent approves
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

        # Agent approves the trade
        return True
