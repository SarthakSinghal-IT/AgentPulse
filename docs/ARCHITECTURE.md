# AgentPulse V6 architecture

```mermaid
flowchart TD
  UI[React and TypeScript console] -->|REST| API[Single FastAPI process]
  API --> Runner[Sequential local runner]
  Runner <-->|Loopback chat stream| Model[One Ollama model]
  Runner --> Filter[Answer parser and completion checks]
  Filter -->|Validated step| Store[Event writer]
  Filter -->|Transient preview| Stream[WebSocket fan-out]
  API --> Demo[Simulation engine]
  Demo --> Store
  SDK[External SDK] --> API
  API -->|External events| Store
  Store -->|Atomic projection| DB[(SQLite WAL)]
  Store -->|After commit| Stream
  Stream --> UI
  DB -->|Successful outputs| Runner
  DB --> Reads[Trace, analytics and recovery queries]
  Reads --> API
```

**Orchestration** decides what runs next. Orchestrator interprets the task, Research uses supplied evidence, Planning creates steps, Coding proposes an implementation, Verification reviews it and Reporting consolidates the result. Each receives the task and bounded previous outputs. The runner controls order. The model has no tools or shell access.

**Observability** records what actually ran. IDs, parent links and timestamps connect events, spans and incidents. The backend commits a finish and the next start or terminal event together, then publishes updates. Previews are ephemeral. The UI reconciles from SQLite on reconnect. A bounded socket queue can drop notifications. Replay reads persisted events.

**Selective recovery** changes what runs after a failure. The runner stops the sequential path, creates an incident and records a new attempt on retry. The local_runs table holds the task, model tag, request key and references to reused source traces. The source output must still be successful and usable. Repeated retries preserve earlier references. The additive fault_plans table stores a controlled fault per original trace. The retry has no inherited fault. A single-process busy guard rejects simultaneous local generation and diagnostic inference.

Recovery Intelligence joins workflow and span records, follows retry_of to the root, and keeps benchmark rows separate from chain totals. It never infers cloud costs or counterfactual speedups. Simulated retries show simulated timing only. External telemetry supplies no managed retry lineage.

The application assumes linear dependencies, a trusted local operator and a single server worker. The model can still be wrong, even with valid structured output. Review generated results before use.

## V6 evidence flow

SQLite execution rows determine per-agent outcomes. The local run stores the original source trace for each reused role. The recovery query projects these into a six-role map, follows parents to the original failure and excludes incomplete dependencies from comparisons. Resolved incidents link to the latest successful descendant, including nested retries. These are read-side changes with no migration.

The recovery API and Copilot share this projection. Copilot keeps its deterministic answer for recovery questions in assisted mode. Ollama can select evidence and cannot author new statistics. A client talking to an older API checks the returned fields, reads trace spans when necessary and requests a server restart. Replay uses timestamp positions and an event index for tied timestamps.
