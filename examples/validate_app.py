"""Example: Run parallel validation across iPhone SE, iPhone 15, and iPad."""

import asyncio
from pathlib import Path
from orchestrator.models import DeviceProfile
from orchestrator.orchestrator import SimulatorOrchestrator

# Define screens to validate
screens = [
    "home-screen",
    "settings-page",
    "profile-view",
    "detail-modal",
    "tab-bar-layout",
]

# Use default device matrix (iPhone SE, iPhone 15, iPad)
orchestrator = SimulatorOrchestrator(
    evidence_dir=Path("./evidence"),
)

report = asyncio.run(
    orchestrator.run(
        screens=screens,
        app_name="MyApp",
        scheme="MyApp",
    )
)

print(f"\nDevices: {report.total_devices}")
print(f"Passed: {report.devices_passed}")
print(f"Failed: {report.devices_failed}")
print(f"Total screenshots: {report.total_screens}")

if report.unique_issues:
    print("\nUnique issues found:")
    for issue in report.unique_issues:
        print(f"  - {issue}")
