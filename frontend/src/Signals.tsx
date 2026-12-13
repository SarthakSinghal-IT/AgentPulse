import {useEffect,useState} from 'react'
import {elapsed,money,type Data} from './model'

export function Count({value,format}:{value:number;format:(n:number)=>string}){
  const [current,set]=useState(value)
  useEffect(()=>{
    if(matchMedia('(prefers-reduced-motion: reduce)').matches){set(value);return}
    const start=performance.now()
    let frame=0
    function step(now:number){
      const t=Math.min(1,(now-start)/350)
      set(value+(current-value)*(1-t)**3)
      if(t<1)frame=requestAnimationFrame(step)
    }
    frame=requestAnimationFrame(step)
    return ()=>cancelAnimationFrame(frame)
  },[value])
  return <>{format(current)}</>
}

export function Signals({data}:{data:Data}){
  const m=data.metrics
  const count=m.failed+m.success
  const unreliable=count>=10&&m.failed/count>=.05
  const costly=data.by_agent[0]
  const slowest=data.expensive.find(s=>(s.duration_ms??0)>=2000)
  return <section className="panel detail-body signals">
    <div className="readout"><strong>Execution health</strong>
    <b className={!count?'muted':data.slow||data.over_budget||unreliable?'amber':'green'}>{!count?'Insufficient data':data.slow||data.over_budget||unreliable?'Review thresholds':'Within thresholds'}</b>
    <span>P50 {data.p50===null?'—':elapsed(data.p50)}</span><span>P95 {data.p95===null?'—':elapsed(data.p95)}</span></div>
    <p>{data.slow} spans ≥ 2 s · {!data.inference&&data.over_budget+' spans ≥ $0.12 estimated · '} Failure alert ≥ 5% over 10+ completed spans ({count<10?'insufficient data':(100*m.failed/count).toFixed(1)+'%'})</p>
    {unreliable&&<a href="#incidents">Review repeated failures →</a>}
    {!!data.slow&&<a href={slowest?'#traces/'+encodeURIComponent(slowest.trace_id):'#traces'}>Inspect slow spans and handoff times →</a>}
    {!!costly?.cost&&<p>{costly.id} leads estimated spend at {money(costly.cost,5)} ({(100*costly.cost/m.cost).toFixed(1)}%). Check repeated inputs before trimming context.</p>}
  </section>
}
