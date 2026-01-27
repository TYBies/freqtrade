"""
Risk Management Agent

Implements strict risk controls per PRD:
- Max 1% risk per trade
- Max 2% daily drawdown
- Position sizing based on volatility
- Kill switches for safety

This agent NEVER generates BUY/SELL signals.
It only provides position sizing and risk parameters.
"""

from base_agent import BaseAgent, AgentSignal
from typing import Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta
import pandas as pd


@dataclass
class RiskParameters:
    """Risk parameters for a trade"""
    approved: bool
    position_size_usd: float
    stop_loss_price: float
    take_profit_price: float
    max_loss_usd: float
    reason: str


class RiskManagementAgent(BaseAgent):
    """
    Risk management specialist

    Enforces strict risk limits and position sizing rules.
    Acts as final gatekeeper before trade execution.
    """

    def __init__(self, account_balance: float = 1000.0):
        super().__init__("RiskManagement")

        # PRD Risk Limits
        self.account_balance = account_balance
        self.max_risk_per_trade_pct = 0.01  # 1% max risk per trade
        self.max_daily_drawdown_pct = 0.02  # 2% max daily loss
        self.max_portfolio_risk_pct = 0.05  # 5% total portfolio at risk
        self.max_position_size_pct = 0.33   # 33% max position size (3 trades max)

        # Kill switch thresholds
        self.kill_switch_loss_pct = 0.10    # 10% total loss triggers kill switch
        self.kill_switch_daily_loss_pct = 0.05  # 5% daily loss triggers pause

        # Track daily performance
        self.daily_pnl = 0.0
        self.total_pnl = 0.0
        self.open_positions = 0
        self.kill_switch_active = False

    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Assess risk and provide position sizing

        This doesn't return BUY/SELL/HOLD like other agents.
        Instead, metadata contains RiskParameters.

        Args:
            market_data: Dict with keys:
                - 'current_price': float
                - 'atr': float (Average True Range)
                - 'regime_risk_multiplier': float (from regime agent)
                - 'ensemble_confidence': float (from portfolio manager)
                - 'open_trades': int

        Returns:
            AgentSignal with risk assessment
        """
        # Check kill switch first
        if self.kill_switch_active:
            return self._create_kill_switch_signal()

        # Validate data
        required = ['current_price', 'atr']
        if not self.validate_data(market_data, required):
            return self._create_rejection_signal("Missing required data")

        current_price = market_data['current_price']
        atr = market_data['atr']
        regime_multiplier = market_data.get('regime_risk_multiplier', 1.0)
        ensemble_confidence = market_data.get('ensemble_confidence', 0.5)
        open_trades = market_data.get('open_trades', 0)

        self.open_positions = open_trades

        # Check daily drawdown limit
        if not self._check_daily_drawdown():
            return self._create_rejection_signal("Daily drawdown limit exceeded")

        # Check portfolio risk limit
        if not self._check_portfolio_risk():
            return self._create_rejection_signal("Portfolio risk limit exceeded")

        # Calculate position size
        risk_params = self._calculate_position_size(
            current_price=current_price,
            atr=atr,
            regime_multiplier=regime_multiplier,
            confidence=ensemble_confidence
        )

        if not risk_params.approved:
            return self._create_rejection_signal(risk_params.reason)

        # Create approval signal
        reasoning = (
            f"Risk approved: ${risk_params.position_size_usd:.2f} position, "
            f"${risk_params.max_loss_usd:.2f} max loss ({self.max_risk_per_trade_pct*100}%), "
            f"SL: ${risk_params.stop_loss_price:.2f}, "
            f"TP: ${risk_params.take_profit_price:.2f}"
        )

        metadata = {
            'approved': True,
            'position_size_usd': risk_params.position_size_usd,
            'stop_loss_price': risk_params.stop_loss_price,
            'take_profit_price': risk_params.take_profit_price,
            'max_loss_usd': risk_params.max_loss_usd,
            'account_balance': self.account_balance,
            'daily_pnl': self.daily_pnl,
            'open_positions': self.open_positions
        }

        return self.create_signal('HOLD', 1.0, reasoning, metadata)

    def _calculate_position_size(self, current_price: float, atr: float,
                                 regime_multiplier: float, confidence: float) -> RiskParameters:
        """
        Calculate position size using Kelly-inspired approach

        Position size factors:
        1. Account balance
        2. Max risk per trade (1%)
        3. Volatility (ATR)
        4. Regime risk multiplier
        5. Ensemble confidence
        """
        # Calculate max risk in USD
        max_risk_usd = self.account_balance * self.max_risk_per_trade_pct

        # ATR-based stop-loss (2x ATR is common)
        atr_multiplier = 2.0
        stop_distance = atr * atr_multiplier
        stop_loss_price = current_price - stop_distance

        # Calculate position size based on stop-loss distance
        # Position size = Max Risk / Stop Distance
        if stop_distance > 0:
            raw_position_size_usd = max_risk_usd / (stop_distance / current_price)
        else:
            return RiskParameters(
                approved=False,
                position_size_usd=0,
                stop_loss_price=0,
                take_profit_price=0,
                max_loss_usd=0,
                reason="Invalid stop-loss distance"
            )

        # Apply regime multiplier (reduce size in risky regimes)
        position_size_usd = raw_position_size_usd * regime_multiplier

        # Apply confidence scaling (reduce size if low confidence)
        # With 55% minimum threshold: scale from 0.75x (at 55%) to 1.0x (at 85%)
        # This rewards high-confidence signals with larger positions
        if confidence >= 0.85:
            confidence_scaling = 1.0  # Full position at max confidence
        elif confidence >= 0.55:
            # Linear scaling from 0.75 to 1.0 between 55% and 85%
            confidence_scaling = 0.75 + ((confidence - 0.55) / 0.30) * 0.25
        else:
            # Below threshold (shouldn't happen, but safety fallback)
            confidence_scaling = 0.60
        position_size_usd *= confidence_scaling

        # Enforce max position size (33% of account)
        max_position_usd = self.account_balance * self.max_position_size_pct
        position_size_usd = min(position_size_usd, max_position_usd)

        # Ensure position size is reasonable (minimum $10)
        if position_size_usd < 10:
            return RiskParameters(
                approved=False,
                position_size_usd=0,
                stop_loss_price=0,
                take_profit_price=0,
                max_loss_usd=0,
                reason="Position size too small (< $10)"
            )

        # Calculate take-profit (3x risk for 3:1 R:R)
        risk_reward_ratio = 3.0
        profit_distance = stop_distance * risk_reward_ratio
        take_profit_price = current_price + profit_distance

        # Calculate actual max loss
        actual_max_loss = position_size_usd * (stop_distance / current_price)

        return RiskParameters(
            approved=True,
            position_size_usd=position_size_usd,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
            max_loss_usd=actual_max_loss,
            reason="Risk parameters calculated"
        )

    def _check_daily_drawdown(self) -> bool:
        """
        Check if daily drawdown limit exceeded

        Returns:
            True if within limit, False if exceeded
        """
        daily_loss_limit = self.account_balance * self.max_daily_drawdown_pct

        if self.daily_pnl < -daily_loss_limit:
            self.logger.error(f"Daily drawdown limit exceeded: {self.daily_pnl:.2f}")

            # Activate kill switch if daily loss > 5%
            if self.daily_pnl < -(self.account_balance * self.kill_switch_daily_loss_pct):
                self.kill_switch_active = True
                self.logger.critical("KILL SWITCH ACTIVATED - Excessive daily loss")

            return False

        return True

    def _check_portfolio_risk(self) -> bool:
        """
        Check if total portfolio risk limit exceeded

        Returns:
            True if within limit, False if exceeded
        """
        # Allow max 3 open positions (33% each = 100% max exposure)
        if self.open_positions >= 3:
            self.logger.warning(f"Max open positions reached: {self.open_positions}")
            return False

        return True

    def _create_rejection_signal(self, reason: str) -> AgentSignal:
        """Create signal rejecting the trade"""
        metadata = {
            'approved': False,
            'reason': reason,
            'account_balance': self.account_balance,
            'daily_pnl': self.daily_pnl,
            'kill_switch_active': self.kill_switch_active
        }

        return self.create_signal('HOLD', 0.0, f"Trade rejected: {reason}", metadata)

    def _create_kill_switch_signal(self) -> AgentSignal:
        """Create kill switch activation signal"""
        metadata = {
            'approved': False,
            'reason': 'KILL SWITCH ACTIVE',
            'kill_switch_active': True,
            'total_pnl': self.total_pnl,
            'daily_pnl': self.daily_pnl
        }

        return self.create_signal(
            'HOLD',
            0.0,
            "KILL SWITCH ACTIVE - All trading halted due to excessive losses",
            metadata
        )

    def update_pnl(self, trade_pnl: float):
        """
        Update P&L tracking

        Args:
            trade_pnl: Profit/loss from closed trade
        """
        self.daily_pnl += trade_pnl
        self.total_pnl += trade_pnl

        # Check total loss kill switch
        if self.total_pnl < -(self.account_balance * self.kill_switch_loss_pct):
            self.kill_switch_active = True
            self.logger.critical(
                f"KILL SWITCH ACTIVATED - Total loss exceeded 10%: {self.total_pnl:.2f}"
            )

    def reset_daily_pnl(self):
        """Reset daily P&L (call this at start of each trading day)"""
        self.logger.info(f"Daily P&L reset. Previous: {self.daily_pnl:.2f}")
        self.daily_pnl = 0.0

    def deactivate_kill_switch(self):
        """Manually deactivate kill switch (use with caution!)"""
        self.logger.warning("Kill switch manually deactivated")
        self.kill_switch_active = False
