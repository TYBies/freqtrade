"""
Multi-Agent Trading Strategy

Implements PRD v1.0 multi-agent architecture in Freqtrade.

Architecture:
1. Technical Analysis Agent → RSI, MACD, EMA signals
2. Market Regime Agent → QwQ-32B regime detection
3. Sentiment Analysis Agent → QwQ-32B sentiment
4. Risk Management Agent → Position sizing, kill switches
5. Portfolio Manager Agent → Ensemble decision-making
6. Execution Agent → Order preparation

All agents vote, Portfolio Manager makes final decision.
"""

from freqtrade.strategy import IStrategy, merge_informative_pair
from pandas import DataFrame
import talib.abstract as ta
import freqtrade.vendor.qtpylib.indicators as qtpylib
from datetime import datetime
import sys
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Add agents directory to path
agents_path = Path(__file__).parent.parent.parent / "agents"
if str(agents_path) not in sys.path:
    sys.path.insert(0, str(agents_path))

try:
    from agents.base_agent import AgentSignal
    from agents.technical_agent import TechnicalAnalysisAgent
    from agents.regime_agent import MarketRegimeAgent
    from agents.sentiment_agent import SentimentAnalysisAgent
    from agents.risk_manager import RiskManagementAgent
    from agents.portfolio_manager import PortfolioManagerAgent, TradeDecision
    from agents.execution_agent import ExecutionAgent
except ImportError:
    # Fallback to direct imports if agents not in path
    import os
    agent_files_path = str(Path(__file__).parent.parent.parent / "agents")
    sys.path.insert(0, agent_files_path)

    from base_agent import AgentSignal
    from technical_agent import TechnicalAnalysisAgent
    from regime_agent import MarketRegimeAgent
    from sentiment_agent import SentimentAnalysisAgent
    from risk_manager import RiskManagementAgent
    from portfolio_manager import PortfolioManagerAgent, TradeDecision
    from execution_agent import ExecutionAgent


class MultiAgentStrategy(IStrategy):
    """
    Multi-Agent Trading Strategy (PRD v1.0)

    Professional ensemble approach with proper risk management.
    """

    # Enable SHORT trading for futures market
    can_short: bool = True

    # ROI table - Conservative (let agents manage exits)
    minimal_roi = {
        "0": 0.10,   # 10% target
        "60": 0.05,  # 5% after 1 hour
        "120": 0.03, # 3% after 2 hours
        "240": 0.01  # 1% after 4 hours
    }

    # Stop-loss managed by Risk Agent, this is backup
    stoploss = -0.10  # -10% hard stop (should never hit)

    # Trailing stop
    trailing_stop = True
    trailing_stop_positive = 0.01
    trailing_stop_positive_offset = 0.02
    trailing_only_offset_is_reached = True

    timeframe = '15m'
    startup_candle_count: int = 200

    use_exit_signal = True

    def informative_pairs(self):
        """
        Define additional timeframe data to fetch for multi-timeframe analysis
        """
        pairs = self.dp.current_whitelist()
        informative_pairs = []

        # Add 1H and 4H timeframes for each pair
        for pair in pairs:
            informative_pairs.append((pair, '1h'))
            informative_pairs.append((pair, '4h'))

        return informative_pairs

    def __init__(self, config: dict) -> None:
        super().__init__(config)

        # Initialize all agents
        self.technical_agent = TechnicalAnalysisAgent()
        self.regime_agent = MarketRegimeAgent()
        self.sentiment_agent = SentimentAnalysisAgent()
        self.risk_manager = RiskManagementAgent(account_balance=1000.0)  # Update with real balance
        self.portfolio_manager = PortfolioManagerAgent()
        self.execution_agent = ExecutionAgent()

        # Note: logger not available in __init__, will log later
        print(f"✅ Multi-Agent Strategy initialized with 6 agents")
        print(f"✅ Agent weights: {self.portfolio_manager.weights}")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Calculate all technical indicators needed by agents
        Multi-timeframe analysis: 4H → 1H → 15min
        """

        # === MULTI-TIMEFRAME DATA ===
        # Fetch 4H data for trend direction
        if self.dp:
            try:
                dataframe_4h = self.dp.get_pair_dataframe(pair=metadata['pair'], timeframe='4h')
                dataframe_1h = self.dp.get_pair_dataframe(pair=metadata['pair'], timeframe='1h')

                logger.info(f"[MTF FETCH] {metadata['pair']}: 4H rows={len(dataframe_4h) if dataframe_4h is not None and not dataframe_4h.empty else 0}, 1H rows={len(dataframe_1h) if dataframe_1h is not None and not dataframe_1h.empty else 0}")

                if dataframe_4h is None or dataframe_4h.empty:
                    logger.warning(f"[MTF FETCH] {metadata['pair']}: 4H dataframe is empty or None!")
                if dataframe_1h is None or dataframe_1h.empty:
                    logger.warning(f"[MTF FETCH] {metadata['pair']}: 1H dataframe is empty or None!")
            except Exception as e:
                logger.error(f"[MTF FETCH] Error fetching informative pairs for {metadata['pair']}: {e}")
                return dataframe

            # Calculate 4H indicators
            dataframe_4h['ema_20'] = ta.EMA(dataframe_4h, timeperiod=20)
            dataframe_4h['ema_50'] = ta.EMA(dataframe_4h, timeperiod=50)
            dataframe_4h['ema_200'] = ta.EMA(dataframe_4h, timeperiod=200)
            dataframe_4h['rsi'] = ta.RSI(dataframe_4h, timeperiod=14)
            macd_4h = ta.MACD(dataframe_4h)
            dataframe_4h['macd'] = macd_4h['macd']
            dataframe_4h['macdsignal'] = macd_4h['macdsignal']
            dataframe_4h['macdhist'] = macd_4h['macdhist']

            # Calculate 1H indicators
            dataframe_1h['ema_20'] = ta.EMA(dataframe_1h, timeperiod=20)
            dataframe_1h['ema_50'] = ta.EMA(dataframe_1h, timeperiod=50)
            dataframe_1h['rsi'] = ta.RSI(dataframe_1h, timeperiod=14)
            macd_1h = ta.MACD(dataframe_1h)
            dataframe_1h['macd'] = macd_1h['macd']
            dataframe_1h['macdsignal'] = macd_1h['macdsignal']

            # Merge 4H data to 15min (prefix with 4h_)
            dataframe = merge_informative_pair(dataframe, dataframe_4h, self.timeframe, '4h', ffill=True)

            # Merge 1H data to 15min (prefix with 1h_)
            dataframe = merge_informative_pair(dataframe, dataframe_1h, self.timeframe, '1h', ffill=True)

            # DEBUG: Log column names after merge
            all_cols = list(dataframe.columns)
            mtf_cols = [c for c in all_cols if '4h' in str(c).lower() or '1h' in str(c).lower()]
            logger.info(f"[MTF MERGE] {metadata['pair']}: Total columns={len(all_cols)}, MTF columns={len(mtf_cols)}")
            logger.info(f"[MTF MERGE] {metadata['pair']}: All columns: {all_cols}")
            if mtf_cols:
                logger.info(f"[MTF MERGE] {metadata['pair']}: MTF columns found: {mtf_cols}")

        # === TECHNICAL INDICATORS (15min) ===

        # RSI
        dataframe['rsi'] = ta.RSI(dataframe, timeperiod=14)

        # MACD
        macd = ta.MACD(dataframe)
        dataframe['macd'] = macd['macd']
        dataframe['macdsignal'] = macd['macdsignal']
        dataframe['macdhist'] = macd['macdhist']

        # EMAs
        dataframe['ema9'] = ta.EMA(dataframe, timeperiod=9)
        dataframe['ema21'] = ta.EMA(dataframe, timeperiod=21)
        dataframe['ema50'] = ta.EMA(dataframe, timeperiod=50)
        dataframe['ema200'] = ta.EMA(dataframe, timeperiod=200)

        # ATR (for risk management)
        dataframe['atr'] = ta.ATR(dataframe, timeperiod=14)

        # Bollinger Bands (for context)
        bollinger = qtpylib.bollinger_bands(qtpylib.typical_price(dataframe), window=20, stds=2)
        dataframe['bb_lower'] = bollinger['lower']
        dataframe['bb_middle'] = bollinger['mid']
        dataframe['bb_upper'] = bollinger['upper']

        # Volume
        dataframe['volume_ma'] = dataframe['volume'].rolling(window=20).mean()

        # ATR for trailing stop
        dataframe['atr'] = ta.ATR(dataframe, timeperiod=14)

        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Entry logic using multi-agent system (optimized for backtesting)

        Process only the latest candle for efficiency.
        """

        # Initialize entry columns for LONG and SHORT
        dataframe['enter_long'] = 0
        dataframe['enter_short'] = 0

        # Only analyze if we have enough data
        if len(dataframe) < self.startup_candle_count:
            return dataframe

        # === COLLECT AGENT SIGNALS (once for entire dataframe) ===
        agent_signals = self._collect_agent_signals(dataframe, metadata['pair'])

        # Get risk assessment for latest candle
        last_candle = dataframe.iloc[-1]
        risk_signal = self._get_risk_assessment(last_candle, 0)  # 0 open trades for backtest

        # === PORTFOLIO MANAGER DECISION ===
        decision = self.portfolio_manager.make_decision(agent_signals, risk_signal)

        # Debug: Print agent decisions
        print(f"\n=== {metadata['pair']} Agent Decisions ===")
        for name, signal in agent_signals.items():
            print(f"{name}: {signal.signal} @ {signal.confidence:.2f} - {signal.reasoning[:80]}")

            # Show multi-timeframe details for Regime agent
            if name == 'MarketRegime' and signal.metadata:
                mtf_data = signal.metadata
                if 'mtf_alignment' in mtf_data:
                    print(f"  └─ MTF Analysis: {mtf_data.get('mtf_alignment', 'N/A')}")
                    print(f"     Daily: {mtf_data.get('daily_bias', 'N/A')}")
                    print(f"     4H Trend: {mtf_data.get('trend_4h', 'N/A')} (strength: {mtf_data.get('trend_4h_strength', 0):.2f})")
                    print(f"     1H Confirm: {mtf_data.get('confirmation_1h', 'N/A')} (strength: {mtf_data.get('conf_1h_strength', 0):.2f})")

        print(f"Risk: {'✅ APPROVED' if risk_signal.metadata.get('approved') else '❌ REJECTED'}")
        print(f"Portfolio Decision: {decision.action} @ {decision.confidence:.2f}")
        print(f"Risk Approved: {decision.risk_approved}")

        # Mark entry on last candle if decision is ENTER
        if decision.action == 'ENTER' and decision.risk_approved:
            # Set appropriate entry column based on direction
            if decision.direction == 'LONG':
                dataframe.loc[dataframe.index[-1], 'enter_long'] = 1
                print(f"✅ LONG ENTRY SIGNAL for {metadata['pair']}!")
            elif decision.direction == 'SHORT':
                dataframe.loc[dataframe.index[-1], 'enter_short'] = 1
                print(f"✅ SHORT ENTRY SIGNAL for {metadata['pair']}!")

            # Store decision metadata
            dataframe.loc[dataframe.index[-1], 'agent_confidence'] = decision.confidence
            dataframe.loc[dataframe.index[-1], 'agent_position_size'] = decision.position_size_usd
            dataframe.loc[dataframe.index[-1], 'agent_stop_loss'] = decision.stop_loss_price
            dataframe.loc[dataframe.index[-1], 'agent_take_profit'] = decision.take_profit_price

        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Intelligent exit logic using multi-timeframe analysis and trailing TP

        Exit triggers:
        1. Multi-timeframe reversal (4H or 1H turns bearish)
        2. Momentum exhaustion (RSI overbought + MACD weakening)
        3. Volume drying up
        4. Trail profit based on ATR
        """
        dataframe['exit_long'] = 0
        dataframe['exit_short'] = 0

        # Only analyze if we have enough data
        if len(dataframe) < self.startup_candle_count:
            return dataframe

        # Get latest candle
        last_candle = dataframe.iloc[-1]

        # === EXIT SIGNAL 1: Multi-Timeframe Reversal ===
        mtf_bearish = False

        # Check 4H trend reversal
        if '4h_ema_20' in dataframe.columns:
            ema_20_4h = last_candle.get('4h_ema_20', 0)
            ema_50_4h = last_candle.get('4h_ema_50', 0)
            close_4h = last_candle.get('4h_close', 0)
            macd_4h = last_candle.get('4h_macd', 0)
            macd_signal_4h = last_candle.get('4h_macdsignal', 0)

            # 4H turned bearish (strong exit signal)
            if ema_20_4h < ema_50_4h and close_4h < ema_20_4h and macd_4h < macd_signal_4h:
                mtf_bearish = True

        # Check 1H confirmation reversal
        if '1h_ema_20' in dataframe.columns:
            ema_20_1h = last_candle.get('1h_ema_20', 0)
            ema_50_1h = last_candle.get('1h_ema_50', 0)
            close_1h = last_candle.get('1h_close', 0)
            rsi_1h = last_candle.get('1h_rsi', 50)

            # 1H turned bearish
            if ema_20_1h < ema_50_1h and close_1h < ema_20_1h and rsi_1h < 40:
                mtf_bearish = True

        # === EXIT SIGNAL 2: Momentum Exhaustion (15min) ===
        rsi = last_candle.get('rsi', 50)
        macd = last_candle.get('macd', 0)
        macd_signal = last_candle.get('macdsignal', 0)
        ema_20 = last_candle.get('ema_20', 0)
        ema_50 = last_candle.get('ema_50', 0)
        close = last_candle.get('close', 0)

        momentum_exhausted = False

        # RSI overbought + MACD weakening
        if rsi > 70 and macd < macd_signal:
            momentum_exhausted = True

        # Price rejected at resistance (close below EMA after being above)
        if close < ema_20 and ema_20 < ema_50:
            momentum_exhausted = True

        # === EXIT SIGNAL 3: Volume Confirmation ===
        volume = last_candle.get('volume', 0)
        volume_ma = last_candle.get('volume_ma', 1)

        volume_declining = volume < (volume_ma * 0.5)  # Volume dried up

        # === DECISION LOGIC ===
        exit_score = 0
        exit_reasons = []

        if mtf_bearish:
            exit_score += 3  # Strong signal
            exit_reasons.append("MTF_REVERSAL")

        if momentum_exhausted:
            exit_score += 2
            exit_reasons.append("MOMENTUM_EXHAUSTED")

        if volume_declining and (mtf_bearish or momentum_exhausted):
            exit_score += 1
            exit_reasons.append("VOLUME_DECLINE")

        # Exit LONG if score >= 3 (strong bearish signal)
        if exit_score >= 3:
            dataframe.loc[dataframe.index[-1], 'exit_long'] = 1
            print(f"🚪 EXIT LONG for {metadata['pair']}: {', '.join(exit_reasons)} (score: {exit_score})")

            # Log detailed exit analysis
            print(f"  15min: RSI {rsi:.1f}, MACD {'↓' if macd < macd_signal else '↑'}")
            if '1h_rsi' in dataframe.columns:
                print(f"  1H: RSI {last_candle.get('1h_rsi', 0):.1f}, EMAs {'BEAR' if ema_20_1h < ema_50_1h else 'BULL'}")
            if '4h_ema_20' in dataframe.columns:
                print(f"  4H: EMAs {'BEAR' if ema_20_4h < ema_50_4h else 'BULL'}, MACD {'↓' if macd_4h < macd_signal_4h else '↑'}")

        # === EXIT SHORT LOGIC (inverse of LONG) ===
        # Exit SHORT when market turns BULLISH
        mtf_bullish = False
        exit_short_score = 0
        exit_short_reasons = []

        # Check 4H trend reversal to BULLISH
        if '4h_ema_20' in dataframe.columns:
            ema_20_4h = last_candle.get('4h_ema_20', 0)
            ema_50_4h = last_candle.get('4h_ema_50', 0)
            close_4h = last_candle.get('4h_close', 0)
            macd_4h = last_candle.get('4h_macd', 0)
            macd_signal_4h = last_candle.get('4h_macdsignal', 0)

            # 4H turned bullish (strong exit signal for SHORT)
            if ema_20_4h > ema_50_4h and close_4h > ema_20_4h and macd_4h > macd_signal_4h:
                mtf_bullish = True

        # Check 1H confirmation reversal to BULLISH
        if '1h_ema_20' in dataframe.columns:
            ema_20_1h = last_candle.get('1h_ema_20', 0)
            ema_50_1h = last_candle.get('1h_ema_50', 0)
            close_1h = last_candle.get('1h_close', 0)
            rsi_1h = last_candle.get('1h_rsi', 50)

            # 1H turned bullish
            if ema_20_1h > ema_50_1h and close_1h > ema_20_1h and rsi_1h > 60:
                mtf_bullish = True

        # Momentum reversal to BULLISH (15min)
        momentum_bullish = False

        # RSI oversold + MACD strengthening
        if rsi < 30 and macd > macd_signal:
            momentum_bullish = True

        # Price bounced at support (close above EMA after being below)
        if close > ema_20 and ema_20 > ema_50:
            momentum_bullish = True

        # Calculate SHORT exit score
        if mtf_bullish:
            exit_short_score += 3
            exit_short_reasons.append("MTF_BULLISH")

        if momentum_bullish:
            exit_short_score += 2
            exit_short_reasons.append("MOMENTUM_BULLISH")

        if volume_declining and (mtf_bullish or momentum_bullish):
            exit_short_score += 1
            exit_short_reasons.append("VOLUME_DECLINE")

        # Exit SHORT if score >= 3 (strong bullish signal)
        if exit_short_score >= 3:
            dataframe.loc[dataframe.index[-1], 'exit_short'] = 1
            print(f"🚪 EXIT SHORT for {metadata['pair']}: {', '.join(exit_short_reasons)} (score: {exit_short_score})")

        return dataframe

    def custom_exit(self, pair: str, trade, current_time, current_rate,
                    current_profit, **kwargs) -> tuple:
        """
        ATR-based trailing take profit

        Dynamically trails take profit based on:
        - ATR volatility
        - Profit level
        - Time in trade
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)

        if len(dataframe) < 1:
            return None, None

        last_candle = dataframe.iloc[-1].squeeze()
        atr = last_candle['atr']
        current_rate_value = last_candle['close']

        # Calculate profit percentage
        profit_pct = current_profit * 100

        # === TRAILING TAKE PROFIT LOGIC ===

        # Determine trailing distance based on ATR and profit level
        if profit_pct >= 5.0:
            # High profit - tight trail (1.5x ATR)
            trail_distance = atr * 1.5
            trail_pct = (trail_distance / current_rate_value) * 100
        elif profit_pct >= 3.0:
            # Medium profit - moderate trail (2x ATR)
            trail_distance = atr * 2.0
            trail_pct = (trail_distance / current_rate_value) * 100
        elif profit_pct >= 2.0:
            # Small profit - wider trail (2.5x ATR)
            trail_distance = atr * 2.5
            trail_pct = (trail_distance / current_rate_value) * 100
        else:
            # Below 2% profit - don't trail, let stop loss handle it
            return None, None

        # Calculate peak profit
        if not hasattr(trade, 'max_profit'):
            trade.max_profit = current_profit

        if current_profit > trade.max_profit:
            trade.max_profit = current_profit

        # Check if price pulled back from peak
        pullback = (trade.max_profit - current_profit) * 100  # in percentage points

        # Exit if pullback exceeds trail distance
        if pullback >= trail_pct:
            exit_reason = f"TRAIL_TP (profit: {profit_pct:.2f}%, pullback: {pullback:.2f}%)"
            print(f"🎯 {exit_reason} for {pair}")
            return exit_reason

        # === TIME-BASED PROFIT TAKING ===
        # Lock in profits if holding too long with good gains
        trade_duration_minutes = (current_time - trade.open_date_utc).total_seconds() / 60

        if trade_duration_minutes > 240 and profit_pct >= 4.0:  # 4 hours with 4%+ profit
            exit_reason = f"TIME_PROFIT_LOCK ({profit_pct:.2f}% @ 4h)"
            print(f"⏰ {exit_reason} for {pair}")
            return exit_reason

        if trade_duration_minutes > 480 and profit_pct >= 2.0:  # 8 hours with 2%+ profit
            exit_reason = f"TIME_PROFIT_LOCK ({profit_pct:.2f}% @ 8h)"
            print(f"⏰ {exit_reason} for {pair}")
            return exit_reason

        return None, None

    def _collect_agent_signals(self, dataframe: DataFrame, pair: str) -> dict:
        """
        Collect signals from all specialist agents

        Returns:
            Dict of agent_name -> AgentSignal
        """
        signals = {}

        # Technical Analysis Agent (15min)
        market_data_tech = {'dataframe': dataframe}
        signals['TechnicalAnalysis'] = self.technical_agent.analyze(market_data_tech)

        # Market Regime Agent (multi-timeframe: Daily + 4H + 1H)
        market_data_regime = {
            'pair': pair,
            'dataframe': dataframe  # Contains 4h_ and 1h_ prefixed columns
        }
        signals['MarketRegime'] = self.regime_agent.analyze(market_data_regime)

        # Sentiment Analysis Agent
        market_data_sentiment = {'pair': pair}
        signals['SentimentAnalysis'] = self.sentiment_agent.analyze(market_data_sentiment)

        return signals

    def _get_risk_assessment(self, candle, open_trades: int) -> AgentSignal:
        """
        Get risk assessment from Risk Management Agent

        Returns:
            AgentSignal with risk parameters
        """
        # Get regime risk multiplier from regime agent (if available)
        market_data_regime = {'pair': 'BTC/USDT'}  # Placeholder
        regime_signal = self.regime_agent.analyze(market_data_regime)
        regime_multiplier = regime_signal.metadata.get('risk_multiplier', 1.0)

        # Prepare market data for risk agent
        market_data_risk = {
            'current_price': float(candle['close']),
            'atr': float(candle['atr']),
            'regime_risk_multiplier': regime_multiplier,
            'ensemble_confidence': 0.7,  # Placeholder (will be updated)
            'open_trades': open_trades
        }

        return self.risk_manager.analyze(market_data_risk)

    def custom_stake_amount(self, pair: str, current_time, current_rate: float,
                           proposed_stake: float, min_stake: float, max_stake: float,
                           leverage: float, entry_tag, side: str, **kwargs) -> float:
        """
        Use Risk Manager's calculated position size instead of fixed stake

        This is where the magic happens - agents determine position size!
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)

        if dataframe is None or dataframe.empty:
            return proposed_stake

        last_candle = dataframe.iloc[-1]

        # Get agent-calculated position size
        agent_position_size = last_candle.get('agent_position_size', 0)

        if agent_position_size > 0:
            # Use agent's position size (respecting min/max limits)
            stake = max(min_stake, min(agent_position_size, max_stake))
            self.logger.info(f"Using agent position size: ${stake:.2f} (proposed: ${proposed_stake:.2f})")
            return stake

        # Fallback to proposed stake
        return proposed_stake

    def custom_stoploss(self, pair: str, trade, current_time, current_rate, current_profit, **kwargs) -> float:
        """
        Use agent-calculated stop-loss

        This allows dynamic stop-loss based on market conditions.
        """
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)

        if dataframe is None or dataframe.empty:
            return self.stoploss

        last_candle = dataframe.iloc[-1]

        # Get agent-calculated stop-loss
        agent_stop_loss = last_candle.get('agent_stop_loss', 0)

        if agent_stop_loss > 0:
            # Calculate stop-loss as percentage from current price
            stop_loss_pct = (current_rate - agent_stop_loss) / current_rate

            # Return negative percentage (Freqtrade expects negative values)
            return -abs(stop_loss_pct)

        # Fallback to strategy stop-loss
        return self.stoploss

    def confirm_trade_entry(self, pair: str, order_type: str, amount: float, rate: float,
                           time_in_force: str, current_time, entry_tag, side: str, **kwargs) -> bool:
        """
        Final confirmation before trade execution

        Agents have already approved, but this is last safety check.
        """
        # Check if Risk Manager's kill switch is active
        if self.risk_manager.kill_switch_active:
            self.logger.critical(f"Trade blocked: KILL SWITCH ACTIVE")
            return False

        # Log agent decision
        dataframe, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)

        if dataframe is not None and not dataframe.empty:
            last_candle = dataframe.iloc[-1]
            confidence = last_candle.get('agent_confidence', 0)

            self.logger.info(
                f"Multi-Agent Trade Approved: {pair} @ ${rate:.2f} "
                f"(Confidence: {confidence:.1%})"
            )

        return True
