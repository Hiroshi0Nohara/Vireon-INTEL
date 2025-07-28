
"""
Vireon-INTEL Core Module
Contains the main functionality for OSINT operations
"""

from .ai_client import AIClient
from .tor_manager import TorManager

__version__ = "1.0.0"
__author__ = "Vireon Intel Team"

__all__ = [
    "AIClient",
    "TorManager",
]
