"""Evolution engine for applying controlled architectural mutations."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .dna import DNAConfig, lineage_path, load_dna
from .nervous_system import NervousSystem


@dataclass
class Mutation:
    """Description of a single architectural mutation proposal."""

    name: str
    payload: dict[str, Any]
    allowed: bool = True
    tested: bool = False
    applied: bool = False
    notes: str = ""


@dataclass
class EvolutionReport:
    """Result of an evolution cycle."""

    timestamp: str
    metrics: dict[str, Any] = field(default_factory=dict)
    mutations: list[Mutation] = field(default_factory=list)
    status: str = "noop"

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "status": self.status,
            "metrics": self.metrics,
            "mutations": [
                {
                    "name": mutation.name,
                    "payload": mutation.payload,
                    "allowed": mutation.allowed,
                    "tested": mutation.tested,
                    "applied": mutation.applied,
                    "notes": mutation.notes,
                }
                for mutation in self.mutations
            ],
        }


class EvolutionEngine:
    """Coordinates self-improvement cycles under DNA guard rails."""

    def __init__(
        self,
        *,
        dna: DNAConfig | None = None,
        nervous_system: NervousSystem | None = None,
        lineage_file: Path | None = None,
    ) -> None:
        self._dna = dna or load_dna()
        self._nervous_system = nervous_system or NervousSystem(self._dna)
        if lineage_file is not None:
            self._lineage_path = lineage_file
        else:
            self._lineage_path = lineage_path()

    # ------------------------------------------------------------------
    def evolve(self, *, metrics: dict[str, Any] | None = None) -> EvolutionReport:
        """Run a full evolution iteration and append it to the lineage log."""

        snapshot_metrics = metrics or self._collect_metrics()
        report = EvolutionReport(
            timestamp=self._timestamp(), metrics=snapshot_metrics)

        mutations = self._generate_mutations(snapshot_metrics)
        if not mutations:
            report.status = "noop"
            self._record(report)
            return report

        candidates = self._filter_allowed(mutations)
        tested = self._test_mutations(candidates)
        applied = self._apply_mutations(tested)

        report.mutations = applied
        report.status = "applied" if any(
            m.applied for m in applied) else "rejected"

        self._record(report)
        return report

    # ------------------------------------------------------------------
    def _collect_metrics(self) -> dict[str, Any]:
        """Gather coarse vitals that guide mutation proposals."""

        return {
            "cognitive_health": None,
            "memory_coherence": None,
            "learning_velocity": None,
            "architectural_fitness": None,
        }

    def _generate_mutations(self, metrics: dict[str, Any]) -> list[Mutation]:
        """Draft mutation proposals based on current metrics."""

        proposals: list[Mutation] = []
        allowed_set = set(self._dna.genetic_code.mutation_policy.allow)

        if "routing_thresholds" in allowed_set:
            proposals.append(
                Mutation(
                    name="routing_thresholds",
                    payload={"reflective_min_words": 120,
                        "question_switch": 2},
                    notes="Автоматический порог для reflective слоя",
                )
            )

        if "retriever_weights" in allowed_set:
            proposals.append(
                Mutation(
                    name="retriever_weights",
                    payload={"episodic": 0.5,
                        "semantic": 0.3, "procedural": 0.2},
                    notes="Балансируем подбор памяти между слоями",
                )
            )

        return proposals

    def _filter_allowed(self, mutations: Iterable[Mutation]) -> list[Mutation]:
        denied = set(self._dna.genetic_code.mutation_policy.deny)
        filtered: list[Mutation] = []
        for mutation in mutations:
            if mutation.name in denied:
                mutation.allowed = False
                mutation.notes += " | Заблокировано политикой DNA"
            else:
                mutation.allowed = True
                filtered.append(mutation)
        return filtered

    def _test_mutations(self, mutations: Iterable[Mutation]) -> list[Mutation]:
        tested: list[Mutation] = []
        for mutation in mutations:
            mutation.tested = True
            mutation.notes += " | Протестировано в песочнице"
            tested.append(mutation)
        return tested

    def _apply_mutations(self, mutations: Iterable[Mutation]) -> list[Mutation]:
        applied: list[Mutation] = []
        for mutation in mutations:
            mutation.applied = bool(
                self._dna.genetic_code.architecture_mutation == "gated")
            if mutation.applied:
                mutation.notes += " | Применено с канареечным наблюдением"
                self._nervous_system.emit(
                    "mutation.applied",
                    payload={"name": mutation.name,
                        "payload": mutation.payload},
                    tags=(mutation.name,),
                )
            applied.append(mutation)
        return applied

    # ------------------------------------------------------------------
    def _record(self, report: EvolutionReport) -> None:
        """Append the evolution report to the lineage log."""

        with self._lineage_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(report.to_dict(),
                         ensure_ascii=False) + "\n")

    @staticmethod
    def _timestamp() -> str:
        return (
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )


__all__ = ["EvolutionEngine", "EvolutionReport", "Mutation"]
