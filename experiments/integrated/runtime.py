"""Check the interpreter that will execute G4, including binary package imports."""
from importlib import import_module, metadata
from pathlib import Path
import os
import platform
import sys

ROOT = Path(__file__).resolve().parents[2]
REPAIR = "From the G4 root: python3.12 -m venv .venv && uv pip install --python .venv/bin/python -r runtime/requirements.txt; use scripts/g4-python"


def check():
    requirements = (ROOT / "runtime/requirements.txt").read_text().splitlines()
    expected_python = (ROOT / "runtime/Dockerfile").read_text().split("FROM python:",1)[1].split("-",1)[0]
    problems = []
    versions = {}
    prefix=Path(sys.prefix).resolve()
    project_env=prefix==(ROOT/".venv").resolve()
    container_env=ROOT==Path("/g4") and prefix==Path("/usr/local") and Path("/.dockerenv").exists()
    if not project_env and not container_env:
        problems.append(f"unexpected Python prefix {prefix}, expected {ROOT / '.venv'} or the registered G4 container")
    executable = Path(sys.executable)
    registered = prefix / "bin/python"
    if (executable.parent.resolve() != registered.parent or not executable.is_file()
            or not os.access(executable, os.X_OK) or not registered.is_file()
            or not executable.samefile(registered)):
        problems.append(f"unexpected Python executable {executable}, expected {registered}")
    if platform.python_version() != expected_python:
        problems.append(f"Python {platform.python_version()}, expected {expected_python}")
    for line in requirements:
        name, wanted = line.strip().split("==")
        try:
            installed = metadata.version(name)
            loaded = import_module(name).__version__
        except Exception as error:
            problems.append(f"{name}=={wanted} unavailable ({error})")
            continue
        if installed != wanted or loaded != wanted:
            problems.append(f"{name}=={wanted} required, installed {installed}, imported {loaded}")
        versions[name] = loaded
    if problems:
        raise RuntimeError(f"G4 runtime {sys.executable}: {', '.join(problems)}. {REPAIR}")
    return dict(interpreter=sys.executable, prefix=str(prefix), python=platform.python_version(), packages=versions)


if __name__ == "__main__":
    try:
        check()
    except RuntimeError as error:
        sys.exit(str(error))
