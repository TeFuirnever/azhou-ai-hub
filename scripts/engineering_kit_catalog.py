"""Resolve reviewed Engineering Kit source identities into native Skill projections."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from enum import StrEnum
import heapq
import re
from typing import Iterable, Mapping

try:
    from .engineering_kit_workflow_projection import WORKFLOWS
except ImportError:
    from engineering_kit_workflow_projection import WORKFLOWS


class CatalogError(ValueError):
    pass


_SEGMENT = re.compile(r"[a-z0-9][a-z0-9-]*")
_NATIVE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")


@dataclass(frozen=True, order=True)
class SkillId:
    component: str
    namespace: str
    name: str

    def __post_init__(self) -> None:
        for part in (self.component, self.name, *((self.namespace,) if self.namespace else ())):
            if not _SEGMENT.fullmatch(part):
                raise CatalogError(f"invalid Skill identity segment: {part!r}")

    def __str__(self) -> str:
        return "/".join(filter(None, (self.component, self.namespace, self.name)))


@dataclass(frozen=True)
class Entry:
    id: SkillId
    hard_dependencies: tuple[SkillId, ...] = ()
    optional_dependencies: tuple[SkillId, ...] = ()
    derived_from: SkillId | None = None


class Gate(StrEnum):
    PACKAGED = "packaged"
    ADAPTER_REQUIRED = "adapter-required"
    DISPATCH_REQUIRED = "independent-dispatch-required"
    DEPENDENCY_REQUIRED = "dependency-required"
    NOT_PROJECTED = "not-projected"


@dataclass(frozen=True)
class Projection:
    id: SkillId
    native_name: str
    gate: Gate = Gate.PACKAGED


@dataclass(frozen=True)
class ResolvedSkill:
    entry: Entry
    projection: Projection | None
    gate: Gate
    blocked_by: tuple[SkillId, ...] = ()
    missing_optional: tuple[SkillId, ...] = ()

    def record(self) -> dict:
        return {
            "id": str(self.entry.id),
            "derived_from": str(self.entry.derived_from) if self.entry.derived_from else None,
            "hard_dependencies": list(map(str, sorted(self.entry.hard_dependencies))),
            "optional_dependencies": list(map(str, sorted(self.entry.optional_dependencies))),
            "native_name": self.projection.native_name if self.projection else None,
            "gate": self.gate.value,
            "blocked_by": list(map(str, self.blocked_by)),
            "missing_optional": list(map(str, self.missing_optional)),
        }


def _cycle_path(entries: Mapping[SkillId, Entry], remaining: set[SkillId]) -> list[SkillId]:
    visited: set[SkillId] = set()
    for start in sorted(remaining):
        if start in visited:
            continue
        path = [start]
        active = {start: 0}
        stack = [iter(sorted(entries[start].hard_dependencies))]
        while stack:
            next_id = next(stack[-1], None)
            if next_id is None:
                visited.add(path[-1])
                del active[path.pop()]
                stack.pop()
            elif next_id in active:
                return [*path[active[next_id]:], next_id]
            elif next_id in remaining and next_id not in visited:
                active[next_id] = len(path)
                path.append(next_id)
                stack.append(iter(sorted(entries[next_id].hard_dependencies)))
    raise CatalogError("unresolved dependency graph contains no cycle witness")


def resolve(entries: Iterable[Entry], projections: Iterable[Projection]) -> tuple[ResolvedSkill, ...]:
    by_id: dict[SkillId, Entry] = {}
    for entry in entries:
        if entry.id in by_id:
            raise CatalogError(f"duplicate Skill identity: {entry.id}")
        by_id[entry.id] = entry
    dependents: dict[SkillId, list[SkillId]] = defaultdict(list)
    indegree: dict[SkillId, int] = {}
    for entry in by_id.values():
        dependencies = (*entry.hard_dependencies, *entry.optional_dependencies)
        if len(set(dependencies)) != len(dependencies):
            raise CatalogError(f"duplicate dependency: {entry.id}")
        for dependency in dependencies:
            if dependency not in by_id:
                raise CatalogError(f"unknown dependency {dependency} of {entry.id}")
        if entry.derived_from is not None:
            original = by_id.get(entry.derived_from)
            if original is None or original.derived_from is not None or original.id == entry.id:
                raise CatalogError(f"invalid projection origin: {entry.id}")
            if original.id.component != entry.id.component:
                raise CatalogError(f"projection origin belongs to another component: {entry.id}")
        indegree[entry.id] = len(entry.hard_dependencies)
        for prerequisite in entry.hard_dependencies:
            dependents[prerequisite].append(entry.id)

    by_projection: dict[SkillId, Projection] = {}
    native_names: dict[str, str] = {}
    for projection in projections:
        if projection.id not in by_id:
            raise CatalogError(f"unknown projection identity: {projection.id}")
        if projection.id in by_projection:
            raise CatalogError(f"duplicate projection identity: {projection.id}")
        if not isinstance(projection.gate, Gate) or projection.gate not in (
            Gate.PACKAGED, Gate.ADAPTER_REQUIRED, Gate.DISPATCH_REQUIRED,
        ):
            raise CatalogError(f"invalid declared gate for {projection.id}: {projection.gate}")
        if not _NATIVE_NAME.fullmatch(projection.native_name):
            raise CatalogError(f"invalid native name: {projection.native_name!r}")
        key = projection.native_name.casefold()
        if key in native_names:
            raise CatalogError(f"native Skill collision: {native_names[key]} and {projection.native_name}")
        native_names[key] = projection.native_name
        by_projection[projection.id] = projection

    queue = [id for id, degree in indegree.items() if degree == 0]
    heapq.heapify(queue)
    resolved: dict[SkillId, ResolvedSkill] = {}
    while queue:
        id = heapq.heappop(queue)
        entry = by_id[id]
        projection = by_projection.get(id)
        blocked = tuple(sorted(dependency for dependency in entry.hard_dependencies
                               if resolved[dependency].gate != Gate.PACKAGED))
        gate = projection.gate if projection else Gate.NOT_PROJECTED
        if gate == Gate.PACKAGED and blocked:
            gate = Gate.DEPENDENCY_REQUIRED
        resolved[id] = ResolvedSkill(entry, projection, gate, blocked)
        for dependent in dependents[id]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                heapq.heappush(queue, dependent)
    if len(resolved) != len(by_id):
        cycle = _cycle_path(by_id, set(by_id) - set(resolved))
        raise CatalogError("Skill dependency cycle: " + " -> ".join(map(str, cycle)))
    return tuple(replace(row, missing_optional=tuple(sorted(
        dependency for dependency in row.entry.optional_dependencies
        if resolved[dependency].gate != Gate.PACKAGED
    ))) for row in resolved.values())


PSTACK_PORTABLE_PACKAGED = (
    "benchmark-checklist", "bro", "correct", "create-verification-skill", "deslop",
    "fix-ci", "fix-merge-conflicts", "get-pr-comments", "in-your-own-words", "make-pr-easy-to-review",
    "principle-attack-the-premise", "principle-boundary-discipline", "principle-build-the-lever",
    "principle-encode-lessons-in-structure", "principle-exhaust-the-design-space",
    "principle-explain-the-number", "principle-experience-first", "principle-fix-root-causes",
    "principle-foundational-thinking", "principle-guard-the-context-window", "principle-laziness-protocol",
    "principle-make-operations-idempotent", "principle-migrate-callers-then-delete-legacy-apis",
    "principle-minimize-reader-load", "principle-model-the-domain", "principle-never-block-on-the-human",
    "principle-outcome-oriented-execution", "principle-prove-it-works",
    "principle-redesign-from-first-principles", "principle-separate-before-serializing-shared-state",
    "principle-sequence-verifiable-units", "principle-subtract-before-you-add",
    "principle-test-behavior-not-implementation", "principle-type-system-discipline", "reframe",
    "sharpen", "tdd", "technical-writing", "thermo-nuclear-code-quality-review",
    "thermo-nuclear-review", "typescript-best-practices", "unslop", "what-did-i-get-done", "why",
)
PSTACK_PORTABLE_ADAPTER_REQUIRED = (
    "architect", "figure-it-out", "automate-me", "recall", "reflect",
    "babysit", "create-formal-verification-skill", "maintain-formal-verification-skill", "statechart",
    "ketchup", "ketchup-video", "make-bot-ui", "no-prose", "poteto-help", "poteto-mode", "setup-pstack",
    "teach",
)
PSTACK_PORTABLE_DISPATCH_REQUIRED = (
    "arena", "blast-radius", "how", "interrogate", "maintain-verification-skill", "no-comments", "swarm",
    "show-me-your-work", "thermos",
)
TOOLKIT_COLLISIONS = frozenset({"thermos", "thermo-nuclear-review", "thermo-nuclear-code-quality-review"})
_TOOLKIT_PORTABLE_PACKAGED = {
    "cli-for-agent": ("cli-for-agents",),
    "cursor-team-kit": ("control-cli", "control-ui", "verify-this", "pr-review-canvas"),
    "thermos": ("thermo-nuclear-review", "thermo-nuclear-code-quality-review"),
}


def _pstack(name: str) -> SkillId:
    return SkillId("pstack", "", name)


def _toolkit(namespace: str, name: str) -> SkillId:
    return SkillId("cursor-toolkit", namespace, name)


_COMPATIBILITY = SkillId("agent-compatibility", "", "check-agent-compatibility")
SCANNER = SkillId("agent-compatibility", "", "scan-agent-compatibility")
_TOOLKIT_THERMOS = _toolkit("thermos", "thermos")

_HARD_DEPENDENCIES = {
    _pstack("figure-it-out"): (
        _pstack("poteto-mode"), _pstack("show-me-your-work"),
        _pstack("principle-prove-it-works"), _pstack("principle-foundational-thinking"),
        _pstack("principle-sequence-verifiable-units"),
    ),
    _pstack("poteto-mode"): (_pstack("unslop"),),
    _pstack("show-me-your-work"): (_pstack("poteto-mode"), _pstack("unslop")),
    _pstack("typescript-best-practices"): (_pstack("principle-type-system-discipline"),),
    _pstack("principle-explain-the-number"): (_pstack("benchmark-checklist"),),
    _pstack("technical-writing"): (_pstack("unslop"),),
    _pstack("no-prose"): (_pstack("principle-encode-lessons-in-structure"),),
    _pstack("recall"): (_pstack("unslop"),),
    _pstack("automate-me"): (_pstack("unslop"),),
    _pstack("ketchup"): (_pstack("bro"),),
    _pstack("ketchup-video"): (_pstack("ketchup"),),
    _pstack("blast-radius"): (_pstack("arena"), _pstack("unslop")),
    _pstack("teach"): (_pstack("how"), _pstack("why"), _pstack("unslop")),
    _pstack("thermos"): (_pstack("thermo-nuclear-review"), _pstack("thermo-nuclear-code-quality-review")),
    _TOOLKIT_THERMOS: (_toolkit("thermos", "thermo-nuclear-review"),
                      _toolkit("thermos", "thermo-nuclear-code-quality-review")),
}
_OPTIONAL_DEPENDENCIES = {
    _pstack("figure-it-out"): (_pstack("architect"), _pstack("arena")),
    _pstack("poteto-mode"): (
        _pstack("architect"), _pstack("swarm"), _pstack("arena"), _pstack("interrogate"),
        _pstack("technical-writing"), _pstack("no-comments"), _pstack("benchmark-checklist"),
        _pstack("show-me-your-work"), _pstack("figure-it-out"), _pstack("setup-pstack"),
        _toolkit("cursor-team-kit", "control-ui"), _toolkit("cursor-team-kit", "control-cli"),
    ),
    _pstack("architect"): (_pstack("arena"),),
    _pstack("no-prose"): (_pstack("poteto-mode"),),
    _pstack("create-verification-skill"): (_pstack("maintain-verification-skill"),),
    _pstack("create-formal-verification-skill"): (_pstack("maintain-formal-verification-skill"),),
    _pstack("maintain-formal-verification-skill"): (_pstack("create-formal-verification-skill"),),
    _pstack("typescript-best-practices"): (_pstack("principle-boundary-discipline"),),
    _toolkit("cursor-team-kit", "verify-this"): (
        _toolkit("cursor-team-kit", "control-cli"), _toolkit("cursor-team-kit", "control-ui")),
}


def _reviewed_portable_gates() -> dict[SkillId, Gate]:
    pairs = [
        *((_pstack(name), Gate.PACKAGED) for name in PSTACK_PORTABLE_PACKAGED),
        *((_pstack(name), Gate.ADAPTER_REQUIRED) for name in PSTACK_PORTABLE_ADAPTER_REQUIRED),
        *((_pstack(name), Gate.DISPATCH_REQUIRED) for name in PSTACK_PORTABLE_DISPATCH_REQUIRED),
        *((_toolkit(namespace, name), Gate.PACKAGED)
          for namespace, names in _TOOLKIT_PORTABLE_PACKAGED.items() for name in names),
        (_TOOLKIT_THERMOS, Gate.DISPATCH_REQUIRED),
        (_COMPATIBILITY, Gate.DISPATCH_REQUIRED),
        (SCANNER, Gate.PACKAGED),
    ]
    if len({id for id, gate in pairs}) != len(pairs):
        raise CatalogError("duplicate reviewed portable Skill identity")
    return dict(pairs)


def inventory(pstack_names: Iterable[str], toolkit_selection: Mapping[str, Iterable[str]],
              compatibility_name: str) -> tuple[Entry, ...]:
    ids = [
        *(_pstack(name) for name in pstack_names),
        *(_toolkit(namespace, name) for namespace, names in toolkit_selection.items() for name in names),
        SkillId("agent-compatibility", "", compatibility_name),
        SCANNER,
    ]
    if len(set(ids)) != len(ids):
        raise CatalogError("duplicate source Skill identity")
    reviewed = set(_reviewed_portable_gates())
    actual = set(ids)
    if actual != reviewed:
        missing, added = sorted(reviewed - actual), sorted(actual - reviewed)
        raise CatalogError("source Skill inventory changed; review projections: missing "
                           + ", ".join(map(str, missing)) + "; added " + ", ".join(map(str, added)))
    return tuple(Entry(id, _HARD_DEPENDENCIES.get(id, ()), _OPTIONAL_DEPENDENCIES.get(id, ()),
                       _COMPATIBILITY if id == SCANNER else None) for id in sorted(ids))


def _native_name(id: SkillId) -> str:
    if id.component == "cursor-toolkit" and id.name in TOOLKIT_COLLISIONS:
        return "cursor-toolkit-" + id.name
    return id.name


def codex_projections(entries: Iterable[Entry]) -> tuple[Projection, ...]:
    return tuple(Projection(entry.id, _native_name(entry.id)) for entry in entries
                 if entry.derived_from is None)


def pi_projections(entries: Iterable[Entry]) -> tuple[Projection, ...]:
    gates = _reviewed_portable_gates()
    for name in WORKFLOWS:
        gates[_pstack(name)] = Gate.PACKAGED
    return tuple(Projection(entry.id, _native_name(entry.id), gates[entry.id]) for entry in entries)

def antigravity_projections(entries: Iterable[Entry]) -> tuple[Projection, ...]:
    """Reviewed CLI registration on agy 1.6.1; not invocation or dispatch."""
    gates = _reviewed_portable_gates()
    return tuple(Projection(entry.id, _native_name(entry.id), gates[entry.id]) for entry in entries)


ZCODE_PSTACK = frozenset({
    "benchmark-checklist",
    "bro",
    "principle-attack-the-premise",
    "principle-boundary-discipline",
    "principle-build-the-lever",
    "principle-encode-lessons-in-structure",
    "principle-exhaust-the-design-space",
    "principle-experience-first",
    "principle-explain-the-number",
    "principle-fix-root-causes",
    "principle-foundational-thinking",
    "principle-guard-the-context-window",
    "principle-laziness-protocol",
    "principle-make-operations-idempotent",
    "principle-migrate-callers-then-delete-legacy-apis",
    "principle-minimize-reader-load",
    "principle-model-the-domain",
    "principle-never-block-on-the-human",
    "principle-outcome-oriented-execution",
    "principle-prove-it-works",
    "principle-redesign-from-first-principles",
    "principle-separate-before-serializing-shared-state",
    "principle-sequence-verifiable-units",
    "principle-subtract-before-you-add",
    "principle-test-behavior-not-implementation",
    "principle-type-system-discipline",
    "reframe",
    "sharpen",
    "tdd",
    "technical-writing",
    "unslop",
})


def zcode_projections(entries: Iterable[Entry]) -> tuple[Projection, ...]:
    gates = _reviewed_portable_gates()
    available = {_pstack(name) for name in ZCODE_PSTACK} | {_toolkit("cursor-team-kit", "pr-review-canvas")}
    return tuple(Projection(entry.id, _native_name(entry.id),
                            Gate.ADAPTER_REQUIRED
                            if gates[entry.id] == Gate.PACKAGED and entry.id not in available
                            else gates[entry.id]) for entry in entries)
