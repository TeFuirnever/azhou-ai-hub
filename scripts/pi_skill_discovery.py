"""Read Pi's native project Skill catalog through an offline RPC session."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import json
import os
from pathlib import Path
import signal
import tempfile

if __package__:
    from .harness_skill_discovery import DiscoveryError, SkillEntry
else:
    from harness_skill_discovery import DiscoveryError, SkillEntry


TIMEOUT_SECONDS = 10
CLEANUP_SECONDS = 1
LINE_LIMIT = 2 * 1024 * 1024


async def _catalog(project: Path, agent_dir: str) -> list:
    loop = asyncio.get_running_loop()
    posix = os.name == "posix"
    transport, protocol = await loop.subprocess_exec(
        lambda: asyncio.subprocess.SubprocessStreamProtocol(LINE_LIMIT, loop),
        "pi", "--agent-dir", agent_dir, "--offline", "--mode", "rpc", "--approve",
        "--no-session", "--no-tools", "--no-extensions", "--no-mcp", "--no-context-files",
        cwd=project, start_new_session=posix, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    process = asyncio.subprocess.Process(transport, protocol, loop)
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            assert process.stdin is not None and process.stdout is not None
            process.stdin.write(b'{"id":"hub-doctor","type":"get_commands"}\n')
            await process.stdin.drain()
            while line := await process.stdout.readline():
                reply = json.loads(line)
                if not isinstance(reply, dict):
                    raise DiscoveryError("Pi returned an invalid RPC message.")
                if reply.get("id") != "hub-doctor":
                    continue
                data = reply.get("data")
                if (
                    reply.get("type") != "response" or reply.get("command") != "get_commands"
                    or reply.get("success") is not True or not isinstance(data, dict)
                    or not isinstance(data.get("commands"), list)
                ):
                    raise DiscoveryError("Pi did not return a usable command catalog.")
                return data["commands"]
            raise DiscoveryError("Pi exited before returning its command catalog.")
    finally:
        try:
            if posix:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
        finally:
            transport.close()
            try:
                await asyncio.wait_for(process.wait(), timeout=CLEANUP_SECONDS)
            except TimeoutError as exc:
                raise DiscoveryError("Could not confirm that the Pi catalog process stopped.") from exc


def read_skills(project: Path, names: set[str]) -> tuple[list[SkillEntry], bool]:
    try:
        with tempfile.TemporaryDirectory(prefix="azhou-pi-catalog-") as agent_dir:
            commands = asyncio.run(_catalog(project, agent_dir))
    except FileNotFoundError as exc:
        raise DiscoveryError("Pi CLI is unavailable. Make the pi executable available in this terminal.") from exc
    except TimeoutError as exc:
        raise DiscoveryError(f"Pi did not return its catalog within {TIMEOUT_SECONDS} seconds.") from exc
    except (OSError, ValueError) as exc:
        raise DiscoveryError("Could not read the Pi skill catalog.") from exc

    entries: list[SkillEntry] = []
    for row in commands:
        if not isinstance(row, dict):
            raise DiscoveryError("Pi returned an invalid catalog entry.")
        if row.get("source") != "skill":
            continue
        name = row.get("name")
        if not isinstance(name, str) or not name.startswith("skill:"):
            raise DiscoveryError("Pi returned an invalid Skill name.")
        name = name.removeprefix("skill:")
        if name not in names:
            continue
        info = row.get("sourceInfo")
        if not isinstance(info, dict) or info.get("scope") != "project":
            raise DiscoveryError("Pi did not prove project scope for a selected Skill.")
        path = info.get("path")
        if not isinstance(path, str) or not Path(path).is_absolute():
            raise DiscoveryError("Pi did not return an absolute path for a selected Skill.")
        entries.append(SkillEntry(name=name, path=path, scope="project", enabled=True))
    return entries, False
