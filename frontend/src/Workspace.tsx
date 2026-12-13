import {ExternalAgents} from './ExternalAgents'
import {gemini,hosted} from './provider'
import {useState} from 'react'
import {elapsed,fullTime,number,title,type Data,type Workflow} from './model'
import {Copy,Badge,Empty,Icon,Panel} from './ui'

export const roleIcons:Record<string,string>={orchestrator:'network',research:'search',planning:'layers',coding:'terminal',verification:'check',reporting:'analytics'}
export function outcome(w:Workflow){return w.incomplete&&w.status==='success'?'incomplete':w.status}
export function AgentList({data,short=false}:{data:Data;short?:boolean}){
  return <Panel title="Agent reliability" sub="Successful spans / completed spans" action={short?<a href="#agents" className="link">All agents <Icon name="arrow" size={14}/></a>:undefined}>
    {!data.agents.length?<Empty>No agents have reported in this environment.</Empty>:data.agents.slice(0,short?6:undefined).map(a=>{
      const stats=a.stats
      const fraction=stats?1-stats.failed/stats.count:null
      return <details key={a.id} className="reliability">
        <summary><Icon name={roleIcons[a.id]||'token'} size={16}/><strong>{a.name}</strong>
          {!short&&<small className="role-caption">{a.role} · {stats?.count??0} ended</small>}
          {!short&&<Badge status={a.status}/>}
          <div className="rail"><i style={{width:(fraction||0)*100+'%'}}/></div>
          <span>{fraction===null?'—':(fraction*100).toFixed(1)+'%'}</span><Icon name="chevron" size={13}/></summary>
        <div className="inset">{a.role}
          {stats?<p>{stats.count-stats.failed} / {stats.count} successful · {number(stats.tokens)} reported tokens · {elapsed(stats.latency)} cumulative latency</p>:<p>No completed spans.</p>}
          <a className="link" href={'#traces/search/'+encodeURIComponent(a.id)}>Find related spans →</a>
        </div>
      </details>
    })}
  </Panel>
}
export function Workflows({data,inspect}:{data:Data;inspect?:(id:string)=>void}){
  const [q,search]=useState('')
  const [status,filter]=useState('all')
  const rows=data.workflows.filter(w=>(w.label+' '+w.trace_id).toLowerCase().includes(q.toLowerCase())&&(status==='all'||outcome(w)===status))
  return <Panel title={inspect?'Workflow history':'Recent workflows'} action={inspect?<div className="actions">
    <input className="control" placeholder="Task or trace ID" aria-label="Search workflows" value={q} onChange={e=>search(e.target.value)}/>
    <select aria-label="Workflow outcome" className="control" value={status} onChange={e=>filter(e.target.value)}>
      {['all','running','success','failed','cancelled','incomplete'].map(s=><option key={s} value={s}>{title(s)}</option>)}
    </select></div>:<a className="link" href="#workflows">All workflows →</a>}>
    {!rows.length?<Empty>No matching workflows in this range.</Empty>:<div className="table-scroll"><table>
      <thead><tr><th>Workflow</th><th>Outcome</th><th>Started</th><th>Reported tokens</th>{inspect&&<th>Agent time</th>}{inspect&&<th>Inspect</th>}</tr></thead>
      <tbody>{rows.slice(0,inspect?undefined:6).map(w=>{
        const stats=data.by_workflow.find(g=>g.id===w.id)
        return <tr key={w.id}><td><a className="task-link" href={'#traces/'+encodeURIComponent(w.trace_id)}>{w.label}</a><small className="mono">{w.retry_of?'↳ Retry · ':''}{w.trace_id}</small></td><td><Badge status={outcome(w)}/></td><td>{fullTime(w.created_at)}</td><td>{stats?number(stats.tokens):'—'}</td>
          {inspect&&<td>{stats?elapsed(stats.latency):'—'}</td>}{inspect&&<td><div className="actions"><button className="link" onClick={()=>inspect(w.trace_id)}>Network</button><a className="link" href={'#replay/'+encodeURIComponent(w.trace_id)}>Replay</a></div></td>}
        </tr>
      })}</tbody>
    </table></div>}
  </Panel>
}

export function Integrations({inspect}:{inspect:(id:string)=>void}){
  return <div className="integrations">
    <ExternalAgents inspect={inspect}/>
    {gemini?<Panel title="Google Gemini" sub="Cloud inference · server credentials" action={<a href="/api/local/health" className="link">Check configuration →</a>}><div className="inset">The server streams responses from Google. A configured key does not guarantee quota. Use non-sensitive data and export results before the instance sleeps.</div></Panel>:<Panel title="Ollama" sub="Local AI · loopback only" action={<a href="/api/local/health" className="link">Check model →</a>}>
      <div className="inset"><p>Start Ollama, install the model and select Local AI in the environment menu.</p><Copy value="ollama pull qwen3:4b" label="model command"/><pre>ollama pull qwen3:4b{'\n'}ollama list</pre>Use AGENTPULSE_MODEL in .env to choose another installed local tag. Restart AgentPulse after changing it.</div>
    </Panel>}
    <Panel title="Raw telemetry API" sub="External telemetry · HTTP" action={<a href="/docs" className="link">API reference →</a>}>
      <div className="inset"><p>{hosted?'Send HTTPS requests with Basic authentication. The local example targets loopback.':'Run the example from the project root.'} Switch to External telemetry and inspect the new events in Traces.</p><Copy value="python3 -m scripts.send_telemetry" label="example command"/><pre>python3 -m scripts.send_telemetry</pre><dl><dt>Ingest</dt><dd>POST {location.origin}/api/telemetry</dd><dt>Stream</dt><dd>{location.protocol==='https:'?'wss':'ws'}://{location.host}/ws</dd></dl></div>
    </Panel>
  </div>
}
