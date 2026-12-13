import {publicDemo} from './provider'
import {gemini} from './provider'
import {recoveryQuestion,recoveryFallback} from './recoveryEvidence'
import {LocalAnalytics} from './Local'
import {Signals} from './Signals'
import {incidentGroups} from './evidence'
import { useEffect, useState, type FormEvent } from 'react'
import { api, compact, elapsed, fullTime, money, number, title, type Agent, type Data, type Environment, type Incident } from './model'
import { Copy,Badge, Chart, Empty, Icon, Panel } from './ui'
import { Network } from './Network'
import { useTrace } from './Traces'

export function Analytics({data}:{data:Data}) {
  if(data.inference)return <LocalAnalytics data={data}/>
  const labels=Object.fromEntries([...data.agents.map(a=>[a.id,a.name]),...data.workflows.map(w=>[w.id,w.label])])
  return <>
    <div className="metrics analytics-metrics">{[['Estimated total',money(data.metrics.cost)],['Estimated cost per completed span',money(data.metrics.average_cost,5)],['Total tokens',number(data.metrics.tokens)]].map(([label,value])=><div className="metric" key={label}><div className="metric-label">{label}</div><div className="metric-value">{value}</div></div>)}</div>
    <Signals data={data}/>
    <div className="overview-grid">
      <Panel title="Highest estimated span costs" sub="Open an execution to inspect its inputs">
        {data.expensive.length?data.expensive.map(s=><a className="list-row" key={s.trace_id+s.span_id} href={'#traces/'+encodeURIComponent(s.trace_id)}><span className="list-main">{title(s.agent_id)} · {s.trace_id}</span>{elapsed(s.duration_ms)} · {money(s.estimated_cost,6)}</a>):<Empty/>}
      </Panel>
      <Panel title="Token distribution" sub="Share of recorded input and output tokens">
        {data.metrics.tokens?<div className="detail-body">{data.by_agent.map(a=><div className="histogram" key={a.id}><span>{labels[a.id]}</span><meter max={data.metrics.tokens} value={a.tokens}/><span>{(100*a.tokens/data.metrics.tokens).toFixed(1)}%</span></div>)}</div>:<Empty/>}
      </Panel>
      <Panel title="Estimated cost trend" sub="USD estimates · provider billing is unavailable"><Chart data={data.series} kind="cost"/></Panel>
      <Panel title="Latency distribution" sub="Completed spans by duration">{data.histogram.some(b=>b.count)?<div className="detail-body">{data.histogram.map(b=><div className="histogram" key={b.label}><span>{b.label}</span><meter min={0} max={Math.max(...data.histogram.map(v=>v.count),1)} value={b.count}/><span>{b.count}</span></div>)}</div>:<Empty>No completed spans.</Empty>}</Panel>
      <Panel title="Token usage over time"><Chart data={data.series} kind="tokens"/></Panel>
      <Panel title="Most expensive agents" sub="Ranked by estimated cost"><CostRows groups={data.by_agent} labels={labels}/></Panel>
      <Panel title="Cost per workflow execution" sub="Highest estimated costs in the selected range"><CostRows groups={data.by_workflow.slice(0,20)} labels={labels}/></Panel>
    </div>
  </>
}
function CostRows({groups,labels}:{groups:Data['by_agent'];labels:Record<string,string>}) {
  return groups.length?<div className="table-scroll"><table><thead><tr><th>Name</th><th>Tokens</th><th>Est. cost</th></tr></thead><tbody>{groups.map(g=><tr key={g.id}><td title={g.id}>{labels[g.id]||title(g.id)}</td><td>{compact(g.tokens)}</td><td className="mono">{money(g.cost,4)}</td></tr>)}</tbody></table></div>:<Empty>No completed telemetry.</Empty>
}

export function Incidents({incidents,open,update,ask,target,retry,agents}:{target:string;retry?:(id:string)=>void;agents:Agent[];incidents:Incident[];open:(id:string)=>void;update:(id:string,status:string)=>Promise<void>;ask:(id:string)=>void}) {
  const [filter,setFilter]=useState(target?'all':'unresolved')
  const [severity,setSeverity]=useState('all')
  const matches=incidents.filter(i=>(!target||i.trace_id===target)&&(severity==='all'||severity===i.severity)&&(filter==='all'||(filter==='unresolved'?i.status!=='resolved':i.status===filter)))
  const [selected,choose]=useState('')
  const grouped=incidentGroups(matches)
  const group=grouped.find(list=>list.some(i=>i.id===selected))||grouped[0]
  const item=group?.find(i=>i.id===selected)||group?.[0]
  const index=agents.findIndex(a=>a.id===item?.agent_id)
  const blocked=retry&&index>=0&&item?.category!=='budget'?agents.slice(index+1):[]
  const confirmed=item?.category.startsWith('injected')||item?.category==='restart'||item?.category==='truncated'
  return <>
    <div className="incident-filters">
      <span>{incidents.filter(i=>i.status==='open').length} open · {incidents.filter(i=>i.status==='acknowledged').length} acknowledged · {incidents.filter(i=>i.status==='resolved').length} resolved<br/>{matches.length} occurrences in {grouped.length} groups · {target||'latest 200 records'}</span>
      <div className="actions">
        {target&&<a className="control" href="#incidents">Clear trace filter</a>}
        <select className="control" aria-label="Severity" value={severity} onChange={e=>setSeverity(e.target.value)}>
          <option value="all">All severities</option>{[...new Set(incidents.map(i=>i.severity))].map(v=><option key={v}>{v}</option>)}
        </select>
        <select className="control" aria-label="Incident status" value={filter} onChange={e=>setFilter(e.target.value)}>
          <option value="unresolved">Unresolved</option><option value="all">All incidents</option>
          <option value="open">Open</option><option value="acknowledged">Acknowledged</option><option value="resolved">Resolved</option>
        </select>
      </div>
    </div>
    {!item?<Empty>{filter==='unresolved'?'No unresolved incidents match these filters.':'No incidents match these filters.'}</Empty>:<div className="cases">
      <Panel title="Incident groups" className="case-index">
        {grouped.map(list=><button key={list[0].id} className="list-row full-button" aria-pressed={list===group} onClick={()=>choose(list[0].id)}>
          <span className="list-main"><strong>{title(list[0].agent_id)} · {title(list[0].category)} × {list.length}</strong>
            <small>Last {fullTime(list[0].timestamp)}</small></span><Badge status={list[0].severity}/>
        </button>)}
      </Panel>
      <div className="case-detail">
        <Panel title={title(item.agent_id)+' · '+title(item.category)} sub={item.label||item.trace_id} action={<Badge status={item.status}/>}>
          <div className="inset">
            <div className="case-error"><Icon name="incidents"/>{item.message}</div>
            <dl>
              <dt>Recorded at</dt><dd>{fullTime(item.timestamp)}</dd>
              <dt>Recorded span</dt><dd><a className="link" href={'#traces/'+encodeURIComponent(item.trace_id)}>{item.span_id} ↗</a></dd>
              <dt>{confirmed?'Confirmed cause':'Inferred cause'}</dt><dd>{item.root_cause}</dd>
              {!!blocked.length&&<><dt>Blocked dependencies</dt><dd className="blocked-steps">{blocked.map(a=><span key={a.id}>↳ {a.name}</span>)}</dd></>}
              <dt>Recommended action</dt><dd>{item.recovery_id?'Inspect the successful retry and review its output.':item.action}</dd>
            </dl>
            <div className="actions">
              {item.recovery_id&&<a className="primary" href={'#recovery/'+item.recovery_id}>View recovery ↗</a>}
              {!item.recovery_id&&item.status!=='resolved'&&retry&&item.workflow_status==='failed'&&item.category!=='budget'&&<button className="primary" onClick={()=>retry(item.trace_id)}>Selective retry</button>}
              {item.status==='open'&&<button className="control" onClick={()=>void update(item.id,'acknowledged')}>Acknowledge</button>}
              {item.status!=='resolved'&&<button className="control" onClick={()=>void update(item.id,'resolved')}>Resolve</button>}
              <button className="control" onClick={()=>ask(item.trace_id)}>Diagnose</button>
              <button className="link" onClick={()=>open(item.trace_id)}>Trace ↗</button>
              {retry&&<a className="link" href={'#recovery/'+encodeURIComponent(item.trace_id)}>Linked retries ↗</a>}
            </div>
          </div>
        </Panel>
        <Panel title="Occurrence timeline" sub={'First seen '+fullTime(group.at(-1)!.timestamp)+' · Last seen '+fullTime(group[0].timestamp)}>
          {group.map(i=><button aria-pressed={i.id===item.id} className="list-row full-button" key={i.id} onClick={()=>choose(i.id)}>
            <Icon name="clock" size={14}/><span className="list-main">{fullTime(i.timestamp)}</span>
            <span className="mono">{i.trace_id}</span><Badge status={i.status}/>
          </button>)}
        </Panel>
      </div>
    </div>}
  </>
}

export function Replay({id,env,revision,data,pick}:{id:string;env:Environment;revision:number;data:Data;pick:(id:string)=>void}) {
  const {data:trace,error}=useTrace(id,env,revision)
  const [tick,setTick]=useState(0)
  const [eventIndex,pin]=useState<number>()
  function move(value:number,i?:number){setPlaying(false);setTick(value);pin(i)}
  const [playing,setPlaying]=useState(false)
  const [speed,setSpeed]=useState(1)
  useEffect(()=>{move(0,0)},[id])
  const events=trace?.events||[]
  const beginning=events.length?Date.parse(events[0].timestamp):0
  const positions=events.map(e=>Date.parse(e.timestamp)-beginning)
  const end=Math.max(1,positions.at(-1)||0)
  const nextIndex=positions.findIndex(value=>value>tick)
  const index=eventIndex??(nextIndex===-1?positions.length-1:nextIndex-1)
  const visible=events.slice(0,index+1)
  useEffect(()=>{
    if(!playing) return
    let frame=0
    let previous=performance.now()
    const animate=(now:number)=>{
      const delta=now-previous
      if(delta>=32){
        previous=now
        setTick(value=>Math.min(end,value+delta*speed))
      }
      frame=requestAnimationFrame(animate)
    }
    frame=requestAnimationFrame(animate)
    return ()=>cancelAnimationFrame(frame)
  },[playing,speed,end])
  useEffect(()=>{if(tick>=end)setPlaying(false)},[tick,end])
  const states=new Map<string,Agent['status']>()
  for(const e of visible) if(e.event_type==='start'||e.event_type==='finish') states.set(e.agent_id,e.status)
  const agents=data.agents.map(a=>({...a,status:states.get(a.id)||'idle'}))
  const seen=new Map(visible.filter(e=>e.event_type==='start'||e.event_type==='finish').map(e=>[e.span_id,e]))
  const spans=(trace?.spans||[]).filter(s=>seen.has(s.span_id)).map(s=>
    seen.get(s.span_id)?.event_type==='finish'?s:{...s,end_at:undefined,status:'running' as const,
      output:undefined,inference:undefined,error_message:undefined,input_tokens:null,output_tokens:null})
  const complete=data.workflows.filter(w=>w.status!=='running')
  return <>
    <div className="playback-banner"><Icon name="replay"/>Recorded events · playback runs without model inference
      <button className="control" onClick={()=>document.fullscreenElement?document.exitFullscreen():document.querySelector('main')?.requestFullscreen?.().catch(()=>{})}>Fullscreen</button></div>
    <Panel title="Playback controls" sub={trace?.workflow?.label||'Choose a completed workflow'} action={<label className="control"><select aria-label="Replay workflow" value={id} onChange={e=>pick(e.target.value)}><option value="">Select a workflow</option>{id&&!complete.some(w=>w.trace_id===id)&&<option value={id}>{id}</option>}{complete.map(w=><option value={w.trace_id} key={w.id}>{w.label} · {w.trace_id}</option>)}</select></label>}>
      {error?<Empty>{error}</Empty>:!events.length?<Empty>{id?'Loading recorded events…':'Select a completed workflow to replay.'}</Empty>:trace?.workflow?.status==='running'?<Empty>Replay is available when this workflow completes.</Empty>:<div className="playback">
        <div className="actions"><button className="primary" onClick={()=>{pin(undefined);if(tick>=end)setTick(0);setPlaying(v=>!v)}}><Icon name={playing?'pause':'play'} size={16}/>{playing?'Pause':'Play'}</button><button className="control" onClick={()=>move(0,0)}><Icon name="refresh" size={15}/> Restart</button><button className="control" disabled={index<=0} onClick={()=>move(positions[index-1],index-1)}>Previous event</button><button className="control" disabled={index>=positions.length-1} onClick={()=>move(positions[index+1],index+1)}>Next event</button>
          <label className="control"><select aria-label="Playback speed" value={speed} onChange={e=>setSpeed(+e.target.value)}>{[.5,1,2,4].map(s=><option key={s} value={s}>{s}× speed</option>)}</select></label>
        </div>
        <div className="markers">{events.map((e,i)=><button key={e.event_id} className={e.status} aria-label={'Jump to '+e.event_type+' '+e.agent_id+' '+e.status} title={title(e.agent_id)+' · '+e.status+' · '+elapsed(positions[i])} onClick={()=>move(positions[i],i)} style={{left:positions[i]/end*100+'%'}}/>)}</div>
        <input aria-label="Replay position"  type="range" min="0" max={end} value={Math.floor(tick)} onChange={e=>move(+e.target.value)}/>
        <div className="muted mono">{elapsed(Math.floor(tick))} / {elapsed(end)} · {visible.length} of {events.length} recorded events{index===events.length-1?' · Playback complete':''}</div>
      </div>}
    </Panel>
    {!id&&<Panel title="Recent replayable workflows">{complete.length?complete.slice(0,10).map(w=><button className="list-row full-button" key={w.id} onClick={()=>pick(w.trace_id)}><Icon name="play"/><strong className="list-main">{w.label}<small>{w.trace_id} · {fullTime(w.created_at)}</small></strong><Badge status={w.status}/></button>):<Empty>No completed runs in this range.</Empty>}</Panel>}
    {!!visible.length&&trace?.workflow?.status!=='running'&&<><Network key={id} local={env==='local'} demo={env!=='external'} playhead={beginning+Math.floor(tick)} paused={!playing} agents={agents} spans={spans} events={[...visible].reverse()}/><Panel title="Recorded timeline"><div className="list">{[...visible].reverse().map(e=><div className="list-row" key={e.event_id}><Icon name={e.status==='failed'?'incidents':'pulse'} size={16}/><time>{fullTime(e.timestamp)}</time><span className="list-main">{title(e.agent_id)} · {title(e.event_type)}{typeof e.metadata.from==='string'&&' from '+title(e.metadata.from)}</span><Badge status={e.status}/></div>)}</div></Panel></>}
  </>
}

const common=['Why did this workflow fail?','Which agent is consuming the most tokens?','What caused the latency spike?','How can I optimize this workflow?','Which agent is least reliable?']
type Evidence={recovery?:{avoided:number|null;successes:number;failed:number;incomplete_outputs:number};mode?:string;answer?:string;metrics?:Data['metrics'];references?:Incident[];traces?:string[]}
export function Copilot({env,minutes,traceId,diagnostic,workflows}:{workflows:Data['workflows'];env:Environment;minutes:number;traceId:string;diagnostic:number}) {
  const questions=env!=='external'?[...common,'Which agents were blocked?','What did selective recovery avoid?']:common
  const [useModel,toggle]=useState(false)
  const [context,select]=useState(traceId)
  const [input,setInput]=useState('')
  const [messages,setMessages]=useState<({question:string;context:string}&Evidence)[]>([])
  const [pending,setPending]=useState(false)
  useEffect(()=>{
    const chat=document.querySelector('.chat')
    if(chat)chat.scrollTop=chat.scrollHeight
  },[messages])
  async function ask(question:string) {
    if(!question.trim()||pending)return
    setPending(true)
    setMessages(m=>[...m,{question,context}])
    try {
      const result=await api<Evidence>('/copilot','POST',{question,use_model:useModel,environment:env,minutes,trace_id:context||null})
      if(env!=='external'&&recoveryQuestion(question)&&!result.recovery)
        Object.assign(result,await recoveryFallback(env,minutes,context))
      setMessages(m=>m.map((entry,i)=>i===m.length-1?{...entry,...result}:entry))
    }catch(e){setMessages(m=>m.map((entry,i)=>i===m.length-1?{...entry,answer:(e as Error).message}:entry))}
    finally{setPending(false)}
  }
  useEffect(()=>{if(diagnostic&&traceId)void ask(questions[0])},[diagnostic])
  function submit(e:FormEvent){e.preventDefault();setInput('');void ask(input)}
  return <Panel title="Diagnostic assistant" sub={useModel?(gemini?'Gemini selects verified findings':'Local model selects verified findings'):'Deterministic rules · stored telemetry'} action={<select aria-label="Workflow context" className="control" value={context} disabled={pending} onChange={e=>select(e.target.value)}><option value="">All workflows in range</option>{context&&!workflows.some(w=>w.trace_id===context)&&<option value={context}>{context}</option>}{workflows.map(w=><option key={w.id} value={w.trace_id}>{w.label} · {w.trace_id}</option>)}</select>} className="copilot-panel">
    {!publicDemo()&&<label className="model-choice"><input type="checkbox" disabled={pending} checked={useModel} onChange={e=>toggle(e.target.checked)}/> Use {gemini?'Gemini · sends your question and findings to Google':'Ollama to analyze evidence'} · deterministic fallback</label>}
    <div className="chat" aria-busy={pending} role="log" aria-label="Diagnostic history">{messages.length?messages.map((m,i)=><div className="exchange" key={i}><p className="question">{m.question}</p><p className="answer"><Icon name="copilot" size={18}/><span>{m.answer||'Analyzing telemetry…'}</span></p>
      {m.answer&&<Copy value={m.answer} label="response"/>}
      {m.metrics&&<div className="evidence">
        <p className="violet">{m.mode}</p>
        {m.recovery&&<div className="impact-strip">{m.recovery.avoided!=null&&<div><small>Calls avoided</small><strong>{m.recovery.avoided}</strong></div>}<div><small>Successful retries</small><strong>{m.recovery.successes}</strong></div><div><small>Failed</small><strong>{m.recovery.failed}</strong></div><div><small>Incomplete after success</small><strong>{m.recovery.incomplete_outputs}</strong></div></div>}
        <strong>{m.context||'Selected range'} · {m.metrics.success+m.metrics.failed} spans ended · {m.metrics.failed} failed · {number(m.metrics.tokens)} reported tokens {env!=='local'&&money(m.metrics.cost,5)+' est.'}</strong>
        <div className="actions">{m.traces?.map(id=><a className="text-button" key={id} href={'#traces/'+encodeURIComponent(id)}>Trace {id}</a>)}</div>
        {m.traces?.length&&/recover|reus|retr|avoid/i.test(m.question)?<a className="link" href="#recovery">Compare retry attempts →</a>:null}
        {m.references?.map(i=><p key={i.id}><a className="text-button" href={'#incidents/'+encodeURIComponent(i.trace_id)}>{title(i.category)} · {i.agent_id} →</a> {i.action}</p>)}
      </div>}</div>):<><div className="chat-intro"><span className="agent-icon"><Icon name="copilot" size={24}/></span><h2>What would you like to investigate?</h2><p>Ask about recorded failures, token usage, cost, and latency.</p></div><div className="suggestions topics">{['Recovery','Failures','Performance'].map((label,i)=>{
      const list=questions.filter(q=>(recoveryQuestion(q)?0:/fail|block|reliable/.test(q)?1:2)===i)
      return list.length?<section key={label}><small>{label}</small>{list.map(q=><button className="control" key={q} onClick={()=>void ask(q)}>{q}</button>)}</section>:null
    })}</div></>}</div>
    {!!messages.length&&<div className="suggestions">{questions.filter(q=>q!==messages.at(-1)?.question).map(q=><button disabled={pending} key={q} className="control" onClick={()=>void ask(q)}>{q}</button>)}</div>}
    <form className="chat-form" onSubmit={submit}><input value={input} aria-label="Ask the diagnostic assistant" placeholder="Ask about your telemetry…" maxLength={800} onChange={e=>setInput(e.target.value)}/><button className="primary" disabled={!input.trim()||pending} type="submit">Send <Icon name="arrow" size={15}/></button></form>
  </Panel>
}
