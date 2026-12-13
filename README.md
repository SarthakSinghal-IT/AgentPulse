# AgentPulse V6 · Hackathon Edition

**When AI agents fail, don’t start over.**

AgentPulse is a local observability and recovery console for six sequential AI agents. When one step fails, the operator can inspect its inputs, keep the completed work and retry only the remaining path. Built for The Future Fair, OpenAI Student Collective × VIT Vellore.

[Design system](docs/DESIGN.md) · [Architecture](docs/ARCHITECTURE.md) · [90-second pitch and three-minute demo](docs/DEMO.md) · [Judge Q&A](docs/JUDGES.md)

## Hosted demo on Render Free

Use the repository root and select **cloud-deploy** when connecting this branch in Render. Use [render.yaml](render.yaml) as a Blueprint, or create a single Python web service on **Free** with automatic deploys off. Keep the default onrender.com hostname. No additional services or persistent disks are needed.

**Build**

```sh
python -m pip install -r backend/requirements.txt && npm --prefix frontend ci --include=dev && npm --prefix frontend run build
```

**Start**

```sh
sh scripts/render-start.sh
```

| Render environment variable | Setting |
|---|---|
| AGENTPULSE_PROVIDER | gemini |
| GEMINI_MODEL | gemini-3.1-flash-lite |
| GEMINI_API_KEY | Secret from a [Google AI Studio](https://aistudio.google.com/apikey) project with billing disabled. Restrict it to the Gemini API. |
| AGENTPULSE_PASSWORD | Separate secret. Generate a unique random password of 32 printable ASCII characters. Minimum 16. |
| AGENTPULSE_TIMEOUT | 120 seconds per agent |
| AGENTPULSE_MAX_TOKENS | 1024 per agent |
| PYTHON_VERSION / NODE_VERSION | 3.14.2 / 24.22.0 |

Set secrets directly in Render. Keep them out of Git, build commands, URLs, browser configuration and VITE_ variables. Render supplies PORT and RENDER_EXTERNAL_HOSTNAME. The start script enables hosted mode and runs one Uvicorn worker on 0.0.0.0. FastAPI serves the built UI, API and WebSocket on the same origin. Keep one worker because workflow locks, subscriptions and socket credentials are process-local.

1. Set the health check to **/healthz**. This public liveness probe makes no inference requests. Startup checks credential configuration. Only an actual workflow confirms Google access and quota.
2. Open the HTTPS service URL. The landing page and interactive simulation are public. Visitors share a temporary sample database, separate from private runs. Only fixed demo labels are recorded. Opening /console requires sign-in. Sign in with HTTP Basic username **agentpulse** and the configured password. All operators share access to all traces and actions. External clients must also send Basic authentication over HTTPS, including for POST /api/telemetry. The local SDK example below assumes loopback.
3. Confirm the socket connects over WSS. The server checks the exact HTTPS origin and issues a secure, HTTP-only socket cookie after sign-in. Refresh after a restart if needed. Rotate the shared password and restart the service to revoke access.
4. Select **Cloud AI · Gemini**. Run a non-sensitive task with an injected Coding error. Check the incident, select retry, confirm three upstream outputs were reused and inspect the report and trace. Verify Simulation separately.

**Limits and privacy.** Google receives task context, upstream outputs and any evidence submitted for model-assisted Copilot. [Free-tier data may be used for product improvement](https://ai.google.dev/gemini-api/docs/pricing). A normal workflow makes six sequential requests. Injected failures occur after generation. Retries and assisted diagnosis consume additional quota. On 429, check [project limits](https://ai.google.dev/gemini-api/docs/rate-limits) and wait before manually retrying. There is no automatic provider switch. Usage comes from cumulative provider reports. Output counts include reported thinking tokens. Missing counts remain unavailable. Truncated results are withheld.

[Render Free](https://render.com/docs/free) can sleep after 15 minutes of inactivity and take time to wake. SQLite history, incidents and reusable outputs can disappear on sleep, restart or redeploy. Export evidence before leaving the session. Exports are for review and do not restore server state.

For local use, keep AGENTPULSE_PROVIDER unset or set it to ollama and follow the instructions below. Gemini defaults to .data/gemini.db and Ollama to .data/agentpulse.db. Leave AGENTPULSE_DB unset or assign distinct paths per provider. The existing /api/local routes and local environment identifier remain compatible. GET /api/runtime identifies the configured provider.

## Quick start

Use Python 3.11+, Node.js 20+, npm and a current Ollama installation. On macOS, open the Ollama app or start one loopback server with `OLLAMA_HOST=127.0.0.1:11434 ollama serve`. From the repository root:

```sh
ollama list
# Only if the model is missing
ollama pull qwen3:4b
sh scripts/start.sh
```

The script creates a virtual environment if needed, installs dependencies, builds the UI and serves it on [127.0.0.1:8000](http://127.0.0.1:8000/). The initial dependency installation and model download need internet access. No paid API key is required. For hot reload, leave FastAPI on port 8000 and run `npm --prefix frontend run dev`.

| Environment | What runs | What is measured |
|---|---|---|
| Local AI | Six role-specific Ollama calls sharing one configured local model | Recorded timing, reported token usage and linked retries |
| Simulation | Existing scripted success, failure and high-cost scenarios | Synthetic workloads and estimated costs, including seeded history |
| External telemetry | Applications instrumented with the [Python SDK](sdk/client.py) | Producer events, timings and estimates |

Select the environment in the header before entering Showcase. The Local AI path never switches to simulation on an error. Simulation works without a running Ollama service. Reset demo replaces only simulated history.

Open **Launch AgentPulse** to enter the [Overview](http://127.0.0.1:8000/#overview). **Explore the demo** opens Simulation in Showcase. Select the guided failure there to start a run. Use ⌘K or Ctrl+K for workspace search. Settings and the header both switch themes. The landing page is served by the same localhost app. Keep the backend private.

## Upgrade from V5

Stop the existing API process before starting V6. A running Python process can serve a freshly rebuilt interface while still executing the earlier API. Open Settings and check the runtime indicator. The API sends `X-AgentPulse-Version: 6.0`. Refresh the page after restarting. No database reset or new model download is required for an existing Qwen3:4b installation.

## Try selective recovery

1. Choose **Local AI → Agent Network → Showcase**. Check that the model is ready.
2. **Guided demo · fail Coding** starts a fixed task with an injected execution error after Coding generates. For custom tasks, choose **New workflow**, then select no failure or any of the six agents and a fault type. A controlled timeout marks a failed step after generation without waiting for a real deadline. Manual injection remains available during execution. Genuine inference errors take precedence.
3. Inspect the failure, click **Diagnose**, then **Selective retry**. The runner reads prior successful outputs from SQLite. It starts at the failed agent and records a linked trace. The fault plan is one-shot. A successful retry resolves incidents in that lineage.
4. In **Recovery Intelligence**, compare attempt durations, reported tokens and source trace links. A retry at Coding reuses three upstream calls. A retry at Verification reuses four. These are call counts. They do not establish money or time saved.
5. Download the final **Markdown** report from the selected successful run, **JSON** from the network or trace view and **CSV** from Recovery. Exports include identifiers and timestamps. Review files for sensitive content before sharing.

For a comparable full execution, first complete this exact task with no fault using the same local model, then use the guided button:

> Design a release checklist for a two-person startup. Include three acceptance criteria.

## Reading the console

- **Overview** shows environment-scoped spans, reliability, activity and prior-window changes. A span at 2 s or $0.12 triggers a review signal. Failure rate is flagged at 5% over at least ten ended, non-cancelled spans. Latency percentiles use nearest rank.
- **Network** animates active connections. Select a node or use the minimap, zoom and fit controls. Blue nodes identify reused output. Dashed red paths show blocked dependents. The timeline and inspector use recorded events and timestamps. A running timer uses the viewer clock. Packets indicate active work, not measured network traffic.
- **Traces and Replay** group workflow spans and reconstruct the recorded timeline. Expand a span for parent IDs, input, output, timing and errors. Replay does not run the model. Trace search covers up to 250 matches.
- **Analytics** separates local inference from estimated costs. Ollama's prompt and generation counts arrive at step completion. Missing counts remain unknown. Throughput divides generated tokens by generation seconds for spans reporting both. Load duration and first content latency overlap. External model API charges for Local AI are $0. Electricity and hardware costs are excluded.
- **Recovery Intelligence** reports successful retry executions divided by successful plus failed retry executions starting in range. Output completeness and benchmark eligibility are separate counts. A historically truncated success remains a successful execution with incomplete output. Active and cancelled retries are excluded. Original and failed duration refer to the same attempt on a first retry. Later retries retain each ancestor. Execution time sums the linked attempt durations. End-to-end time runs from the original start to the selected retry's end, including operator waits. Each retry row has its own cumulative totals. Do not sum overlapping chains. A comparison uses one prior complete six-step run with an identical local task and model tag, or a matching simulation label. Hardware, load and sampling can differ. No matching run means no benchmark.
- **Incidents** groups the latest 200 records by agent and category. Trace-specific history retains individual incidents. **AI Copilot** uses deterministic telemetry findings. Ask “What did selective recovery avoid?” in All Workflows to aggregate retry attempts in range. Select an original trace to see its linked retries. Optional local inference selects relevant findings from this set. A busy or unavailable model produces a labelled rules fallback.

## Configuration and output quality

Copy `.env.example` to `.env` if desired, then restart. Leave the existing .env intact when upgrading.

| Setting | Default | Purpose |
|---|---|---|
| AGENTPULSE_MODEL | qwen3:4b | Exact installed local model tag |
| AGENTPULSE_MAX_TOKENS | 512 | Generation limit per call, bounded to 32–2048 |
| AGENTPULSE_TIMEOUT | 120 | Request deadline in seconds |
| AGENTPULSE_DB | .data/agentpulse.db | SQLite file |
| AGENTPULSE_PORT | 8000 | Loopback port |

The client requests [Ollama non-thinking mode](https://docs.ollama.com/capabilities/thinking) and adds the [Qwen3 non-thinking instruction](https://huggingface.co/Qwen/Qwen3-4B). It requests a structured array of Markdown lines. Separate reasoning fields are ignored. Whole lines are decoded before preview and tagged reasoning is removed across chunks. Untagged internal narration cannot be recognized perfectly. A length stop, unclosed reasoning block or malformed answer fails the step. Never run or trust generated code without review.

The context window is 4,096 tokens. Handoffs include up to 850 characters per previous answer. Completed text is retained. Markdown rendering supports headings, lists, bold, inline code and fenced blocks. HTML remains inert. Some V3 attempts recorded success at the output limit. V6 retains those historical events, warns on inspection, excludes them from complete benchmarks and blocks reuse of truncated outputs. Start a fresh run if a historical dependency was incomplete.

## API and validation

See [OpenAPI](http://127.0.0.1:8000/docs). Scope read routes with `environment=demo`, `local` or `external`. The recovery endpoint defaults to local. Other read routes default to demo.

```sh
curl http://127.0.0.1:8000/api/local/health
curl -H 'Content-Type: application/json' http://127.0.0.1:8000/api/local/launch \
  -d '{"task":"Design a release checklist","failure":{"agent":"coding","kind":"execution"}}'
```

| Route | Function |
|---|---|
| POST /api/local/launch | Task, optional unique request_id and optional failure with agent and kind (timeout or execution) |
| POST /api/local/{trace_id}/inject or /cancel | Control the active attempt |
| POST /api/local/retry/{trace_id} | Resume a failed attempt |
| GET /api/recovery?environment=local&minutes=60 | Comparisons and rate. Optional trace_id selects a specific retry across time windows. |
| GET /api/traces/{trace_id}?environment=local | Events, spans, incident links, fault plan and inference metadata |
| GET /api/dashboard, /api/analytics, /api/workflows, /api/agents, /api/incidents, /api/traces | Read telemetry |
| POST /api/telemetry | Ingest external events. Duplicate event IDs are ignored. |
| POST /api/copilot | Question, environment, optional trace_id, minutes and use_model |
| WS /ws | Committed events and transient previews. Clients refetch on reconnect. |

```sh
.venv/bin/python -m pip install -r backend/requirements-test.txt
.venv/bin/python -m unittest discover -s tests -v
npm --prefix frontend run build
(cd frontend && node check.mjs)
.venv/bin/python -m tests.showcase
.venv/bin/python -m scripts.verify_local
```

The suite uses temporary SQLite storage, an in-process API and mocked Ollama responses. The final command is a separate real-model check. Run while idle with Ollama available. It prints timings and counts for a full workflow, targeted Coding failure and selective retry. It reads shell environment variables. For the SDK example run `python3 -m scripts.send_telemetry` and select External telemetry.

## Operational limits and troubleshooting

- Check `curl http://127.0.0.1:11434/api/tags` on the host for offline or missing-model errors. A sandbox may deny loopback even when Ollama is healthy.
- For slow first loads, warm the model or raise the deadline. For incomplete generation, shorten the task or raise the token limit. Restart after configuration changes. A 409 indicates a busy runner, incompatible request ID or ineligible retry.
- One process and one local inference workload at a time. Hard restarts mark interrupted steps failed with unknown duration. Graceful shutdown cancels local generation. Streaming previews are temporary.
- This is an unauthenticated local hackathon build. Keep both services on loopback. Do not forward ports. Prompts and outputs are stored in plaintext. Leave out credentials and back up SQLite before sharing or modifying the workspace. There is no tenant isolation, distributed scheduler or production reliability guarantee.

### Interpreting V6 telemetry

- The seven-day filter uses a rolling 10,080-minute window. All Workflows counts each retry ID once by retry creation time. An upstream call reused on two separate retries counts once per retry. Selecting a trace instead follows its lineage across time boundaries.
- A retry can finish successfully while its output is truncated. The untruncated count uses recorded completion and generation-limit evidence. Neither a successful exit nor a Verification agent response guarantees that the task requirements were met.
- A comparison requires a prior successful six-agent run with matching task and model or simulation label and usable duration. A comparison represents one observation. A reused step is a call avoided during that retry. Time and cost reductions cannot be inferred from the count.
- Trace bars use wall-clock timestamps. Span labels use the recorded execution duration, which excludes time outside the measured call. Combined execution sums the wall durations of linked attempts. Time between attempts includes operator and scheduling waits.
- In Showcase, review the dark stage, then open the trace or scroll to the comparison for supporting evidence. Replay follows stored event order, including events with identical timestamps.

### Browser regression page

After the production build, run `.venv/bin/python -m tests.browser` from the repository root. Open the printed temporary file URL in a separate browser profile with local file storage enabled. The tab title changes to PASS or names the failed check. This standalone page uses a temporary SQLite database, mocked inference and captured API responses. It checks seven-day recovery questions in both modes, older response shapes, zero counts, resolved incidents, span duration, environment changes, Showcase history, single topology, replay and themes. Downloads are intercepted in the standalone page. Delete the temporary HTML file after testing.

If you already have PyQt6 WebEngine in a separate Python installation, run these optional browser tests from the repository root. Replace `python3` with that interpreter. The runner accepts downloads into a temporary directory, parses all three files and checks the shared retry ID. Only open trusted test artifacts.

```sh
page=$(.venv/bin/python -m tests.browser)
python3 -m tests.qt_browser "$page" 1280 720
python3 -m tests.qt_browser "$page" 390 844
```

## Connect an external Python agent

Open **Integrations → External agents**, give the agent a name, then choose **Add agent**. Copy its one-time key into your agent's secret store as `AGENTPULSE_AGENT_KEY`. Set `AGENTPULSE_URL` to the AgentPulse origin, e.g. `https://agentpulse-v6.onrender.com` or `http://127.0.0.1:8000` for development. Download [agentpulse.py](sdk/agentpulse.py) next to your script. Python 3.10+ needs no extra packages.

Wrap an existing synchronous or coroutine function after defining it, before the first call.

```python
from agentpulse import monitor

run_agent = monitor(run_agent)
```

Call your function normally. Each call produces one external workflow with a single span. To include actual usage, use the following alternative with your provider's field names. Omit unavailable counts. For streaming, consume the stream inside the context.

```python
from agentpulse import track

with track() as usage:
    result = run_agent(task)
    usage["input_tokens"] = result.usage.input_tokens
    usage["output_tokens"] = result.usage.output_tokens
```

Open **External Telemetry → Traces** or click the agent's run count. The SDK reports elapsed time, status, optional counts and exception class. Arguments, results and exception messages stay in your app. Token totals sum only reported values. The SDK supplies no cost estimates. Delivery is best effort with a five-second request timeout. A dropped finish event or process crash can leave a run open. Run and retry the agent in its original system. Existing Codex or other desktop chats are not imported automatically.

The authenticated dashboard registers and lists agents at `/api/external/agents`. Only the key digest persists. The key grants write access to `POST /api/external/runs` for that agent alone. Send a Bearer header, a fresh UUID as `run_id` and status `running`, then the same ID with `success` or `failed` and measured `duration_ms`. Duplicate delivery is ignored. Use **Revoke** to disable future reports without deleting history. Register again for a new key. Free Render storage resets can invalidate keys. Keep the dashboard password separate from all agent credentials.
