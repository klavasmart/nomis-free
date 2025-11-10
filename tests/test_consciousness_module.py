import json

from core.consciousness import ConsciousnessModule
from core.dna import load_dna
from core.evolution import EvolutionEngine
from core.nervous_system import NervousSystem


def test_consciousness_module_process_emits_event() -> None:
    dna = load_dna(force_reload=True)
    nervous_system = NervousSystem(dna)
    captured = []

    def handler(event):
        captured.append(event)

    nervous_system.register("reflection.completed", handler)

    module = ConsciousnessModule(
        dna=dna,
        memory_provider=lambda: [
            {
                "source": "focus",
                "summary": "держим курс",
                "intent": "working-context",
                "decision": "следующий шаг",
            }
        ],
        system_prompt_builder=lambda: "System persona",
        response_generator=lambda system_prompt,
        user_prompt,
        snippets: f"{user_prompt} :: {len(list(snippets))}",
        nervous_system=nervous_system,
    )

    result = module.process("Привет, Nomis")

    assert result.route["layer"] in {"base", "reflective"}
    assert "Привет" in result.response
    assert captured, "reflection event must be emitted"
    assert result.reflection["layer"] == result.route["layer"]


def test_evolution_engine_records_lineage(tmp_path) -> None:
    dna = load_dna(force_reload=True)
    lineage_file = tmp_path / "lineage.jsonl"
    engine = EvolutionEngine(
        dna=dna,
        nervous_system=NervousSystem(dna),
        lineage_file=lineage_file,
    )

    report = engine.evolve(metrics={"cognitive_health": 0.9})

    assert lineage_file.exists()
    lines = lineage_file.read_text(encoding="utf-8").strip().splitlines()
    assert lines, "lineage file should receive at least one entry"
    last_entry = json.loads(lines[-1])
    assert last_entry["status"] in {"noop", "applied", "rejected"}
    assert report.mutations == [] or any(
        m.applied or m.tested for m in report.mutations)
