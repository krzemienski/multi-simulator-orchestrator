"""Data models for multi-simulator orchestration."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DeviceProfile(BaseModel):
    """An iOS device profile for simulator testing."""

    name: str
    device_type: str  # e.g., "iPhone SE (3rd generation)"
    runtime: str  # e.g., "iOS-17-2"
    screen_size: str = ""  # e.g., "375x667"
    safe_area_top: int = 0
    safe_area_bottom: int = 0
    supports_dynamic_type: bool = True

    @property
    def simulator_name(self) -> str:
        return f"{self.name}-validation"


class SimulatorStatus(str, Enum):
    IDLE = "idle"
    BOOTING = "booting"
    READY = "ready"
    RUNNING = "running"
    FAILED = "failed"
    SHUTDOWN = "shutdown"


class SimulatorInstance(BaseModel):
    """A running simulator instance."""

    udid: str
    profile: DeviceProfile
    status: SimulatorStatus = SimulatorStatus.IDLE
    boot_time_ms: float = 0.0
    error: str = ""


class ScreenValidation(BaseModel):
    """Validation result for a single screen on a single device."""

    screen_name: str
    device_name: str
    passed: bool = True
    screenshot_path: str = ""
    issues: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0


class ValidationResult(BaseModel):
    """Validation results for a single device."""

    device: DeviceProfile
    simulator_udid: str = ""
    screens_validated: int = 0
    screens_passed: int = 0
    screens_failed: int = 0
    validations: list[ScreenValidation] = Field(default_factory=list)
    total_duration_ms: float = 0.0
    error: str = ""

    @property
    def pass_rate(self) -> float:
        if self.screens_validated == 0:
            return 0.0
        return self.screens_passed / self.screens_validated

    @property
    def all_passed(self) -> bool:
        return self.screens_failed == 0 and self.screens_validated > 0


class OrchestratorReport(BaseModel):
    """Aggregate report across all simulators."""

    app_name: str = ""
    scheme: str = ""
    devices: list[ValidationResult] = Field(default_factory=list)
    total_devices: int = 0
    devices_passed: int = 0
    devices_failed: int = 0
    total_screens: int = 0
    total_issues: int = 0
    started_at: datetime = Field(default_factory=datetime.now)
    completed_at: datetime | None = None
    parallel: bool = True

    @property
    def all_passed(self) -> bool:
        return self.devices_failed == 0 and self.total_devices > 0

    @property
    def unique_issues(self) -> list[str]:
        issues: list[str] = []
        for device in self.devices:
            for v in device.validations:
                issues.extend(v.issues)
        return sorted(set(issues))
