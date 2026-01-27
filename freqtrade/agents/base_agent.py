"""
Base Agent Class

All agents inherit from this base class and implement analyze() method.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Dict, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class AgentSignal:
    """
    Standardized signal format for agent communication

    All agents output signals in this format for consistency.
    """
    agent_name: str
    timestamp: datetime
    signal: str  # BUY, SELL, HOLD
    confidence: float  # 0.0 - 1.0
    reasoning: str
    metadata: Optional[Dict[str, Any]] = None

    def to_dict(self) -> dict:
        """Convert signal to dictionary"""
        return {
            'agent_name': self.agent_name,
            'timestamp': self.timestamp.isoformat(),
            'signal': self.signal,
            'confidence': self.confidence,
            'reasoning': self.reasoning,
            'metadata': self.metadata or {}
        }

    def __repr__(self) -> str:
        return f"AgentSignal({self.agent_name}: {self.signal} @ {self.confidence:.2f})"


class BaseAgent(ABC):
    """
    Abstract base class for all trading agents

    Each agent analyzes specific aspects of the market and returns
    a standardized AgentSignal.
    """

    def __init__(self, name: str):
        self.name = name
        self.logger = logging.getLogger(f"agent.{name}")
        self.logger.info(f"Initializing {name} agent")

    @abstractmethod
    def analyze(self, market_data: Dict[str, Any]) -> AgentSignal:
        """
        Analyze market data and return signal

        Args:
            market_data: Dictionary containing OHLCV data, indicators, etc.

        Returns:
            AgentSignal with recommendation
        """
        pass

    def validate_data(self, market_data: Dict[str, Any], required_keys: list) -> bool:
        """
        Validate that market_data contains required keys

        Args:
            market_data: Data dictionary
            required_keys: List of required keys

        Returns:
            True if valid, False otherwise
        """
        missing = [key for key in required_keys if key not in market_data]
        if missing:
            self.logger.error(f"Missing required data: {missing}")
            return False
        return True

    def create_signal(self, signal: str, confidence: float, reasoning: str,
                     metadata: Optional[Dict] = None) -> AgentSignal:
        """
        Helper to create standardized signal

        Args:
            signal: BUY, SELL, or HOLD
            confidence: 0.0 - 1.0
            reasoning: Human-readable explanation
            metadata: Additional data

        Returns:
            AgentSignal object
        """
        if signal not in ['BUY', 'SELL', 'HOLD']:
            raise ValueError(f"Invalid signal: {signal}. Must be BUY, SELL, or HOLD")

        if not 0 <= confidence <= 1:
            raise ValueError(f"Invalid confidence: {confidence}. Must be 0.0 - 1.0")

        return AgentSignal(
            agent_name=self.name,
            timestamp=datetime.now(),
            signal=signal,
            confidence=confidence,
            reasoning=reasoning,
            metadata=metadata
        )
