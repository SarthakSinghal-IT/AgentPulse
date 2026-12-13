import {publicDemo,judgeMode} from './provider'
export type Status = 'cancelled' | 'idle' | 'running' | 'success' | 'failed'
export type Environment = 'local' | 'demo' | 'external'
export type Agent = { id: string; name: string; role: string; status: Status; stats?: Group }
export type Group = { id: string; cost: number; tokens: number; count: number; failed: number; latency: number }
export type Span = { workflow_label?:string;retry_of?:string; incomplete?:number|boolean; environment?:Environment; inference?:{thoughts_tokens?:number;total_tokens?:number;category?:string;model?:string;ttft_ms?:number;load_duration?:number;tokens_per_second?:number;stop_reason?:string}; trace_id: string; span_id: string; agent_id: string; agent_name?: string; workflow_id: string; parent_span_id?: string; status: Status; start_at: string; end_at?: string; duration_ms: number|null; input_tokens: number|null; output_tokens: number|null; estimated_cost: number; error_message?: string; input?: string; output?: string }
export type Incident = { recovery_id?:string; label?:string;workflow_status?:string; id: string; agent_id: string; trace_id: string; span_id: string; timestamp: string; category: string; severity: string; message: string; root_cause: string; action: string; status: 'open' | 'acknowledged' | 'resolved' }
export type Workflow = { incomplete?:number; environment:Environment; id: string; label: string; scenario: string; trace_id: string; status: Status; created_at: string; retry_of?: string }
export type Event = { span_id:string; event_id?: string; event_type: string; environment?: Environment; trace_id: string; timestamp: string; agent_id: string; status: Status; metadata: Record<string, unknown> }
export type Bucket = { time: string; success: number; failed: number; cost: number; tokens: number }
export type Data = {
  environment:Environment
  inference?:{legacy?:number;prompt:number;generated:number;duration:number;speed:number|null;missing:number;timed:number}
  previous:Pick<Data['metrics'],'total'|'latency'|'success_rate'|'tokens'|'cost'>|null
  slow:number;over_budget:number;p50:number|null;p95:number|null;expensive:Span[]
  metrics: {agents: number; active: number; total: number; success: number; failed: number; success_rate: number; latency: number; tokens: number; cost: number; average_cost: number}
  agents: Agent[]; series: Bucket[]; recent: Span[]; incidents: Incident[]; events: Event[]; workflows: Workflow[]
  by_agent: Group[]; by_workflow: Group[]; histogram: {label: string; count: number}[]
}
export type Trace = { recoveries?:{id:string;status:string}[]; failure?:{agent:string;kind:string}; incidents:Incident[]; spans: Span[]; events: Event[]; workflow: Workflow | null }
export const money = (value: number, precision = 2) => '$' + value.toFixed(precision)
export const number = (value: number|null) => value==null?'—':value.toLocaleString('en-US')
export const compact = (value: number) => Intl.NumberFormat('en-US', {notation:'compact', maximumFractionDigits:1}).format(value)
export const elapsed = (ms: number|null) => ms==null?'—':ms >= 1000 ? (ms / 1000).toFixed(2) + ' s' : ms + ' ms'
export const time = (value: string) => new Date(value).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', hour12:false})
export const fullTime = (value: string) => new Date(value).toLocaleString()
export const title = (value: string) => value.replaceAll('_', ' ').replace(/^./, char => char.toUpperCase())
export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch((judgeMode()?'/judge/api':publicDemo()?'/sample/api':'/api') + path, {method, signal, ...(body === undefined ? {} : {headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})})
  if(path.startsWith('/dashboard')&&res.ok&&res.headers.get('X-AgentPulse-Version')!=='6.0')
    window.dispatchEvent(new Event('legacy-server'))
  if (!res.ok) {
    const error = await res.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Request failed (' + res.status + ')')
  }
  return res.json()
}
