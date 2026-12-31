"""The core package has to stay usable without Home Assistant."""

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).parents[2]
CODE = """
import importlib, pkgutil, sys, types
package = types.ModuleType("gravitrax")
package.__path__ = [sys.argv[1]]
sys.modules["gravitrax"] = package
core = importlib.import_module("gravitrax.core")
names = [module.name for module in pkgutil.iter_modules(core.__path__)]
for name in names:
    importlib.import_module(f"gravitrax.core.{name}")
assert "device" in names and "ble" in names, names
loaded = [name for name in sys.modules if name.split(".")[0] == "homeassistant"]
assert not loaded, loaded
"""


def test_core_does_not_import_home_assistant() -> None:
    """Load every core module in a process of its own."""
    package = ROOT / "custom_components" / "marble_run"
    subprocess.run(
        [sys.executable, "-c", CODE, str(package)], check=True, timeout=60, cwd=ROOT
    )
