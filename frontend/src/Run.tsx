import {useState} from 'react'
import {useClock} from './clock'
import {timing} from './evidence'
import {elapsed,money,number,type Trace,type Data} from './model'
import {Badge} from './ui'

export function Run({trace,data,demo,retry,disabled}:{trace:Trace;data:Data;demo:boolean;retry:()=>void;disabled:boolean}){
  const [inspect,set]=useState(false)
  const {workflow:w,spans,events}=trace
  const now=useClock(w?.status==='running')
  if(!w)return null
  const local=w.environment==='local'
  const incomplete=spans.some(s=>['length','max_tokens','limit'].includes(s.inference?.stop_reason||''))
  const current=spans.find(s=>s.status==='running')
  const completed=spans.filter(s=>s.end_at)
  const tokens=completed.reduce((n,s)=>n+(s.input_tokens||0)+(s.output_tokens||0),0)
  const hasTokens=completed.some(s=>s.input_tokens!=null||s.output_tokens!=null)
  const recovery=events.find(e=>e.event_type==='retry')
  const first=local&&typeof recovery?.metadata.avoided==='number'
    ?recovery.metadata.avoided:Math.max(0,data.agents.findIndex(a=>a.id===recovery?.agent_id))
  const total=data.agents.length-first
  const failed=spans.find(s=>s.status==='failed')
  const incident=(trace.incidents||data.incidents).find(i=>i.span_id===failed?.span_id&&i.category!=='budget')
  const start=Date.parse(spans[0]?.start_at||w.created_at)
  const duration=Math.max(0,...spans.map(s=>(s.end_at?Date.parse(s.end_at):Date.parse(s.start_at)+timing(s,now))-start))
  return <section className="panel detail-body run-summary">
    <div className="readout"><strong title={w.label}>{w.label}</strong>{current&&<b className="violet">{current.agent_id}</b>}<Badge status={incomplete&&w.status==='success'?'Incomplete':w.status}/>
    {trace.failure&&<span className="amber">Planned fault · {trace.failure.agent} / {trace.failure.kind}</span>}
    {recovery&&<b className="retry-label">{w.status==='success'?incomplete?'Incomplete':'Recovered':w.status==='failed'?'Retry failed':w.status==='cancelled'?'Retry cancelled':'Recovering'}{local&&' · '+first+' upstream calls avoided'}</b>}
    <span>{completed.length}{demo?'/'+total:''} ended</span>
    {demo&&<progress value={completed.length} max={total}/>}
    <span>{spans.some(s=>s.end_at&&s.duration_ms==null)?'—':elapsed(duration)}</span><span>{hasTokens?number(tokens):'—'} {local?'reported ':''}tokens</span>
    {!local&&<span>{money(completed.reduce((n,s)=>n+s.estimated_cost,0),5)} est.</span>}</div>
    {failed&&<div className="readout failure-alert"><strong role="alert" className="red">{failed.agent_id} · {failed.error_message}</strong>
      <button className="control" onClick={()=>set(!inspect)}>Diagnose</button>
      {trace.recoveries?.some(r=>r.status==='success')?<a className="primary" href={'#recovery/'+w.id}>View recovery</a>:demo&&<button className="primary" disabled={disabled} onClick={retry}>{local?'Selective retry':'Retry'}</button>}</div>}
    {local&&incomplete&&spans.some(s=>s.status==='success'&&['length','max_tokens','limit'].includes(s.inference?.stop_reason||''))&&<p role="alert" className="amber">Historical run reached its token limit. Launch a fresh workflow for a complete report.</p>}
    {inspect&&failed&&<p>Recorded span {failed.span_id} · {elapsed(failed.duration_ms)} · {incident?('Likely cause — '+incident.root_cause+' '+incident.action):'Inspect the failed span and its inputs.'}</p>}
  </section>
}
