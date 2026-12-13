"""Select a native Skill catalog adapter at the CLI boundary."""

from __future__ import annotations

from importlib import import_module
from pathlib import Path
from typing import NamedTuple, Protocol, TypedDict


class SkillEntry(TypedDict):
    name: str
    path: str
    scope: str
    enabled: bool


class DiscoveryError(RuntimeError):
    """The selected harness did not provide usable catalog evidence."""


class SkillCatalogReader(Protocol):
    def __call__(self, project: Path, names: set[str]) -> tuple[list[SkillEntry], bool]: ...


class CatalogAdapter(NamedTuple):
    label: str
    module: str
    needs_trust: bool = False

    def reader(self) -> SkillCatalogReader:
        prefix = f"{__package__}." if __package__ else ""
        return import_module(prefix + self.module).read_skills


ADAPTERS = {
    "codex": CatalogAdapter("Codex", "codex_skill_discovery"),
    "pi": CatalogAdapter("Pi", "pi_skill_discovery", needs_trust=True),
    "dsh": CatalogAdapter("DeepSeek Harness", "dsh_skill_discovery", needs_trust=True),
}


def catalog_adapter(host: str) -> CatalogAdapter:
    try:
        return ADAPTERS[host]
    except KeyError:
        raise DiscoveryError(f"No native Skill catalog adapter for {host!r}. Available: {', '.join(ADAPTERS)}.") from None
