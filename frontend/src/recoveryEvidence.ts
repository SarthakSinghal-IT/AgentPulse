import {api,type Environment,type Trace} from './model'
import type {Results,RecordRow} from './Recovery'

export const order=['orchestrator','research','planning','coding','verification','reporting']
export const recoveryQuestion=(q:string)=>/avoid|recov|reus|re-us|retr(y|i)|sav(ed|ings?)|skip|rerun|re-run|repeat|resum|re-execut|calls prevented|kept upstream/i.test(q)

export async function recoveryEvidence(env:Environment,minutes:number,id='',signal?:AbortSignal){
  const query='?environment='+env+'&minutes='+minutes+(id?'&trace_id='+encodeURIComponent(id):'')
  const raw=await api<Results>('/recovery'+query,'GET',undefined,signal)
  const items=[...new Map(raw.items.map(r=>[r.retry.id,r])).values()]
  // A pre-V6 server can keep serving the new static bundle until it is restarted.
  for(const row of items){
    if(row.states)continue
    if(env==='local'&&row.avoided==null&&row.reused)row.avoided=Object.keys(row.reused).length
    const trace=await api<Trace>('/traces/'+encodeURIComponent(row.retry.id)+'?environment='+env,'GET',undefined,signal)
    const spans=new Map(trace.spans.map(s=>[s.agent_id,s]))
    row.states={}
    let blocked=false
    for(const agent of order){
      const status=spans.get(agent)?.status
      row.states[agent]=status??(row.reused[agent]?'reused':blocked?'blocked':'not_executed')
      if(status==='failed')blocked=true
    }
    if(row.output_complete==null&&row.retry.status==='success'){
      if(row.retry.incomplete||trace.spans.some(s=>['length','max_tokens','limit'].includes(s.inference?.stop_reason||'')))row.output_complete=false
      else if(row.retry.incomplete===false&&spans.get('reporting')?.status==='success'&&!Object.keys(row.reused).length)row.output_complete=true
    }
  }
  const ended=items.filter(r=>['success','failed'].includes(r.retry.status))
  const good=ended.filter(r=>r.retry.status==='success')
  const count=(list:RecordRow[],key:'output_complete'|'comparable',value=true)=>list.some(r=>r[key]==null)?null:list.filter(r=>r[key]===value).length
  return {...raw,items,completed:ended.length,successes:good.length,complete_outputs:raw.complete_outputs??count(good,'output_complete'),
    incomplete_outputs:raw.incomplete_outputs??count(good,'output_complete',false),comparable:raw.comparable??count(ended,'comparable')}
}

export async function recoveryFallback(env:Environment,minutes:number,id:string){
  const {items,successes,completed,incomplete_outputs}=await recoveryEvidence(env,minutes,id)
  const avoided=items.reduce((n,r)=>n+Object.keys(r.reused).length,0)
  const answer=items.length?((env==='local'?avoided+' upstream calls avoided. ':'')+successes+' successful retries, '+(completed-successes)+' failed. Incomplete outputs after success · '+(incomplete_outputs??'unknown')+'.'):'No linked retries in this selection.'
  return {answer,traces:items.map(r=>r.retry.id),mode:'Deterministic · recorded retry chains'}
}
