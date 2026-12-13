# AgentPulse V6 design system

The workspace follows a recovery investigation from a health signal to a trace to the exact outputs that can be reused. The public [TrackMCP](https://trackmcp.com/) experience informed the grouped navigation, actionable evidence and developer onboarding. AgentPulse uses its own pulse mark, inline SVG icons, six-role canvas and interactive recovery illustration.

## Foundations

The authoritative tokens are in `frontend/src/style.css`. Use semantic tokens throughout, including SVG strokes and fills. The default is light. The theme button stores the choice in `ap-theme` on this origin.

| Token | Light | Dark |
| --- | --- | --- |
| Canvas | #FAFAFA | #111214 |
| Surface | #FFFFFF | #191A1E |
| Ink | #111111 | #F5F5F6 |
| Muted | #71717A | #A3A3AE |
| Border | #E4E4E7 | #313239 |
| Brand | #635BFF | #938CFF |
| Link | #4B42DC | #B6AFFF |

Success, failure, warning and reused marks use #16A34A, #DC2626, #D97706 and #0891B2. Use the theme-specific green, red, amber and cyan text tokens on surfaces. Pair color with a state label. Reserve the strongest action for launching or resuming work.

Prefer installed Geist or Inter, then system fonts. No remote font requests are needed. Use a 14px base, tabular figures for comparisons and monospace for identifiers, code and raw outputs. Group related data with thin dividers. Keep summaries compact and move long payloads into inspectors. The narrow layout uses drawer navigation, stacked detail panes and a two-column graph.

## Workspace conventions

- **Understand** covers Overview, Agents and Analytics. Start with exceptions, throughput and reliability in the selected environment.
- **Execute** covers Workflows and Agent Network. The canvas follows active runs. Showcase defaults to the latest attempt and allows explicit history selection. Key each run, canvas, comparison and history independently.
- **Investigate** covers Traces, Incidents and Execution Replay. Preserve individual incident records inside groups. Separate recorded errors from inferred causes. Scrubbing reconstructs the state at the playhead.
- **Recover** compares the restart path with the actual retry. Cyan links lead to source traces. A reference path describes required steps. Only a matching, prior complete run supplies measured baseline values. Keep execution outcome, output completeness and benchmark eligibility separate.
- **Assist** uses workflow context and references. **Configure** holds Settings and Integrations.

Use Tab and Shift+Tab to move through controls. Enter or Space activates buttons. Command/Ctrl+K opens search. Preserve visible focus, reduced-motion rules and non-drag alternatives to canvas navigation. Animation conveys active work. A terminal workflow must stop packets and recovery indicators. The landing illustration is explicitly an example and never contributes to telemetry.

## V6 presentation and investigation

Showcase scopes its dark palette to the presentation shell. It leaves the workspace preference unchanged. The stage track follows recorded spans and reuse references. Cyan indicates a persisted source, green a successful execution, red a failure and hatching a blocked downstream dependency. The right pane follows the active agent until a node is selected. Choose Follow execution to resume automatic selection.

The landing demonstration illustrates all three paths using the same six roles. Only the workspace displays recorded metrics. The Overview chart divides the selected window into twelve equal intervals. The small trend lines require at least three nonzero buckets. Use arrow keys on the chart for interval values. A dash denotes unavailable measurements. Unknown marks missing evidence and zero denotes a measured or derived count of none.
