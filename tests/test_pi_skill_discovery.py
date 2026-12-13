"""Verify Pi's live-catalog process boundary without invoking a model."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from scripts import pi_skill_discovery as discovery


class StandaloneFactoryTest(unittest.TestCase):
    def test_packaged_factory_loads_both_adapters_without_scripts_on_sys_path(self) -> None:
        checkout = Path(__file__).resolve().parents[1]
        subprocess.run(
            [sys.executable, "-E", "-S", "-B", "-c",
             "from scripts.harness_skill_discovery import catalog_adapter; "
             "assert all(callable(catalog_adapter(host).reader()) for host in ('codex', 'pi'))"],
            cwd=checkout, check=True, capture_output=True, timeout=10,
        )


class PiCatalogTest(unittest.IsolatedAsyncioTestCase):
    async def test_catalog_is_offline_project_scoped_and_closes_its_process_group(self) -> None:
        for failure in (None, "no response", "exited", "cleanup timeout"):
            with self.subTest(failure=failure):
                project = Path(tempfile.gettempdir()).resolve()
                stdout = asyncio.StreamReader()
                if failure in (None, "cleanup timeout"):
                    result = {"id": "hub-doctor", "type": "response", "command": "get_commands",
                              "success": True, "data": {"commands": []}}
                    stdout.feed_data((json.dumps(result) + "\n").encode())
                elif failure == "exited":
                    stdout.feed_eof()
                process = SimpleNamespace(
                    pid=4096, stdout=stdout, wait=mock.AsyncMock(return_value=0),
                    stdin=SimpleNamespace(write=mock.Mock(), drain=mock.AsyncMock()),
                )
                if failure == "cleanup timeout":
                    async def wait_forever() -> None:
                        await asyncio.Event().wait()

                    process.wait.side_effect = wait_forever
                transport = SimpleNamespace(close=mock.Mock())
                spawn = mock.AsyncMock(return_value=(transport, object()))
                loop = asyncio.get_running_loop()
                with (
                    mock.patch.object(discovery.os, "killpg", create=True) as kill_group,
                    mock.patch.object(loop, "subprocess_exec", spawn),
                    mock.patch.object(discovery.asyncio.subprocess, "Process", return_value=process),
                    mock.patch.object(discovery, "TIMEOUT_SECONDS", .02 if failure == "no response" else 10),
                    mock.patch.object(discovery, "CLEANUP_SECONDS", .02 if failure == "cleanup timeout" else 1),
                ):
                    if failure == "no response":
                        with self.assertRaises(TimeoutError):
                            await discovery._catalog(project, "/temporary-profile")
                    elif failure:
                        with self.assertRaises(discovery.DiscoveryError):
                            await discovery._catalog(project, "/temporary-profile")
                    else:
                        self.assertEqual([], await discovery._catalog(project, "/temporary-profile"))
                self.assertEqual(project, spawn.await_args.kwargs["cwd"])
                self.assertEqual(os.name == "posix", spawn.await_args.kwargs["start_new_session"])
                self.assertIn("--offline", spawn.await_args.args)
                self.assertIn("--no-mcp", spawn.await_args.args)
                self.assertIn("--no-extensions", spawn.await_args.args)
                self.assertEqual("get_commands", json.loads(process.stdin.write.call_args.args[0])["type"])
                if os.name == "posix":
                    kill_group.assert_called_once_with(process.pid, signal.SIGKILL)
                else:
                    kill_group.assert_not_called()
                transport.close.assert_called_once_with()
