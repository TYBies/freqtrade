"""
Portfolio Manager Agent

Coordinates all agents and makes final trading decisions:
1. Collect signals from all specialist agents
2. Apply weighted ensemble decision-making
3. Enforce confidence thresholds
4. Make final ENTER/EXIT/HOLD decision

This is the "brain" of the multi-agent system.
"""

from base_agent import BaseAgent, AgentSignal
from typing import Dict, Any, List
from dataclasses import dataclass
from datetime import datetime


@dataclass
class TradeDecision:
    """Final trade decision with all parameters"""
    action: str  # ENTER, EXIT, HOLD
    direction: str  # LONG, SHORT
    confidence: float
    reasoning: str
    risk_approved: bool
    position_size_usd: float
    stop_loss_price: float
    take_profit_price: float


class PortfolioManagerAgent(BaseAgent):
    """
    Portfolio manager - coordinates all agents

    Implements weighted ensemble decision-making with hard thresholds.
    """

    def __init__(self):
        super().__init__("PortfolioManager")

        # Agent weights (must sum to 1.0)
        self.weights = {
            'TechnicalAnalysis': 0.35,    # 35% - Strong weight on technicals
            'MarketRegime': 0.30,          # 30% - Market context crucial
            'SentimentAnalysis': 0.20,     # 20% - Sentiment adds context
            # Risk manager doesn't get a vote - it's a gatekeeper
        }

        # Confidence thresholds - ADJUSTED FOR MARKET CONDITIONS
        # With dynamic normalization, all 3 agents voting = 85% max confidence
        # Single agent (Technical only) can achieve up to 85% with perfect signal
        # 55% threshold - allows moderate-confidence trades while filtering noise
        # Still filters 95%+ of weak signals (20-40% range most common)
        # Break-even with 2:1 R:R requires only 33% win rate
        self.min_confidence_enter = 0.55  # 55% confidence to enter (ADJUSTED)
        self.min_confidence_exit = 0.45   # Lower threshold to exit

    def make_decision(self, agent_signals: Dict[str, AgentSignal],
                     risk_signal: AgentSignal) -> TradeDecision:
        """
        Aggregate all agent signals and make final decision

        Args:
            agent_signals: Dict of agent_name -> AgentSignal
            risk_signal: Signal from RiskManagementAgent

        Returns:
            TradeDecision with final action
        """
        # Check risk approval first (hard veto)
        if not risk_signal.metadata.get('approved', False):
            return self._create_rejection(
                reason=f"Risk manager rejected: {risk_signal.metadata.get('reason')}"
            )

        # Aggregate signals using weighted ensemble
        final_signal, final_confidence, signal_breakdown = self._aggregate_signals(agent_signals)

        # Make decision based on signal and confidence
        # Support both LONG and SHORT trading
        if final_signal == 'BUY' and final_confidence >= self.min_confidence_enter:
            action = 'ENTER'
            direction = 'LONG'
        elif final_signal == 'SELL' and final_confidence >= self.min_confidence_enter:
            # SELL signal with high confidence = ENTER SHORT position
            action = 'ENTER'
            direction = 'SHORT'
        elif final_confidence >= self.min_confidence_exit:
            # Lower confidence threshold to exit existing positions
            action = 'EXIT'
            # Direction will be determined by existing position (handled by Freqtrade)
            direction = 'LONG'  # Default, actual direction from current position
        else:
            action = 'HOLD'
            direction = 'LONG'  # Default direction

        # Extract risk parameters
        position_size = risk_signal.metadata.get('position_size_usd', 0)
        stop_loss = risk_signal.metadata.get('stop_loss_price', 0)
        take_profit = risk_signal.metadata.get('take_profit_price', 0)

        # Build reasoning
        reasoning = self._build_reasoning(final_signal, final_confidence, signal_breakdown, action)

        return TradeDecision(
            action=action,
            direction=direction,
            confidence=final_confidence,
            reasoning=reasoning,
            risk_approved=True,
            position_size_usd=position_size,
            stop_loss_price=stop_loss,
            take_profit_price=take_profit
        )

    def _aggregate_signals(self, agent_signals: Dict[str, AgentSignal]) -> tuple:
        """
        Weighted ensemble aggregation of agent signals with dynamic weight normalization

        When agents have missing/fallback data, their weights are excluded and
        remaining weights are renormalized to sum to the original total.

        Returns:
            (final_signal, final_confidence, breakdown_dict)
        """
        # === DYNAMIC WEIGHT NORMALIZATION ===
        # Identify which agents have real data vs fallback
        agents_with_data = {}
        agents_without_data = []
        total_original_weight = 0.0
        total_available_weight = 0.0

        for agent_name, signal in agent_signals.items():
            original_weight = self.weights.get(agent_name, 0.0)

            if original_weight == 0:
                continue  # Not in weighting scheme

            total_original_weight += original_weight

            # Check if agent has real data or fallback
            has_data = signal.metadata.get('has_qwq_data', True)  # Default True for Technical

            if has_data:
                agents_with_data[agent_name] = original_weight
                total_available_weight += original_weight
            else:
                agents_without_data.append(agent_name)

        # Calculate normalization factor
        # Renormalize so available agents' weights sum to total_original_weight
        if total_available_weight > 0:
            normalization_factor = total_original_weight / total_available_weight
        else:
            normalization_factor = 1.0
            self.logger.warning("No agents with data available!")

        # Log normalization info
        if agents_without_data:
            self.logger.info(
                f"Dynamic normalization: Excluding {agents_without_data} (no QwQ data). "
                f"Renormalizing {list(agents_with_data.keys())} by factor {normalization_factor:.2f}"
            )

        # Initialize vote tallies
        buy_score = 0.0
        sell_score = 0.0
        hold_score = 0.0
        breakdown = {}

        # Aggregate weighted votes with renormalized weights
        for agent_name, signal in agent_signals.items():
            original_weight = self.weights.get(agent_name, 0.0)

            if original_weight == 0:
                continue

            # Apply dynamic normalization
            if agent_name in agents_with_data:
                # Use renormalized weight
                effective_weight = original_weight * normalization_factor
            else:
                # Exclude agents with fallback data
                effective_weight = 0.0
                breakdown[agent_name] = f"{signal.signal} ({signal.confidence:.2f}) [EXCLUDED - no data]"
                continue

            # Weighted confidence
            weighted_conf = signal.confidence * effective_weight

            # Tally votes
            if signal.signal == 'BUY':
                buy_score += weighted_conf
                breakdown[agent_name] = f"BUY ({signal.confidence:.2f}) [weight: {effective_weight:.2f}]"
            elif signal.signal == 'SELL':
                sell_score += weighted_conf
                breakdown[agent_name] = f"SELL ({signal.confidence:.2f}) [weight: {effective_weight:.2f}]"
            else:
                hold_score += weighted_conf
                breakdown[agent_name] = f"HOLD ({signal.confidence:.2f}) [weight: {effective_weight:.2f}]"

        # Determine winner
        max_score = max(buy_score, sell_score, hold_score)

        if max_score == buy_score:
            final_signal = 'BUY'
            final_confidence = buy_score
        elif max_score == sell_score:
            final_signal = 'SELL'
            final_confidence = sell_score
        else:
            final_signal = 'HOLD'
            final_confidence = hold_score

        return final_signal, final_confidence, breakdown

    def _build_reasoning(self, signal: str, confidence: float,
                        breakdown: Dict[str, str], action: str) -> str:
        """Build human-readable reasoning"""
        lines = [
            f"Portfolio Decision: {action}",
            f"Signal: {signal} @ {confidence:.1%} confidence",
            "Agent Votes:"
        ]

        for agent_name, vote in breakdown.items():
            lines.append(f"  - {agent_name}: {vote}")

        if action == 'HOLD':
            if signal in ['BUY', 'SELL']:
                lines.append(f"Confidence below threshold ({self.min_confidence_enter:.1%})")
            else:
                lines.append("No strong directional signal")

        return "\n".join(lines)

    def _create_rejection(self, reason: str) -> TradeDecision:
        """Create rejection decision"""
        return TradeDecision(
            action='HOLD',
            direction='LONG',
            confidence=0.0,
            reasoning=f"Trade rejected: {reason}",
            risk_approved=False,
            position_size_usd=0,
            stop_loss_price=0,
            take_profit_price=0
        )

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Not used directly - use make_decision() instead

        This is here to satisfy BaseAgent interface.
        """
        return self.create_signal(
            'HOLD',
            0.0,
            "Use make_decision() method instead of analyze()"
        )
