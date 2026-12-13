import {Markdown} from './Reports'
import {Inference,output,type Preview} from './Local'
import {timing,displayState} from './evidence'
import {useClock} from './clock'
const roles:Record<string,string>={orchestrator:'network',research:'search',planning:'layers',coding:'terminal',verification:'check',reporting:'analytics'}
import { useRef, useState, useEffect, type PointerEvent } from 'react'
import { elapsed, money, number, title, type Agent, type Event, type Span } from './model'
import { Badge, Empty, Icon, Panel } from './ui'

export function Network({agents,spans=[],events=[],demo=false,playhead,paused=false,local=false,preview,terminal=false,presenting=false}:{presenting?:boolean;terminal?:boolean;local?:boolean;preview?:Preview;paused?:boolean;demo?:boolean;playhead?:number;agents:Agent[];spans?:Span[];events?:Event[]}) {
  const [large,enlarge]=useState(false)
  const [selected,setSelected]=useState('')
  const [view,setView]=useState({x:0,y:0,zoom:1})
  const [small,narrow]=useState(()=>typeof window!=='undefined'&&window.innerWidth<620)
  useEffect(()=>{
    const query=matchMedia('(max-width:619px)')
    const resize=()=>{narrow(query.matches);setView({x:0,y:0,zoom:1})}
    query.addEventListener('change',resize)
    return ()=>query.removeEventListener('change',resize)
  },[])
  const drag=useRef<DOMPoint|null>(null)
  const tick=useClock(playhead===undefined&&spans.some(s=>s.status==='running'))
  const now=playhead??tick
  const ended=terminal||events.some(e=>e.event_type==='workflow'&&e.status!=='running')
  const retry=events.find(e=>e.event_type==='retry')
  const focus=selected||agents.find(a=>a.status==='failed'||a.status==='running')?.id||spans.at(-1)?.agent_id
  const latest=new Map(spans.map(s=>[s.agent_id,s]))
  const inspected=latest.get(focus||'')
  const reused=(local?retry?.metadata.reused:undefined) as Record<string,string>|undefined
  const failure=demo?agents.findIndex(a=>a.status==='failed'):-1
  const cols=small?2:3
  const width=small?460:720
  const height=Math.ceil(agents.length/cols)*158+14
  if(!agents.length) return <Panel title="Agent topology"><Empty>No agents in this environment.</Empty></Panel>
  const selectedAgent=agents.find(a=>a.id===focus)
  const coords=(i:number)=>({x:(small?12:20)+(Math.floor(i/cols)%2?cols-1-i%cols:i%cols)*245,y:18+Math.floor(i/cols)*158})
  const changeZoom=(delta:number)=>setView(v=>{
    const zoom=Math.max(.55,Math.min(2.6,v.zoom+delta))
    return {zoom,x:width/2-(width/2-v.x)*zoom/v.zoom,y:height/2-(height/2-v.y)*zoom/v.zoom}
  })
  const lookup=new Map(spans.map(s=>[s.span_id,s]))

  const recorded=spans.flatMap(s=>{
    const parent=lookup.get(s.parent_span_id||'')
    return parent?[{from:parent.agent_id,to:s.agent_id,status:s.status}]:[]
  })
  const planned=demo?agents.slice(1).flatMap((agent,i)=>{
    const from=agents[i].id
    if(reused?.[from]&&agent.id===retry?.agent_id)return [{from,to:agent.id,status:agent.status}]
    return recorded.some(edge=>edge.from===from&&edge.to===agent.id)?[]:[{from,to:agent.id,status:failure>=0&&i>=failure?'blocked':'planned'}]
  }):[]
  const edges=[...planned,...recorded]
  function appearance(agent:Agent,i:number){

    if(ended&&agent.status==='running')return 'idle'
    return displayState(agent.id,agent.status,!!reused?.[agent.id],failure>=0&&i>failure,retry?.agent_id,ended)
  }
  function position(e:PointerEvent<SVGSVGElement>) {
    const matrix=e.currentTarget.getScreenCTM()
    return matrix?new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse()):null
  }
  function move(e:PointerEvent<SVGSVGElement>) {
    const previous=drag.current
    if(!previous) return
    const next=position(e)
    if(!next) return
    drag.current=next
    setView(v=>({...v,x:v.x+next.x-previous.x,y:v.y+next.y-previous.y}))
  }
  return <div className={'split'+(large?' expanded':'')} onKeyDown={e=>{if(e.key==='Escape')enlarge(false)}}><Panel action={<button className="control" aria-pressed={large} onClick={()=>enlarge(!large)}><Icon name="expand" size={15}/>{large?'Exit canvas':'Full canvas'}</button>} title={playhead===undefined?'Execution canvas':'Recorded execution'} sub={failure>=0?'Dashed red paths show downstream steps blocked by this failure.':undefined} className="topology">
    {retry&&<div className="lineage"><span>↳ {local?'Selective retry':'Simulation retry'} · {String(retry.metadata.retry_of||'')}</span><span>{local?Object.keys(reused||{}).length+' reused · ':''}{spans.length} started in this attempt</span></div>}
    <div className={paused?'flow paused':'flow'}>
      <svg data-topology="true" viewBox={'0 0 '+width+' '+height} aria-label="Agent communication graph" onPointerDown={e=>{
        if(e.target!==e.currentTarget) return
        e.currentTarget.setPointerCapture(e.pointerId)
        drag.current=position(e)
      }} onPointerMove={move} onLostPointerCapture={()=>{drag.current=null}}>
        <defs><pattern id="blocked-pattern" width="8" height="8" patternUnits="userSpaceOnUse"><path d="M0 8L8 0" stroke="var(--red)" strokeOpacity=".14" strokeWidth="2"/></pattern><marker id="tip" markerWidth="5" markerHeight="6" refX="5" refY="3" orient="auto"><path fill="var(--arrow)" d="M0 0L5 3 0 6Z"/></marker></defs>
        <g transform={`translate(${view.x},${view.y}) scale(${view.zoom})`}>
          {edges.map((edge,i)=>{
            const from=coords(agents.findIndex(a=>a.id===edge.from)),to=coords(agents.findIndex(a=>a.id===edge.to))
            const right=from.x<to.x
            const down=from.y<to.y
            const route=from.y===to.y?
              from.x===to.x?`M${from.x+58} ${from.y} c0 -21 70 -21 70 0`:
              `M${from.x+(right?190:0)} ${from.y+53} H${to.x+(right?0:190)}`:
              `M${from.x+95} ${from.y+(down?106:0)} v${down?25:-25} H${to.x+95} V${to.y+(down?0:106)}`
            return <g key={i}><path markerEnd="url(#tip)" d={route} className={'edge '+edge.status+(retry&&edge.status==='success'?' recovered':'')+(reused?.[edge.to]?' reused':'')}/>
              {!ended&&!paused&&edge.status==='running'&&<circle className="packet" r="4" fill="var(--brand)"><animateMotion dur=".65s" repeatCount="indefinite" path={route}/></circle>}</g>
          })}
          {agents.map((agent,i)=>{
            const {x,y}=coords(i)
            const span=latest.get(agent.id)
            const done=span&&span.status!=='running'
            const visual=appearance(agent,i)
            const truncated=['length','max_tokens','limit'].includes(span?.inference?.stop_reason||'')
            const state=visual==='success'?truncated?'Success · limit':'Succeeded':title(visual)
            return <g key={agent.id} transform={`translate(${x},${y})`} tabIndex={0} role="button" aria-label={agent.name+' agent details · '+state} className={'flow-node '+appearance(agent,i)+(focus===agent.id?' selected':'')} onClick={()=>setSelected(agent.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();setSelected(agent.id)}}}>
              <rect width="190" height="106" rx="10"/>{visual==='blocked'&&<path d="M1 1H189V105H1Z" fill="url(#blocked-pattern)"/>}
              <g transform="translate(13,13)" color={visual==='success'?'var(--green)':visual==='reused'?'var(--cyan)':visual==='failed'?'var(--red)':'var(--link)'}><Icon name={roles[agent.id]||'token'}/></g>
              <text x="39" y="27">{agent.name.slice(0,17)}</text>
              <circle cx="18" cy="49" r="4"/><text className="node-status" x="29" y="53">{state}</text>
              <text className="node-status" textAnchor="end" x="176" y="53">{span?elapsed(done?span.duration_ms:timing(span,now)):'—'}</text>
              <text className="node-status" x="14" y="78">{done&&span.input_tokens!=null&&span.output_tokens!=null?number(span.input_tokens+span.output_tokens)+' tok':'— tok'}</text>
              <text className="node-status" textAnchor="end" x="176" y="78">{local?(done&&span.inference?.tokens_per_second!=null?span.inference.tokens_per_second+' t/s':''):(done?money(span.estimated_cost,5):'—')+' est.'}</text>
              <path stroke="var(--border)" strokeWidth="3" d="M14 92h162"/>
              {span&&<path className="stage" strokeWidth="3" stroke={done?(truncated?'#f6ba69':span.status!=='success'?'var(--red)':'var(--green)'):'#ba95ff'} d="M14 92h162"/>}
            </g>
          })}
        </g>
      </svg>
      <div className="map">{agents.map((a,i)=>{
        const {x,y}=coords(i)
        return <button key={a.id} aria-label={'Center '+a.name} className={appearance(a,i)} style={{left:x/width*100+'%',width:190/width*100+'%',top:y/height*100+'%',height:106/height*100+'%'}} onClick={()=>{setSelected(a.id);setView({zoom:1.6,x:width/2-(x+95)*1.6,y:height/2-(y+53)*1.6})}}/>
      })}</div><div className="zoom"><button className="icon-button" aria-label="Zoom in" onClick={()=>changeZoom(.15)}><Icon name="plus" size={15}/></button><button className="icon-button" aria-label="Zoom out" onClick={()=>changeZoom(-.15)}><Icon name="minus" size={15}/></button><button className="icon-button" aria-label="Fit to view" onClick={()=>setView({x:0,y:0,zoom:1})}><Icon name="refresh" size={15}/></button></div>
    </div>
    <div className="canvas-key">{[...new Set(agents.map(appearance))].map(s=><Badge key={s} status={s}/>)}<span>Drag to pan · Select a node to inspect</span></div>
  </Panel>
  <Panel className="inspector" title={selectedAgent?selectedAgent.name:'Agent details'} sub={selectedAgent?.role}>
    {selectedAgent?<div className="detail-body">
      {selected&&<button className="link follow" onClick={()=>setSelected('')}>Follow execution</button>}<Badge status={reused?.[selectedAgent.id]?'Reused':failure>=0&&agents.indexOf(selectedAgent)>failure?'Blocked':appearance(selectedAgent,agents.indexOf(selectedAgent))}/>
      {local&&reused?.[selectedAgent.id]&&<a className="text-button" href={'#traces/'+reused[selectedAgent.id]}> View source →</a>}
      {inspected&&<div className="node-facts"><strong>{inspected.end_at?elapsed(inspected.duration_ms):elapsed(timing(inspected,now))}</strong><span>{number(inspected.input_tokens)} in · {number(inspected.output_tokens)} out</span></div>}
      {local&&inspected&&<>
        <details open key={inspected.span_id}><summary>{presenting&&inspected.agent_id==='reporting'?'Final report · unvalidated':'Agent output'}</summary>{output(inspected)?<Markdown text={output(inspected)}/>:<pre className="preview">{inspected.status==='running'?(preview&&preview.agent_id===focus?preview.text:'Waiting for first output…'):output(inspected)||inspected.error_message||(['length','max_tokens','limit'].includes(inspected.inference?.stop_reason||'')?'Incomplete output withheld.':'No output recorded.')}</pre>}</details>
        {inspected.output&&<details><summary>Raw output</summary><pre className="preview">{inspected.output}</pre></details>}
        <details><summary>Structured input</summary><pre className="preview">{inspected.input}</pre></details>
        <dl><Inference span={inspected}/></dl>
      </>}
      {!local&&inspected&&<details><summary>Input and output</summary><pre className="preview">{inspected.input||'—'}{'\n'}{inspected.output||'—'}</pre></details>}
      <dl><dt>Latest span</dt><dd>{latest.get(selectedAgent.id)?.span_id||'—'}</dd><dt>Next</dt><dd>{edges.filter(e=>e.from===focus).map(e=>title(e.to)+' · '+e.status).join(', ')||'—'}</dd><dt>Completed spans · range</dt><dd>{number(selectedAgent.stats?.count||0)}</dd>{!local&&<><dt>Est. cost · range</dt><dd>{money(selectedAgent.stats?.cost||0,3)}</dd></>}<dt>Incoming dependency</dt><dd>{edges.filter(e=>e.to===focus).map(e=>title(e.from)).join(', ')||'None recorded'}</dd><dt>Communication latency</dt><dd>{(() => {const last=events.find(e=>e.agent_id===focus&&e.event_type==='handoff');return typeof last?.metadata.latency_ms==='number'?elapsed(last.metadata.latency_ms):'Not measured'})()}</dd></dl></div>:<Empty>Select an agent in the graph.</Empty>}
  </Panel></div>
}
