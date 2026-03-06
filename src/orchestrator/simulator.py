"""iOS simulator management — boot, install, screenshot, shutdown."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from rich.console import Console

from .models import DeviceStatus, ScreenshotCapture, SimulatorDevice

console = Console()


def _run_cmd(args: list[str], timeout: int = 60) -> tuple[bool, str]:
    """Run a subprocess command and return (success, output)."""
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout
        )
        return result.returncode == 0, (result.stdout + result.stderr).strip()
    except subprocess.TimeoutExpired:
        return False, f"Command timed out after {timeout}s"
    except Exception as e:
        return False, str(e)


def list_available_simulators() -> list[SimulatorDevice]:
    """List all available iOS simulators using simctl."""
    success, output = _run_cmd(["xcrun", "simctl", "list", "devices", "--json"])
    if not success:
        console.print(f"[red]Failed to list simulators: {output}[/red]")
        return []

    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return []

    devices: list[SimulatorDevice] = []
    for runtime, device_list in data.get("devices", {}).items():
        os_version = runtime.split(".")[-1] if "." in runtime else runtime
        # Extract readable OS version
        if "iOS" in runtime:
            parts = runtime.split("SimRuntime.iOS-")
            if len(parts) > 1:
                os_version = "iOS " + parts[1].replace("-", ".")

        for dev in device_list:
            if dev.get("isAvailable", False):
                status = DeviceStatus.BOOTED if dev.get("state") == "Booted" else DeviceStatus.AVAILABLE
                devices.append(
                    SimulatorDevice(
                        udid=dev["udid"],
                        name=dev["name"],
                        device_type=dev.get("deviceTypeIdentifier", ""),
                        runtime=runtime,
                        status=status,
                        os_version=os_version,
                    )
                )

    return devices


def find_devices_by_names(names: list[str]) -> list[SimulatorDevice]:
    """Find specific simulators by name."""
    all_devices = list_available_simulators()
    matched: list[SimulatorDevice] = []
    for name in names:
        for dev in all_devices:
            if name.lower() in dev.name.lower() and dev not in matched:
                matched.append(dev)
                break
    return matched


def boot_simulator(device: SimulatorDevice) -> tuple[bool, str]:
    """Boot a simulator device."""
    if device.status == DeviceStatus.BOOTED:
        return True, "Already booted"
    success, output = _run_cmd(["xcrun", "simctl", "boot", device.udid])
    return success, output


def shutdown_simulator(device: SimulatorDevice) -> tuple[bool, str]:
    """Shutdown a simulator device."""
    success, output = _run_cmd(["xcrun", "simctl", "shutdown", device.udid])
    return success, output


def install_app(device: SimulatorDevice, app_path: str) -> tuple[bool, str]:
    """Install an app on a simulator."""
    success, output = _run_cmd(["xcrun", "simctl", "install", device.udid, app_path])
    return success, output


def launch_app(device: SimulatorDevice, bundle_id: str) -> tuple[bool, str]:
    """Launch an app on a simulator."""
    success, output = _run_cmd(["xcrun", "simctl", "launch", device.udid, bundle_id])
    return success, output


def terminate_app(device: SimulatorDevice, bundle_id: str) -> tuple[bool, str]:
    """Terminate an app on a simulator."""
    success, output = _run_cmd(["xcrun", "simctl", "terminate", device.udid, bundle_id])
    return success, output


def take_screenshot(
    device: SimulatorDevice,
    output_dir: Path,
    screen_name: str = "screen",
) -> ScreenshotCapture | None:
    """Capture a screenshot from a simulator."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = device.name.replace(" ", "_")
    filename = f"{safe_name}_{screen_name}.png"
    filepath = output_dir / filename

    success, output = _run_cmd([
        "xcrun", "simctl", "io", device.udid, "screenshot", str(filepath)
    ])

    if not success:
        console.print(f"[yellow]Screenshot failed for {device.name}: {output}[/yellow]")
        return None

    return ScreenshotCapture(
        device_udid=device.udid,
        device_name=device.name,
        screen_name=screen_name,
        file_path=str(filepath),
    )


def build_for_simulator(
    project_path: str,
    scheme: str,
    device: SimulatorDevice,
) -> tuple[bool, str]:
    """Build the app for a specific simulator."""
    destination = f"platform=iOS Simulator,id={device.udid}"
    success, output = _run_cmd(
        [
            "xcodebuild",
            "-project", project_path,
            "-scheme", scheme,
            "-destination", destination,
            "-configuration", "Debug",
            "build",
        ],
        timeout=300,
    )
    return success, output


def get_app_container(device: SimulatorDevice, bundle_id: str) -> str | None:
    """Get the app container path on a simulator."""
    success, output = _run_cmd([
        "xcrun", "simctl", "get_app_container", device.udid, bundle_id
    ])
    return output.strip() if success else None
