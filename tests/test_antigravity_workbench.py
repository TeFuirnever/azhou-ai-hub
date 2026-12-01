"""Include the Workbench Antigravity behavior suite in the Hub gate."""
import importlib.util
from pathlib import Path
import unittest


def load_tests(loader, tests, pattern):
    path = Path(__file__).resolve().parents[1] / "packages/azhou-agent-inspector/test/antigravity_monitor_test.py"
    spec = importlib.util.spec_from_file_location("azhou_antigravity_monitor_tests", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return loader.loadTestsFromModule(module)
