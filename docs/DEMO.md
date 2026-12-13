# Presenting AgentPulse V6

## Before the doors open

1. Verify `ollama list` and run `.venv/bin/python -m scripts.verify_local` with AgentPulse idle. Note the real durations. Start the app and choose Local AI.
2. Run this exact task once with **No failure** to create a comparable full trace.

   > Design a release checklist for a two-person startup. Include three acceptance criteria.

3. Rehearse **Showcase → Guided demo · fail Coding → Selective retry**. Verify the original and recovery trace links. Keep a completed recovery open in a second tab, labelled as recorded evidence. Check projector scaling and turn off OS notifications.
4. Time the live workflow on the actual laptop. If it runs long, use the recorded tab and say so. If Ollama is offline, explicitly choose Simulation and describe it as a scripted demonstration.

## 90-second pitch

**0–15 seconds · Show the network**

“Imagine six AI agents preparing a software release. Three have finished, then Coding fails. Do we pay for all that work again? AgentPulse lets us see what happened and decide exactly where execution should resume.”

**15–35 seconds · Launch the guided run**

“These six roles share one Qwen model on this laptop. The orchestrator interprets the task, Research examines the supplied context and Planning creates a checklist. The next agent receives their stored answers. Every node links to inputs, outputs and measured timing.”

**35–55 seconds · Point to the fault**

“I deliberately configured Coding to fail after generation. The label makes that explicit. Verification and Reporting are blocked because they depend on the result. The earlier answers are still available in SQLite.”

**55–75 seconds · Selective retry**

“Watch the blue nodes. We reused three upstream outputs. Coding runs again, then Verification and Reporting can finish. The original failure remains visible, and this new trace shows exactly which calls we made.”

**75–90 seconds · Show evidence**

“Here is the report. Here are the measured attempts, token counts and waiting time. We can export all three for review. Our goal is simple. When an AI workflow breaks, preserve the work you can trust and show the evidence behind its recovery.”

## Three-minute demonstration

| Time | Show | Explain |
|---|---|---|
| 0:00–0:20 | Local AI, model tag, prior full run | Introduce the release task and the problem of starting over after a late failure. |
| 0:20–0:40 | New workflow, fault target and fault type | Show available controls. Close the dialog. Open Showcase and start the guided Coding failure. |
| 0:40–1:05 | Live topology and inspector | Follow the real handoff. Expand input and output. Counts arrive when the model finishes a call. |
| 1:05–1:25 | Failure alert and Diagnose | Identify the injected incident and two blocked dependents. Explain why calling Verification would be premature. |
| 1:25–1:50 | Selective retry | Show three reused nodes and their source links. Discuss the difference between reused work and generated output. |
| 1:50–2:15 | Timeline and final Markdown | Read one concrete acceptance criterion. Inspect a model timing and export the report. |
| 2:15–2:40 | Exit Showcase, open Recovery | Compare the original failure and retry with a recorded six-call baseline. Point out operator wait time. If the baseline is absent, explain the matching rule. |
| 2:40–3:00 | Original trace and Replay | Show the JSON export and original incident. Close with one limit: the runner currently supports sequential dependencies on a single machine. |

Follow observed events. Avoid announcing a specific performance gain or promising the model will finish on a fixed schedule.
