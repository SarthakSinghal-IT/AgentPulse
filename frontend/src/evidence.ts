import type {Span,Incident} from './model'
export function groups<T>(items:T[],key:(item:T)=>string){
  const result=new Map<string,T[]>()
  for(const item of items){
    const k=key(item)
    if(!result.has(k))result.set(k,[])
    result.get(k)!.push(item)
  }
  return [...result.values()]
}
export const incidentGroups=(items:Incident[])=>groups(items,i=>JSON.stringify([i.agent_id,i.category]))
export function ancestors(span:Span,lookup:Map<string,Span>){
  const seen=new Set([span.span_id])
  const parents:Span[]=[]
  let parent=lookup.get(span.parent_span_id||'')
  while(parent&&!seen.has(parent.span_id)){
    parents.push(parent)
    seen.add(parent.span_id)
    parent=lookup.get(parent.parent_span_id||'')
  }
  return parents
}
export function timing(s:Span,now:number){
  if(s.end_at&&s.duration_ms!=null)return s.duration_ms
  const start=Date.parse(s.start_at)
  return Math.max(0,(s.end_at?Date.parse(s.end_at):s.status==='running'?now:start+(s.duration_ms??0))-start)
}

export function currentGraph(active:string|undefined,selection:string,latest:string|undefined,show:boolean,history=''){
  return active||(show?history||latest||selection:selection||latest)||''
}
export function displayState(agent:string,status:string,reused:boolean,blocked:boolean,retryAgent?:string,terminal=false){
  if(reused)return 'reused'
  if(blocked)return 'blocked'
  if(!terminal&&status==='running'&&agent===retryAgent)return 'recovering'
  return status
}
export function streamMatches(source:string|undefined,environment:string){
  return !source||source===environment
}
