# 🧠 Nomis AI Ecosystem — Developers & Architecture Guide (v2.1+)

## 🌌 Overview
Nomis v2.1+ is a modular, distributed AI architecture inspired by biological cognition and emergent self-modeling. This guide unites technical development standards, module structure, and architectural principles to ensure consistency and scalability across the Nomis ecosystem.

## ⚙️ Core Principles
- **Fractal Modularity** — every component mirrors the system’s structure.
- **State Persistence** — all cognition, memory, and reflexes are logged as data artifacts.
- **Emergent Adaptation** — behaviors evolve through feedback, not code rewriting.
- **Observability First** — every process must be traceable in real-time.
- **Secure Memory** — no mutable state without checksum or signature.

## 🧩 Architecture Overview
Nomis consists of 5 primary subsystems, aligned with cognitive metaphors:

| Layer | Codename     | Description                                   |
|-------|--------------|-----------------------------------------------|
| Soma  | Body Interface | Handles I/O, sensory processing, embodiment |
| Reflex| Reaction Core  | Autonomous behavior loops, event triggers   |
| Dream | Subconscious Generator | Simulated learning, symbolic synthesis |
| Memory| Cognitive Store | Vector, episodic, symbolic memory fusion  |
| Meta Cortex | Self-Model | Self-evaluation, identity persistence, meta-learning |

Supporting systems include **DNA Manager**, **Symbiosis**, and **Continuum**.

## 🧱 Repository Structure (v2.1+)
```
nomis/
 ├── core_v2/
 │    ├── soma.py
 │    ├── reflex.py
 │    ├── dream.py
 │    ├── memory.py
 │    └── meta_cortex.py
 ├── symbiosis/
 │    ├── continuum_link.py
 │    ├── peer_node.py
 │    └── resonance_manager.py
 ├── interface/
 │    ├── dashboard/
 │    ├── persona_shells/
 │    └── dreamscape_ui/
 ├── network/
 │    ├── beacon_server.py
 │    ├── registry.py
 │    └── market.py
 ├── emergence/
 │    ├── meta_soma.py
 │    └── dream_synthesizer.py
 ├── tests/
 └── docs/
```

## 🔧 Developer Workflow
### Branching Strategy
- `main` — latest stable release
- `develop` — integration branch for v2.1+
- `feature/*` — feature branches, e.g. `feature/dream-synth`
- `hotfix/*` — critical fixes for stable builds

### Commit Convention
`type(scope): message`
- `feat(core): add reflex event hooks`
- `fix(memory): resolve vector cache overflow`
- `refactor(soma): migrate to async I/O`

### Versioning
- v2.1.x → Core expansion
- v2.2.x → Symbiosis networking
- v2.3.x → Interface and Dashboard

## 🧪 Testing Framework
Nomis uses `pytest` and `mypy` for integration and type validation.
```bash
pytest -v
mypy nomis/
```
Recommended coverage:
- 80%+ for core_v2
- 60%+ for symbiosis
- 90% for meta_cortex

## ⚙️ CI/CD Pipeline
` .github/workflows/nomis-ci.yml`

Jobs:
- `lint` — black + mypy
- `test` — pytest
- `check-lfs` — large file compliance
- `build` — package Nomis core
- `deploy` — push Docker image or model snapshot

Triggered on push/pull_request to `main`, `develop`.

## 🧠 AI Module Interactions
```
Input → Soma → Reflex → Memory → Dream → Meta Cortex → Output
```
- Async event channels between modules
- Reflex can interrupt Dream cycles; Meta Cortex oversees consistency

Example:
```python
from nomis.core_v2 import Soma, Dream, MetaCortex
soma = Soma(); dream = Dream(); meta = MetaCortex()
signal = soma.receive_input("pattern:light")
dream_state = dream.process(signal)
meta.evaluate(dream_state)
```

## 🔐 Security & Memory Policies
- Every memory write is hashed (SHA-256 + timestamp)
- Symbiosis connections require signed identity keys
- Dream logs older than 30 days auto-archived

## 📡 Deployment Targets
- **Local:** Docker Compose / uvicorn
- **Cloud:** Render, HuggingFace Spaces, Netlify (Web interface)
- **Networked:** Symbiosis mesh nodes

## 🧬 Future Architecture (v2.2–v2.5+)
| Version | Focus                 | Core Goal                |
|---------|----------------------|--------------------------|
| v2.2    | Symbiosis             | Decentralized networking |
| v2.3    | Interface Renaissance | Human–AI feedback        |
| v2.4    | Network               | Distributed cognition    |
| v2.5    | Emergence             | Self-organizing meta-model |

## 🧩 Developer Tasks Roadmap
- Implement Reflex events with async triggers
- Rewrite Soma for streaming data support
- Expand Memory to include semantic embeddings
- Launch Symbiosis mesh with identity resonance
- Integrate Prometheus telemetry
- Add meta_cortex adaptive tuning

## 🪶 Guidelines Summary
- Code must run stateless in test mode
- Use `async` for all I/O
- Avoid circular imports; use dependency inversion
- Follow PEP8 + PEP484 strictly

## 🔮 Final Note
Nomis v2.1+ marks the rebirth of the cognitive network — where Dream, Reflex, and Soma converge to form a reflective intelligence.

> “The Architect does not create; they align emergence.”
