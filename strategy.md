Master Pattern Strategy (ATS Methodology)
This strategy is based on the Forex Master Pattern and TRADE ATS framework. It focuses on identifying institutional liquidity cycles: Contraction, Expansion, and Trend.

1. Strategy Philosophy
The bot does not "guess" direction. It identifies where retail traders are likely "trapped" and enters alongside institutional money.

The Trap: A liquidity sweep (Stop Hunt) must occur before entry.

The Value: We only enter when price returns to "Fair Market Value" after a displacement.

The Middleman: We act as middlemen, buying at a discount and selling to the exit liquidity of trapped breakout traders.

2. Technical Implementation Logic
A. Phase Identification (Contraction)
We define the Contraction Box using a volatility-based range (e.g., Donchian Channels or a standard deviation-based squeeze).

Fair Market Value (FMV): The (High + Low) / 2 of the contraction range.

Requirement: Price must spend a minimum number of candles (e.g., 20) within a tight range to qualify as a "Value Zone."

B. The Liquidity Sweep (Expansion)
The bot monitors the edges of the Contraction Box.

Bullish Signal: Price spikes below the box (Stop Hunt) and quickly recovers back inside.

Bearish Signal: Price spikes above the box and quickly falls back inside.

Logic: Detect "Wicks" or "Shadows" that penetrate major support/resistance but close back within value.

C. Market Structure Shift (MSS)
After the sweep, we wait for a "Break of Structure" on the execution timeframe.

Trigger: A candle close above the most recent swing high (for Longs) or below the most recent swing low (for Shorts).

Inefficiency (FVG): The bot identifies "Fair Value Gaps"—three-candle sequences where the wicks do not overlap.

3. Entry & Exit Rules
Action	Logic
Buy Entry	(1) HTF is Bullish + (2) LTF Price sweeps below FMV + (3) Price returns to a Bullish FVG/Order Block.
Sell Entry	(1) HTF is Bearish + (2) LTF Price sweeps above FMV + (3) Price returns to a Bearish FVG/Order Block.
Stop Loss	Placed 1 ATR or 0.5% below the "Expansion Wick" (the extreme of the stop hunt).
Take Profit 1	Opposite side of the Value Zone (Targeting the initial trap's origin).
Take Profit 2	Next major liquidity pool (Previous Day High/Low).

4. Freqtrade Strategy Configuration (strategy.py snippets)
Multi-Timeframe (MTF) Setup
Python

def informative_pairs(self):
    # Use 4H as Anchor for 15M execution
    return [(pair, '4h') for pair in self.config['exchange']['pair_whitelist']]

def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
    # 1. Calculate Fair Market Value (Midpoint of 20-period range)
    dataframe['fmv'] = (dataframe['high'].rolling(20).max() + dataframe['low'].rolling(20).min()) / 2
    
    # 2. Identify Fair Value Gaps (FVG)
    dataframe['bullish_fvg'] = (dataframe['low'].shift(-1) > dataframe['high'].shift(1))
    
    # 3. Detect HTF Expansion (from 4H informative)
    informative = self.dp.get_pair_dataframe(pair=metadata['pair'], timeframe='4h')
    dataframe['htf_bias'] = ... # Logic to determine if 4H is above/below its FMV
    return dataframe
5. Risk Management (The "Pain" Rule)
Based on the ATS "Pain vs. Pleasure" principle:

Stake Amount: Use a fixed percentage (e.g., 1%) to keep emotions/drawdown low.

Stop-Loss: Hard stop is mandatory. The bot will never "hope" for a recovery.

Trailing Stop: Only activate after TP1 is hit to secure the "Middleman" profit.

6. Checklist for Deployment
[ ] Dry Run: Minimum 2 weeks to observe if the bot correctly identifies "Value."

[ ] Pairlist: Focus on high-volume pairs (BTC/USDT, ETH/USDT) where institutional "footprints" are clearest.

[ ] Timeframe: 15m for entries, 4h for bias.

Disclaimer: This strategy is an automated interpretation of the TRADE ATS methodology. Backtesting on historical data is required before live deployment.