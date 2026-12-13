#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = ["cadquery>=2.7", "numpy", "typer"]
# ///
"""Build models: run each CadQuery model's script and render every .scad file.

Usage: uv run build_models.py [DIR ...]   (default: every model directory)

A directory's CadQuery entry point is <dir>/<dir>.py, or <dir>/build.py if that
does not exist. It runs from inside its directory, so outputs land next to it.
.scad files anywhere under the directory are rendered to .stl + .png with
OpenSCAD (see openscad_all.py).
"""

import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

from openscad_all import main as render_scad

ROOT = Path(__file__).resolve().parent


def model_dirs() -> list[Path]:
    return sorted(
        d for d in ROOT.iterdir() if d.is_dir() and not d.name.startswith((".", "_"))
    )


def entry_point(d: Path) -> Path | None:
    for name in (f"{d.name}.py", "build.py"):
        if (d / name).is_file():
            return d / name
    return None


def build(d: Path) -> None:
    if script := entry_point(d):
        print(f"== {script.relative_to(ROOT)}", flush=True)
        subprocess.run([sys.executable, script.name], cwd=d, check=True)
    if any(d.rglob("*.scad")):
        print(f"== {d.relative_to(ROOT)}/**/*.scad", flush=True)
        render_scad(d)


def main(
    dirs: Annotated[
        list[Path] | None,
        typer.Argument(help="Model directories to build (default: all)"),
    ] = None,
) -> None:
    targets = [d.resolve() for d in dirs] if dirs else model_dirs()
    for d in targets:
        if not d.is_dir():
            raise typer.BadParameter(f"{d} is not a directory")
        build(d)


if __name__ == "__main__":
    typer.run(main)
