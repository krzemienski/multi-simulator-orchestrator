"""Core orchestrator: boot simulators in parallel, run validation, collect results."""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .models import (
    DeviceProfile,
    OrchestratorReport,
    ScreenValidation,
    SimulatorInstance,
    SimulatorStatus,
    ValidationResult,
)

console = Console()

DEFAULT_DEVICE_MATRIX = [
    DeviceProfile(
        name="iPhone SE",
        device_type="iPhone SE (3rd generation)",
        runtime="iOS-17-2",
        screen_size="375x667",
        safe_area_top=20,
        safe_area_bottom=0,
    ),
    DeviceProfile(
        name="iPhone 15",
        device_type="iPhone 15",
        runtime="iOS-17-2",
        screen_size="393x852",
        safe_area_top=59,
        safe_area_bottom=34,
    ),
    DeviceProfile(
        name="iPad",
        device_type="iPad (10th generation)",
        runtime="iOS-17-2",
        screen_size="820x1180",
        safe_area_top=24,
        safe_area_bottom=20,
    ),
]


class SimulatorOrchestrator:
    """Manages parallel iOS simulator instances for validation.

    Boots multiple simulators simultaneously, installs the app on each,
    runs validation screens, captures screenshots, and produces a
    cross-device report.
    """

    def __init__(
        self,
        devices: list[DeviceProfile] | None = None,
        evidence_dir: Path = Path("./evidence"),
    ) -> None:
        self.devices = devices or DEFAULT_DEVICE_MATRIX
        self.evidence_dir = evidence_dir
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self._instances: list[SimulatorInstance] = []

    def _run_simctl(self, *args: str) -> tuple[bool, str]:
        """Run xcrun simctl command and return (success, output)."""
        cmd = ["xcrun", "simctl", *args]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            return result.returncode == 0, (result.stdout + result.stderr).strip()
        except subprocess.TimeoutExpired:
            return False, "Command timed out"
        except FileNotFoundError:
            return False, "xcrun not found — Xcode Command Line Tools required"

    def _find_or_create_simulator(self, profile: DeviceProfile) -> SimulatorInstance:
        """Find an existing simulator or create one matching the profile."""
        success, output = self._run_simctl("list", "devices", "--json")
        if success:
            try:
                data = json.loads(output)
                for runtime_key, device_list in data.get("devices", {}).items():
                    for device in device_list:
                        if device.get("name") == profile.simulator_name:
                            return SimulatorInstance(
                                udid=device["udid"],
                                profile=profile,
                                status=SimulatorStatus.IDLE,
                            )
            except (json.JSONDecodeError, KeyError):
                pass

        # Create new simulator
        success, output = self._run_simctl(
            "create", profile.simulator_name, profile.device_type, profile.runtime
        )
        if success:
            udid = output.strip()
            return SimulatorInstance(
                udid=udid, profile=profile, status=SimulatorStatus.IDLE
            )

        return SimulatorInstance(
            udid="",
            profile=profile,
            status=SimulatorStatus.FAILED,
            error=output,
        )

    async def _boot_simulator(self, instance: SimulatorInstance) -> SimulatorInstance:
        """Boot a simulator instance."""
        if instance.status == SimulatorStatus.FAILED:
            return instance

        start = time.time()
        loop = asyncio.get_event_loop()
        success, output = await loop.run_in_executor(
            None, lambda: self._run_simctl("boot", instance.udid)
        )

        boot_time = (time.time() - start) * 1000

        if success or "already booted" in output.lower():
            return SimulatorInstance(
                udid=instance.udid,
                profile=instance.profile,
                status=SimulatorStatus.READY,
                boot_time_ms=boot_time,
            )

        return SimulatorInstance(
            udid=instance.udid,
            profile=instance.profile,
            status=SimulatorStatus.FAILED,
            error=output,
            boot_time_ms=boot_time,
        )

    async def _capture_screenshot(
        self, udid: str, device_name: str, screen_name: str
    ) -> str:
        """Capture a screenshot from a simulator."""
        safe_device = device_name.replace(" ", "-").lower()
        safe_screen = screen_name.replace(" ", "-").lower()
        filename = f"{safe_device}-{safe_screen}.png"
        filepath = self.evidence_dir / filename

        loop = asyncio.get_event_loop()
        success, _ = await loop.run_in_executor(
            None, lambda: self._run_simctl("io", udid, "screenshot", str(filepath))
        )

        return str(filepath) if success else ""

    async def _validate_device(
        self,
        instance: SimulatorInstance,
        screens: list[str],
    ) -> ValidationResult:
        """Run validation on a single device."""
        if instance.status != SimulatorStatus.READY:
            return ValidationResult(
                device=instance.profile,
                simulator_udid=instance.udid,
                error=instance.error or "Simulator not ready",
            )

        validations: list[ScreenValidation] = []
        passed = 0
        failed = 0

        for screen_name in screens:
            start = time.time()
            screenshot_path = await self._capture_screenshot(
                instance.udid, instance.profile.name, screen_name
            )
            duration = (time.time() - start) * 1000

            screen_passed = bool(screenshot_path)
            if screen_passed:
                passed += 1
            else:
                failed += 1

            validations.append(ScreenValidation(
                screen_name=screen_name,
                device_name=instance.profile.name,
                passed=screen_passed,
                screenshot_path=screenshot_path,
                duration_ms=duration,
            ))

        total_duration = sum(v.duration_ms for v in validations)

        return ValidationResult(
            device=instance.profile,
            simulator_udid=instance.udid,
            screens_validated=len(screens),
            screens_passed=passed,
            screens_failed=failed,
            validations=validations,
            total_duration_ms=total_duration,
        )

    async def _shutdown_simulator(self, instance: SimulatorInstance) -> None:
        """Shutdown a simulator instance."""
        if instance.udid:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None, lambda: self._run_simctl("shutdown", instance.udid)
            )

    async def run(
        self,
        screens: list[str],
        app_name: str = "",
        scheme: str = "",
        shutdown_after: bool = True,
    ) -> OrchestratorReport:
        """Run parallel validation across all devices."""
        console.print(f"\n[bold cyan]Multi-Simulator Validation[/bold cyan]")
        console.print(f"  Devices: {len(self.devices)}")
        console.print(f"  Screens: {len(screens)}\n")

        # Find/create simulators
        instances = [self._find_or_create_simulator(d) for d in self.devices]

        # Boot in parallel
        console.print("[dim]Booting simulators...[/dim]")
        booted = await asyncio.gather(
            *[self._boot_simulator(inst) for inst in instances]
        )

        for inst in booted:
            status_color = "green" if inst.status == SimulatorStatus.READY else "red"
            console.print(
                f"  [{status_color}]{inst.profile.name}[/{status_color}]: "
                f"{inst.status.value} ({inst.boot_time_ms:.0f}ms)"
            )

        # Validate in parallel
        console.print("\n[dim]Running validation...[/dim]")
        results = await asyncio.gather(
            *[self._validate_device(inst, screens) for inst in booted]
        )

        devices_passed = sum(1 for r in results if r.all_passed)
        devices_failed = sum(1 for r in results if not r.all_passed)
        total_screens = sum(r.screens_validated for r in results)
        total_issues = sum(
            len(v.issues) for r in results for v in r.validations
        )

        # Shutdown
        if shutdown_after:
            console.print("\n[dim]Shutting down simulators...[/dim]")
            await asyncio.gather(
                *[self._shutdown_simulator(inst) for inst in booted]
            )

        report = OrchestratorReport(
            app_name=app_name,
            scheme=scheme,
            devices=list(results),
            total_devices=len(self.devices),
            devices_passed=devices_passed,
            devices_failed=devices_failed,
            total_screens=total_screens,
            total_issues=total_issues,
            completed_at=datetime.now(),
        )

        _print_report(report)
        return report

    def run_sync(
        self,
        screens: list[str],
        app_name: str = "",
        scheme: str = "",
    ) -> OrchestratorReport:
        """Synchronous wrapper for run()."""
        return asyncio.run(self.run(screens, app_name, scheme))


def _print_report(report: OrchestratorReport) -> None:
    from rich.table import Table

    table = Table(title="Device Validation Matrix")
    table.add_column("Device", style="bold")
    table.add_column("Screens", justify="right")
    table.add_column("Passed", justify="right")
    table.add_column("Failed", justify="right")
    table.add_column("Status")

    for result in report.devices:
        status = "[green]PASS[/green]" if result.all_passed else "[red]FAIL[/red]"
        if result.error:
            status = f"[red]ERROR: {result.error[:40]}[/red]"
        table.add_row(
            result.device.name,
            str(result.screens_validated),
            str(result.screens_passed),
            str(result.screens_failed),
            status,
        )

    console.print(table)

    overall = "[green]ALL DEVICES PASSED[/green]" if report.all_passed else "[red]DEVICE FAILURES[/red]"
    console.print(f"\n  Result: {overall}")
    console.print(f"  Total screenshots: {report.total_screens}")
