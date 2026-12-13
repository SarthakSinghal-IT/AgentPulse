import {useEffect,useState} from 'react'
import {Copy,Panel} from './ui'
import {hosted} from './provider'

type Agent={id:string;name:string;runs:number;last_seen:string|null;revoked:number}
const api='/api/external/agents'

export function ExternalAgents({inspect}:{inspect:(id:string)=>void}){
  const [agents,list]=useState<Agent[]>()
  const [name,rename]=useState('')
  const [secret,show]=useState<{id:string;key:string;name:string}>()
  const [error,fail]=useState('')
  const [busy,lock]=useState(false)
  const [version,refresh]=useState(0)
  useEffect(()=>{
    let active=true
    async function reload(){
      try{
        const response=await fetch(api,{cache:'no-store'})
        if(!response.ok)throw Error()
        const data=await response.json()
        if(active)list(data)
      }catch{if(active)fail('Could not load external agents. Refresh to retry.')}
    }
    void reload()
    const timer=setInterval(reload,10000)
    return ()=>{active=false;clearInterval(timer)}
  },[version])
  async function save(agent?:Agent){
    if(busy||(!agent&&!name.trim()))return
    if(agent&&!confirm('Revoke access for '+agent.name+'? New reports will stop. Existing traces will stay.'))return
    lock(true);fail('')
    try{
      const res=await fetch(api+(agent?'/'+agent.id+'/revoke':''),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(agent?{}:{name:name.trim()})})
      if(!res.ok)throw Error()
      const data=await res.json()
      if(!agent){show({...data,name:name.trim()});rename('')}
      else if(secret?.id===agent.id)show(undefined)
      refresh(v=>v+1)
    }catch{fail('Could not update agent. Check your connection and refresh the list.')}
    finally{lock(false)}
  }
  return <Panel className="external-connect" title="External agents" sub="Monitor a Python function in your own app. Execution and retries stay with your app."
    action={<button className="link" onClick={()=>{fail('');refresh(v=>v+1)}}>Refresh</button>}>
    <div className="inset">
      {error&&<p role="alert" className="error">{error}</p>}
      {secret?<div role="status" className="agent-key">
        <strong>{secret.name} · Save this key now</strong>
        <p>Shown once. Store it as AGENTPULSE_AGENT_KEY in your agent’s environment. Keep it out of source code and screenshots.</p>
        <div className="actions"><Copy value={secret.key} label="agent key"/><button className="control" onClick={()=>show(undefined)}>Done</button></div>
      </div>:<form onSubmit={e=>{e.preventDefault();void save()}}>
        <input className="control" aria-label="External agent name" placeholder="Agent name, e.g. Support triage" maxLength={64} required value={name} disabled={busy} onChange={e=>rename(e.target.value)}/>
        <button className="primary" disabled={busy||!name.trim()}>Add agent</button>
      </form>}
      {hosted&&<p>Render’s temporary storage can lose registrations and traces after sleep or redeploy.</p>}
      <details open={!!secret}><summary>Connect your Python agent</summary>
        <p>1. <a className="link" href="/api/external/sdk" download="agentpulse.py">Download agentpulse.py</a> next to your agent script. Python 3.10+ · no dependencies.</p>
        <p>2. Set AGENTPULSE_URL to <code>{location.origin}</code> and AGENTPULSE_AGENT_KEY to the copied key.</p>
        <p>3. Wrap your existing function and run it normally.</p>
        <pre>{'from agentpulse import monitor\n\nrun_agent = monitor(run_agent)'}</pre>
        <p>Each call sends status and latency. Prompts and results stay private. For measured usage, use track() instead.</p>
        <pre>{'from agentpulse import track\n\nwith track() as usage:\n    result = run_agent(task)\n    # Adapt to your provider’s usage fields\n    usage["input_tokens"] = result.usage.input_tokens\n    usage["output_tokens"] = result.usage.output_tokens'}</pre>
      </details>
      {!agents?'Loading agents…':!agents.length?'No registered agents yet. Add one to get a write-only key.':agents.map(a=>
        <div className="agent-entry" key={a.id}>
          <div><strong>{a.name}</strong><small>{a.id.slice(-8)} · {a.revoked?'Revoked':a.last_seen?'Last event '+new Date(a.last_seen).toLocaleString():'Waiting for first run'}</small></div>
          <div className="actions"><button className="link" disabled={!a.runs} onClick={()=>inspect(a.id)}>{a.runs} runs →</button>
          {!a.revoked&&<button className="control" disabled={busy} onClick={()=>void save(a)}>Revoke</button>}</div>
        </div>)}
    </div>
  </Panel>
}
