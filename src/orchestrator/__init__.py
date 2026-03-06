"""Parallel iOS simulator orchestrator for multi-device validation."""

__version__ = "0.1.0"

from .models import DeviceProfile, SimulatorInstance, ValidationResult, OrchestratorReport
from .orchestrator import SimulatorOrchestrator

__all__ = [
    "DeviceProfile",
    "SimulatorInstance",
    "ValidationResult",
    "OrchestratorReport",
    "SimulatorOrchestrator",
]
