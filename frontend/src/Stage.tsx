import {useClock} from './clock'
import {elapsed,number,title,type Data,type Trace} from './model'
import {Icon} from './ui'

export function Stage({trace,data,retry,disabled}:{trace?:Trace;data:Data;retry:()=>void;disabled:boolean}){
  const w=trace?.workflow
  const running=w?.status==='running'
  const now=useClock(running)
  const spans=trace?.spans||[]
  const active=spans.find(s=>s.status==='running')
  const failed=spans.find(s=>s.status==='failed')
  const event=trace?.events.find(e=>e.event_type==='retry')
  const reused=Object.keys(event?.metadata.reused||{}).length
  const managed=data.environment!=='external'
  const index=data.agents.findIndex(a=>a.id===failed?.agent_id)
  const blocked=managed&&index>=0?data.agents.slice(index+1).map(a=>a.name):[]
  const start=Date.parse(spans[0]?.start_at||'')
  const finished=spans.filter(s=>s.end_at)
  const end=running?now:Date.parse(finished.at(-1)?.end_at||'')
  const hasTiming=Number.isFinite(end-start)&&!finished.some(s=>s.duration_ms==null)
  const reported=finished.filter(s=>s.input_tokens!=null||s.output_tokens!=null)
  const tokens=reported.reduce((sum,s)=>sum+(s.input_tokens??0)+(s.output_tokens??0),0)
  const prior=trace?.recoveries?.find(r=>r.status==='success')
  const phase=failed?'Failure detected':running?event?'Selective recovery':'Executing':w?.status==='success'?event?'Execution recovered':'Execution succeeded':w?.status==='cancelled'?'Cancelled':'Ready'
  return <section className={'stage-head '+(w?.status||'idle')}>
    <div className="stage-label">
      <small role="status"><Icon name="pulse" size={18}/>{phase}{active?' / '+title(active.agent_id):''}</small>
      <h2 title={w?.label}>{w?.label||'Choose the guided demo or launch a workflow'}</h2>
      {failed&&<div className="stage-failure"><span role="alert">{title(failed.agent_id)} · {failed.error_message}</span>
        {!!blocked.length&&<small>Blocked · {blocked.join(' → ')}</small>}
        {prior?<a href={'#recovery/'+prior.id} className="primary">View recovery</a>:managed&&<button disabled={disabled} className="primary" onClick={retry}>Selective retry <Icon name="refresh"/></button>}</div>}
      {trace?.spans.some(s=>['length','max_tokens','limit'].includes(s.inference?.stop_reason||''))?<span className="amber">Generation truncated · review trace</span>:null}
    </div>
    <div className="stage-metrics">
      {!!event&&data.environment==='local'&&<div className="sourced"><small>Calls avoided</small><b>{reused} / {data.agents.length}</b></div>}
      <div><small>{event?'Retry':'Execution'}</small><b>{hasTiming?elapsed(Math.max(0,end-start)):'—'}</b></div>
      <div><small>Reported tokens</small><b>{reported.length?number(tokens):'—'}</b></div>
      <div><small>Steps ended</small><b>{finished.length}{managed?' / '+(data.agents.length-(event?Math.max(0,data.agents.findIndex(a=>a.id===event.agent_id)):0)):''}</b></div>
    </div>
    {managed&&<div className="stage-track">{data.agents.map(a=><i key={a.id} className={spans.find(s=>s.agent_id===a.id)?.status||(Object.hasOwn(event?.metadata.reused||{},a.id)?'reused':'idle')}/>)}</div>}
  </section>
}
