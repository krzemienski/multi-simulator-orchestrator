# Multi-Simulator Orchestrator

> Running 5 iOS simulators in parallel cut validation time from 47 minutes to 9 — here is the orchestration layer that made it work

Boot, install, and validate an iOS app across multiple simulator devices in parallel using `xcrun simctl`. Built to catch device-specific layout issues, safe area violations, and Dynamic Type failures before they reach production.

## Architecture

```mermaid
flowchart LR
    A[Device Matrix<br/>profiles] --> B[Simulator Boot<br/>parallel xcrun]
    B --> C[App Install<br/>& Launch]
    C --> D[Screen Validation<br/>per device]
    D --> E[Screenshot<br/>Capture]
    E --> F[Device Result<br/>pass / fail]
    F --> G[Orchestrator<br/>Report]

    style B fill:#6366f1,color:#fff
    style D fill:#22d3ee,color:#000
```

## Quick Start

```bash
git clone https://github.com/krzemienski/multi-simulator-orchestrator.git
cd multi-simulator-orchestrator
pip install -e .
```

Requires: Xcode with `xcrun simctl` available, macOS.

## Usage

```bash
# List available simulator devices and runtimes
orchestrator devices

# Run validation across default device matrix
orchestrator run --scheme MyApp --app-path ./build/MyApp.app

# Run with custom device matrix
orchestrator run --scheme MyApp --app-path ./build/MyApp.app \
    --devices "iPhone SE (3rd generation),iPhone 15 Pro,iPad mini (6th generation)"

# Initialize a device matrix config
orchestrator init --output matrix.yaml
```

### Python API

```python
from orchestrator import SimulatorOrchestrator, DeviceProfile

devices = [
    DeviceProfile(
        name="iPhone SE",
        device_type="iPhone SE (3rd generation)",
        runtime="iOS-17-2",
        screen_size="375x667",
    ),
    DeviceProfile(
        name="iPhone 15 Pro",
        device_type="iPhone 15 Pro",
        runtime="iOS-17-2",
        screen_size="393x852",
    ),
]

orch = SimulatorOrchestrator(
    devices=devices,
    scheme="MyApp",
    app_path="./build/MyApp.app",
    parallel=True,
    max_workers=3,
)

report = orch.run()
print(f"Devices: {report.total_devices}")
print(f"Passed: {report.devices_passed}")
for issue in report.unique_issues:
    print(f"  - {issue}")
```

### Default Device Matrix

| Device | Screen | Safe Area | Use Case |
|--------|--------|-----------|----------|
| iPhone SE (3rd gen) | 375x667 | 20/0 | Smallest current iPhone |
| iPhone 15 | 390x844 | 59/34 | Standard size |
| iPhone 15 Pro Max | 430x932 | 59/34 | Largest iPhone |
| iPad mini (6th gen) | 744x1133 | 24/20 | Compact tablet |
| iPad Pro 12.9" | 1024x1366 | 24/20 | Full-size tablet |

### Validation Checks

The orchestrator captures screenshots and validates:
- **Layout integrity** — Elements visible and not overlapping
- **Safe area compliance** — Content respects device safe areas
- **Dynamic Type** — Text scales correctly at accessibility sizes
- **Orientation** — Portrait and landscape rendering
- **Dark mode** — Appearance adapts to system setting

## From the Blog

This is the companion repo for [Agentic Development #30: 5 Simulators, 1 Command: Parallel iOS Validation](https://agenticdevelopment.com/posts/post-30-multi-simulator-orchestration).

Key findings from the post:
- Parallel boot with `ThreadPoolExecutor` cut total validation from 47 to 9 minutes
- iPhone SE consistently caught the most layout bugs (small screen forces constraint issues)
- iPad Pro revealed navigation patterns that broke at wide widths
- Automatic screenshot capture produced 321 validation images per run across 5 devices

## License

MIT
