import {TraceExport} from './Reports'
import {Inference} from './Local'
import {groups,ancestors,timing} from './evidence'
import {useClock} from './clock'
import { useEffect, useState } from 'react'
import { api, elapsed, fullTime, money, number, title, type Environment, type Span, type Trace } from './model'
import { Copy,Badge, Empty, Icon, Panel } from './ui'
import { ExecutionTable } from './Overview'

export function useTrace(id:string,env:Environment,revision:number) {
  const [state,setState]=useState<{env?:string;id:string;data?:Trace;error?:string}>({id:''})
  useEffect(()=>{
    if(!id) return
    const ctrl=new AbortController()
    api<Trace>('/traces/'+encodeURIComponent(id)+'?environment='+env,'GET',undefined,ctrl.signal)
      .then(data=>!ctrl.signal.aborted&&setState({env,id,data}),e=>{if(!ctrl.signal.aborted)setState({env,id,error:e.message})})
    return ()=>ctrl.abort()
  },[id,env,revision])
  return state.id===id&&state.env===env?state:{id}
}
function pretty(value:unknown){
  if(value==null||value==='')return '—'
  if(typeof value==='string'){
    try{return JSON.stringify(JSON.parse(value),null,2)}catch{return value}
  }
  return JSON.stringify(value,null,2)
}
function Payload({span}:{span:Span}){
  const sections={Input:span.input,Output:span.output,Metadata:span.inference||{start:span.start_at,end:span.end_at,duration_ms:span.duration_ms},Errors:span.error_message||'No error recorded.'}
  const [tab,select]=useState<keyof typeof sections>(span.error_message?'Errors':'Output')
  return <><div className="payload-tabs">{(Object.keys(sections) as (keyof typeof sections)[]).map(k=><button key={k} aria-pressed={tab===k} onClick={()=>select(k)}>{k}</button>)}</div>
    <pre className="payload">{pretty(sections[tab])}</pre></>
}
function Summary({rows}:{rows:Span[]}){
  const first=rows[0]
  const start=Math.min(...rows.map(r=>Date.parse(r.start_at)))
  const end=Math.max(...rows.map(r=>Date.parse(r.end_at||'')))
  const tokens=rows.some(r=>r.input_tokens==null||r.output_tokens==null)?null:rows.reduce((n,r)=>n+r.input_tokens!+r.output_tokens!,0)
  return <div className="trace-name">
    <strong><a href={'#traces/'+encodeURIComponent(first.trace_id)}>{first.workflow_label||first.workflow_id}</a></strong>
    <small className="mono">{first.trace_id}{first.retry_of?' ↳ retry of '+first.retry_of:''}</small>
    <small>{fullTime(new Date(start).toISOString())} · {new Set(rows.map(r=>r.agent_id)).size} agents · {Number.isFinite(end)?elapsed(end-start):'—'} wall · {number(tokens)} tok</small>
  </div>
}
export function Traces({id,env,revision,open,replay,retry,ask}:{id:string;env:Environment;revision:number;open:(id:string)=>void;replay:()=>void;retry:()=>void;ask:()=>void}) {
  const [q,setQ]=useState(()=>id==='search'?decodeURIComponent(location.hash.split('/')[2]||''):'')
  if(id==='search')id=''
  const [status,setStatus]=useState('all')
  const [sort,setSort]=useState('latest')
  const [results,setResults]=useState<{rows:Span[];error?:string}|null>(null)
  const detail=useTrace(id,env,revision)
  useEffect(()=>{
    const ctrl=new AbortController()
    const params=new URLSearchParams({environment:env,q,status,sort})
    api<Span[]>('/traces?'+params,'GET',undefined,ctrl.signal).then(rows=>setResults({rows}),e=>{if(!ctrl.signal.aborted)setResults({rows:[],error:e.message})})
    return ()=>ctrl.abort()
  },[q,status,sort,env,revision])
  const spans=detail.data?.spans||[]
  const reused=(detail.data?.events.find(e=>e.event_type==='retry')?.metadata.reused||{}) as Record<string,string>
  const now=useClock(spans.some(s=>s.status==='running'))
  const [selected,select]=useState('')
  const [fold,setFold]=useState<string[]>([])
  useEffect(()=>setFold([]),[id])
  const lookup=new Map(spans.map(s=>[s.span_id,s]))
  const parents=new Set(spans.map(s=>s.parent_span_id))
  const start=Math.min(...spans.map(s=>Date.parse(s.start_at)))
  const duration=(s:Span)=>s.end_at&&s.duration_ms==null?0:timing(s,now)
  const end=Math.max(start,...spans.map(s=>s.end_at?Date.parse(s.end_at):Date.parse(s.start_at)+duration(s)))
  const inspect=spans.find(s=>s.span_id===selected)||spans.find(s=>s.status==='failed')||spans[0]
  return <div className={'trace-layout '+(id?'inspecting':'')}>
    {id&&<Panel className="trace-detail"  title={detail.data?.workflow?.label||'Trace details'} sub={id} action={<div className="actions">{detail.data&&<TraceExport trace={detail.data}/>}<button className="control" onClick={ask}><Icon name="copilot" size={15}/> Diagnose</button>{detail.data?.workflow?.status==='failed'&&!detail.data.recoveries?.some(r=>r.status==='success')&&env!=='external'&&<button className="control" onClick={retry}><Icon name="refresh" size={15}/> Retry execution</button>}<button className="control" onClick={replay}><Icon name="replay" size={15}/> Replay</button></div>}>
      {detail.error?<Empty>{detail.error}</Empty>:!detail.data?<Empty>Loading trace…</Empty>:!spans.length?<Empty>No spans recorded yet.</Empty>:<div className="waterfall">
        {spans.some(s=>['length','max_tokens','limit'].includes(s.inference?.stop_reason||''))&&<p className="amber">Incomplete generation · at least one step reached its output limit.</p>}
        {detail.data.recoveries?.map(r=><a className="control" href={'#traces/'+r.id} key={r.id}>Retry · {r.id} <Badge status={r.status}/></a>)}
        {detail.data.workflow?.retry_of&&<p className="muted">Recovery of <button className="text-button mono" onClick={()=>open(detail.data!.workflow!.retry_of!)}>{detail.data.workflow.retry_of}</button></p>}
        <div className="readout"><Copy label="trace ID" value={id}/>{Object.entries(reused).map(([role,source])=><a className="cyan" key={role} href={'#traces/'+source}>{title(role)} reused ↗</a>)}</div>
        <div className="readout"><strong>Wall time · {spans.some(s=>s.end_at&&s.duration_ms==null)?'unknown':elapsed(end-start)}</strong>
        {!!detail.data.incidents.length&&<a className="text-button" href={'#incidents/'+encodeURIComponent(id)}>{detail.data.incidents.length} related incidents →</a>}</div>
        <small>Bar positions use recorded timestamps. Labels show measured agent duration.</small>
        <div className="branch"><div/><div className="axis"><span>Offset</span><div>{[0,.5,1].map(t=><small key={t}>{elapsed(Math.round((end-start)*t))}</small>)}</div></div></div>
        {spans.map(span=>{
          const chain=ancestors(span,lookup)
          if(chain.some(s=>fold.includes(s.span_id)))return null
          const ms=duration(span)
          const closed=fold.includes(span.span_id)
          const offset=(Date.parse(span.start_at)-start)/Math.max(1,end-start)*100
          const width=(span.end_at?Math.max(0,Date.parse(span.end_at)-Date.parse(span.start_at)):ms)/Math.max(1,end-start)*100
          return <div className="branch" key={span.span_id}>
          <div style={{paddingLeft:Math.min(5,chain.length)*4}}>{parents.has(span.span_id)&&<button className="icon-button" aria-label={'Toggle descendants of '+span.agent_id} aria-expanded={!closed} onClick={()=>setFold(closed?fold.filter(v=>v!==span.span_id):[...fold,span.span_id])}>{closed?'▸':'▾'}</button>}</div>
          <div className="span"><button aria-pressed={inspect===span} onClick={()=>select(span.span_id)} title={span.end_at&&span.duration_ms==null?'Interrupted · duration unknown':span.start_at+' · +'+elapsed(Date.parse(span.start_at)-start)+' · '+elapsed(ms)}><span>{chain.length?'↳ ':''}{title(span.agent_id)}</span><div className="water-track"><i className={span.status} style={{left:offset+'%',width:width+'%'}}/></div><Badge status={span.status==='success'&&['length','max_tokens','limit'].includes(span.inference?.stop_reason||'')?'Incomplete':span.status}/><span className="muted mono">{span.end_at&&span.duration_ms==null?'—':elapsed(ms)}</span></button></div></div>
        })}
        {inspect&&<div className="trace-inspector"><h2>{title(inspect.agent_id)} · span details</h2><Copy label="span ID" value={inspect.span_id}/><dl className="span-meta"><dt>Span ID</dt><dd>{inspect.span_id}</dd><dt>Parent execution</dt><dd>{inspect.parent_span_id||'Root span'}</dd><dt>Started</dt><dd>{fullTime(inspect.start_at)}</dd><dt>Ended</dt><dd>{inspect.end_at?fullTime(inspect.end_at):'In progress'}</dd><dt>Tokens</dt><dd>{number(inspect.input_tokens)} input / {number(inspect.output_tokens)} output</dd>{env==='local'?<Inference span={inspect}/>:<><dt>Estimated cost</dt><dd>{money(inspect.estimated_cost,5)}</dd></>}</dl><Payload key={inspect.span_id} span={inspect}/></div>}
      </div>}
    </Panel>}
    <Panel className="trace-results" title="Execution spans" sub="Up to 250 matches · totals reflect matching spans only" action={<div className="actions">
      <label className="control"><Icon name="search" size={15}/><input aria-label="Filter traces" placeholder="Task, trace or agent" value={q} onChange={e=>setQ(e.target.value)}/></label>
      <label className="control"><select aria-label="Status filter" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option><option value="success">Succeeded</option><option value="failed">Failed</option><option value="running">Running</option>{env==='local'&&<option value="cancelled">Cancelled</option>}</select></label>
      <label className="control"><select aria-label="Sort traces" value={sort} onChange={e=>setSort(e.target.value)}><option value="latest">Latest first</option><option value="duration">Longest first</option>{env!=='local'&&<option value="cost">Highest cost</option>}</select></label>
    </div>}>{!results?<Empty>Loading traces…</Empty>:results.error?<Empty>{results.error}</Empty>:!results.rows.length?<Empty>No matching spans.</Empty>:groups(results.rows,s=>s.workflow_id).map(workflow=><section key={workflow[0].workflow_id}>
      {workflow.some(s=>s.trace_id!==workflow[0].trace_id)&&<h2 className="detail-body">{workflow[0].workflow_id}</h2>}
      {groups(workflow,s=>s.trace_id).map(rows=><details key={rows[0].trace_id} className="cluster"><summary><Summary rows={rows}/><Badge status={rows.some(s=>s.status==='failed')?'failed':rows.some(s=>s.status==='running')?'running':rows.some(s=>s.status==='cancelled')?'cancelled':rows.some(s=>s.incomplete)?'Incomplete':'success'}/></summary>
      <button className="text-button" onClick={()=>open(rows[0].trace_id)}>Inspect waterfall →</button><ExecutionTable spans={rows} open={open}/></details>)}</section>)}</Panel>
  </div>
}
