"""CLI entry point for multi-simulator orchestrator."""

from __future__ import annotations

import asyncio
from pathlib import Path

import click
from rich.console import Console

from .models import DeviceProfile
from .orchestrator import DEFAULT_DEVICE_MATRIX, SimulatorOrchestrator

console = Console()


@click.group()
@click.version_option(version="0.1.0")
def cli() -> None:
    """Multi-simulator parallel validation for iOS apps."""


@cli.command()
@click.option("--app", "-a", default="MyApp", help="App name")
@click.option("--scheme", "-s", default="MyApp", help="Xcode scheme")
@click.option("--screens", "-S", multiple=True, default=["home", "settings", "profile"])
@click.option("--evidence-dir", "-e", type=click.Path(path_type=Path), default=Path("./evidence"))
@click.option("--no-shutdown", is_flag=True, help="Keep simulators running after validation")
def validate(app: str, scheme: str, screens: tuple[str, ...], evidence_dir: Path, no_shutdown: bool) -> None:
    """Run parallel validation across the default device matrix."""
    orchestrator = SimulatorOrchestrator(evidence_dir=evidence_dir)
    report = asyncio.run(
        orchestrator.run(
            screens=list(screens),
            app_name=app,
            scheme=scheme,
            shutdown_after=not no_shutdown,
        )
    )

    if not report.all_passed:
        raise SystemExit(1)


@cli.command()
def devices() -> None:
    """List the default device matrix."""
    console.print("\n[bold]Default Device Matrix:[/bold]\n")
    for device in DEFAULT_DEVICE_MATRIX:
        console.print(f"  {device.name}")
        console.print(f"    Type: {device.device_type}")
        console.print(f"    Runtime: {device.runtime}")
        console.print(f"    Screen: {device.screen_size}")
        console.print()


if __name__ == "__main__":
    cli()
