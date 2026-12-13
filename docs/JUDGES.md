# Judge Q&A

**What is the product in one sentence?**

AgentPulse shows how a multi-agent workflow executed and lets the operator resume a failed step with previously recorded inputs.

**How do orchestration, observability and recovery differ?**

Orchestration chooses the next action. Observability records its evidence. Recovery uses that evidence to decide which work needs another attempt. Open the Coding node, its linked span and the retry to demonstrate all three.

**Are these six independent models?**

Six specialized roles use one configured Ollama model sequentially. Each role has its own instructions, span, input and output. This keeps local memory requirements manageable. The roles can share model biases.

**Is the failure real?**

The guided failure is deliberate and labelled. Local inference actually runs before a controlled error is raised. A controlled timeout does not wait out a deadline. Natural timeouts, connection errors, malformed responses and length limits have distinct incident categories. Simulation uses scripted execution.

**What proves the retry skipped calls?**

Compare the retry's committed spans with its reused source references. At Coding there are three earlier roles. The retry reads their persisted outputs, begins at Coding and creates new spans only for the remaining path. Follow a source link back to the original execution.

**What do you know about savings?**

We know which calls were avoided and how many tokens Ollama reported for each attempt. A comparable prior full execution provides a single observation. Output length, model loading and hardware conditions can differ. End-to-end elapsed time includes operator waits. We make no billing or general speedup claim.

**What if an upstream answer is wrong?**

Successful execution does not prove correctness. Review the upstream outputs. Start a new run if assumptions changed. V6 refuses to reuse recognized truncated answers. It cannot guarantee semantic correctness.

**Why can the historical benchmark be missing?**

Recovery compares a recorded prior six-step success with matching task and model or matching simulation label. A V3 attempt ending at the output limit does not qualify. Run the same task without a fault to establish a new baseline.

**Could a generated response run a command or instruct Copilot?**

Generated code is displayed as text. The renderer does not execute HTML. Diagnostic inference selects among findings computed by the application. No model has shell tools. Prompt injection and incorrect answers still require review.

**What happens after a crash?**

Committed spans survive. On restart the backend marks interrupted local work failed and leaves unknown duration unset. A new attempt can resume at that step. Partial previews are transient.

**Can another framework connect?**

Yes, through HTTP telemetry ingestion or the Python SDK. External telemetry is monitored separately. Selective execution requires a runner that owns its inputs and retry semantics.

**What would a production deployment need?**

Authentication, scoped access to sensitive traces, retention controls, a durable queue, distributed locking, idempotent side effects, dependency invalidation and load testing. The current local demonstration has one worker and a fixed sequential graph.
