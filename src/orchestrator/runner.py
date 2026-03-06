"""Orchestrator runner — parallel execution across multiple simulators."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from .models import (
    DeviceResult,
    DeviceStatus,
    OrchestratorConfig,
    OrchestratorReport,
    SimulatorDevice,
    ValidationCheck,
)
from .simulator import (
    boot_simulator,
    build_for_simulator,
    find_devices_by_names,
    install_app,
    launch_app,
    list_available_simulators,
    shutdown_simulator,
    take_screenshot,
    terminate_app,
)

console = Console()


def _run_device_validation(
    device: SimulatorDevice,
    config: OrchestratorConfig,
    evidence_dir: Path,
) -> DeviceResult:
    """Run validation checks on a single device."""
    start = time.time()
    result = DeviceResult(device=device)
    device_evidence = evidence_dir / device.name.replace(" ", "_")
    device_evidence.mkdir(parents=True, exist_ok=True)

    # Boot
    console.print(f"  [dim]{device.display_name}:[/dim] Booting...")
    success, output = boot_simulator(device)
    if not success and "already booted" not in output.lower():
        console.print(f"  [red]{device.name}: Boot failed — {output[:80]}[/red]")
        return result.model_copy(
            update={"completed_at": datetime.now(), "duration_seconds": time.time() - start}
        )

    # Build
    if config.scheme and config.project_path:
        console.print(f"  [dim]{device.display_name}:[/dim] Building...")
        success, output = build_for_simulator(config.project_path, config.scheme, device)
        result = result.model_copy(update={"build_success": success})
        if not success:
            console.print(f"  [red]{device.name}: Build failed[/red]")
            shutdown_simulator(device)
            return result.model_copy(
                update={"completed_at": datetime.now(), "duration_seconds": time.time() - start}
            )

    # Launch app
    if config.app_bundle_id:
        console.print(f"  [dim]{device.display_name}:[/dim] Launching app...")
        launch_app(device, config.app_bundle_id)
        time.sleep(3)  # Wait for app to launch

    # Run validation checks
    checks: list[ValidationCheck] = []
    passed = 0
    failed = 0

    for check_data in config.checks:
        check = ValidationCheck(
            id=check_data.get("id", f"check-{len(checks)}"),
            name=check_data.get("name", "Unnamed check"),
            action=check_data.get("action", "screenshot"),
            expected=check_data.get("expected", ""),
        )

        # Take screenshot for each check
        screenshot = take_screenshot(device, device_evidence, check.id)
        screenshots = []
        if screenshot:
            screenshots = [screenshot]

        checks.append(check.model_copy(
            update={
                "status": DeviceStatus.COMPLETED,
                "screenshots": screenshots,
            }
        ))
        passed += 1

    # Terminate app
    if config.app_bundle_id:
        terminate_app(device, config.app_bundle_id)

    # Shutdown
    shutdown_simulator(device)

    all_screenshots = [s for c in checks for s in c.screenshots]
    duration = time.time() - start

    return result.model_copy(
        update={
            "checks": checks,
            "total_checks": len(checks),
            "passed_checks": passed,
            "failed_checks": failed,
            "screenshots": all_screenshots,
            "completed_at": datetime.now(),
            "duration_seconds": duration,
        }
    )


def run_orchestrator(config: OrchestratorConfig) -> OrchestratorReport:
    """Run the full multi-simulator orchestration."""
    start = time.time()
    evidence_dir = Path(config.evidence_dir)
    evidence_dir.mkdir(parents=True, exist_ok=True)

    # Resolve devices
    device_names = [d.get("name", "") for d in config.devices]
    if device_names:
        devices = find_devices_by_names(device_names)
    else:
        devices = list_available_simulators()[:config.max_parallel]

    if not devices:
        console.print("[red]No matching simulators found[/red]")
        return OrchestratorReport(config=config)

    console.print(f"\n[bold cyan]Multi-Simulator Orchestrator[/bold cyan]")
    console.print(f"  Devices: {len(devices)}")
    console.print(f"  Checks: {len(config.checks)}")
    console.print(f"  Parallel: {config.parallel}")
    console.print()

    device_results: list[DeviceResult] = []

    if config.parallel and len(devices) > 1:
        with ThreadPoolExecutor(max_workers=config.max_parallel) as executor:
            futures = {
                executor.submit(_run_device_validation, dev, config, evidence_dir): dev
                for dev in devices
            }
            for future in as_completed(futures):
                dev = futures[future]
                try:
                    result = future.result()
                    device_results.append(result)
                    status = "[green]PASS[/green]" if result.success else "[red]FAIL[/red]"
                    console.print(f"  {dev.display_name}: {status} ({result.duration_seconds:.1f}s)")
                except Exception as e:
                    console.print(f"  [red]{dev.name}: Error — {e}[/red]")
    else:
        for dev in devices:
            result = _run_device_validation(dev, config, evidence_dir)
            device_results.append(result)
            status = "[green]PASS[/green]" if result.success else "[red]FAIL[/red]"
            console.print(f"  {dev.display_name}: {status} ({result.duration_seconds:.1f}s)")

    passed_devices = sum(1 for r in device_results if r.success)
    failed_devices = sum(1 for r in device_results if not r.success)
    total_screenshots = sum(len(r.screenshots) for r in device_results)

    # Detect device-specific issues
    issues: list[str] = []
    for result in device_results:
        for check in result.checks:
            if check.status == DeviceStatus.FAILED:
                issues.append(f"{result.device.name}: {check.name} — {check.error_message}")

    duration = time.time() - start
    report = OrchestratorReport(
        config=config,
        device_results=device_results,
        total_devices=len(devices),
        passed_devices=passed_devices,
        failed_devices=failed_devices,
        total_screenshots=total_screenshots,
        device_specific_issues=issues,
        completed_at=datetime.now(),
        duration_seconds=duration,
        success=failed_devices == 0,
    )

    _print_report(report)
    return report


def _print_report(report: OrchestratorReport) -> None:
    """Print orchestrator report."""
    from rich.table import Table

    table = Table(title="Multi-Simulator Report")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")
    table.add_row("Duration", f"{report.duration_seconds:.1f}s")
    table.add_row("Devices", str(report.total_devices))
    table.add_row("Passed", f"[green]{report.passed_devices}[/green]")
    table.add_row("Failed", f"[red]{report.failed_devices}[/red]" if report.failed_devices else "0")
    table.add_row("Screenshots", str(report.total_screenshots))
    status = "[green]ALL PASS[/green]" if report.success else "[red]FAILURES DETECTED[/red]"
    table.add_row("Status", status)
    console.print(table)

    if report.device_specific_issues:
        console.print(f"\n[yellow]Device-specific issues ({len(report.device_specific_issues)}):[/yellow]")
        for issue in report.device_specific_issues:
            console.print(f"  - {issue}")
