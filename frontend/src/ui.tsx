import { useId, useState, type ReactNode } from 'react'
import { fullTime,number,compact, money, time, type Bucket, type Status } from './model'

const paths: Record<string, string> = {
  moon:'M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z',
  sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  agents:'M4 8h16v12H4zM12 8V4m-2 0h4M8 13v2m8-2v2M2 12v4m20-4v4',
  workflows:'M4 4h6v6H4zM14 14h6v6h-6zM10 7h6a2 2 0 0 1 2 2v5',
  integrations:'M8 4v5m8-5v5M5 9h14v2a7 7 0 0 1-14 0zM12 18v4',
  expand:'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
  pulse:'M2 12h4l3-7 5 14 3-7h5', overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  network:'M12 7v5m-7 5v-5h14v5M9 3h6v4H9zM2 17h6v4H2zM16 17h6v4h-6z',
  traces:'M3 5h10M7 12h11m-7 7h10', analytics:'M3 3v18h18M8 16v-5m5 5V8m5 8V4',
  incidents:'M12 8v4m0 4h.01M10.5 4 2.8 18a1 1 0 0 0 1 1.5h16.4a1 1 0 0 0 1-1.5L13.5 4a1.7 1.7 0 0 0-3 0z',
  replay:'M4 11a8 8 0 1 1 2 6m-2-2v-4h4m3-3 5 4-5 4z',
  copilot:'m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z',
  settings:'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM4 9l2-1 1-3 3-1 2 1 2-1 3 1 1 3 2 1v5l-2 1-1 3-3 1-2-1-2 1-3-1-1-3-2-1z',
  search:'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zm5-2 5 5',
  chevron:'m6 9 6 6 6-6', right:'m9 6 6 6-6 6', bell:'M5 17h14l-2-3V9A5 5 0 0 0 7 9v5zm5 4h4',
  panel:'M3 4h18v16H3zm6 0v16', play:'m8 5 12 7-12 7z', pause:'M9 5v14m6-14v14',
  bolt:'m13 2-9 12h7l-1 8 10-12h-7z', clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zm0-15v5l3 2',
  token:'m12 3 9 5v8l-9 5-9-5V8zm-9 5 9 5 9-5m-9 5v8', dollar:'M12 2v20m5-15H9a3 3 0 0 0 0 6h6a3 3 0 0 1 0 6H6',
  check:'m5 12 4 4L19 6', close:'m6 6 12 12M18 6 6 18', more:'M5 12h.1m6.9 0h.1m6.9 0h.1',
  arrow:'M4 12h15m-6-6 6 6-6 6', calendar:'M3 6h18v15H3zm0 5h18M8 3v5m8-5v5',
  layers:'m12 3 9 5-9 5-9-5zm-9 9 9 5 9-5m-18 4 9 5 9-5', globe:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zm-10-10h20M12 2c5 5 5 15 0 20-5-5-5-15 0-20z',
  recovery:'M20 11a8 8 0 1 1-3-5l3 3m0-6v6h-6m-6 3 3 3 5-5',
  refresh:'M20 7v5h-5M4 17v-5h5m-4-3a8 8 0 0 1 14-2m0 8a8 8 0 0 1-14 2',
  plus:'M12 5v14M5 12h14', minus:'M5 12h14', terminal:'m4 7 5 5-5 5m8 0h8',
}
export function Icon({name,size=18}:{name:string;size?:number}) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name] || paths.pulse}/></svg>
}
export function Dot({tone='green'}:{tone?:string}) {return <i aria-hidden="true" className={'dot '+tone}/>}
export function Badge({status}:{status:Status | string}) {
  const names:Record<string,string>={cancelled:'Cancelled',success:'Succeeded',incomplete:'Incomplete',blocked:'Blocked',reused:'Reused',recovering:'Recovering',failed:'Failed',running:'Running',idle:'Idle',warning:'Warning',critical:'Critical',open:'Open',acknowledged:'Acknowledged',resolved:'Resolved'}
  const colors:Record<string,string>={success:'green',incomplete:'amber',Incomplete:'amber',blocked:'red',reused:'cyan',recovering:'violet',failed:'red',running:'violet',warning:'amber',critical:'red',open:'amber',acknowledged:'violet',resolved:'green'}
  return <span className={'badge '+(colors[status]||'neutral')}><Dot tone={colors[status]||'neutral'}/>{names[status]||status}</span>
}
export function Panel({title,sub,action,children,className=''}:{title:string;sub?:string;action?:ReactNode;children:ReactNode;className?:string}) {
  return <section className={'panel '+className}><header className="panel-head"><div><h2>{title}</h2>{sub&&<p>{sub}</p>}</div>{action}</header>{children}</section>
}
export function Empty({children='No data in this range.'}:{children?:ReactNode}) {return <div className="empty">{children}</div>}
export function Range({value,onChange}:{value:number;onChange:(n:number)=>void}) {
  return <label className="control"><Icon name="calendar" size={15}/><select aria-label="Time range" value={value} onChange={event=>onChange(+event.target.value)}><option value={15}>Last 15 minutes</option><option value={60}>Last 60 minutes</option><option value={1440}>Last 24 hours</option><option value={10080}>Last 7 days</option></select><Icon name="chevron" size={13}/></label>
}
export function Chart({data,kind='activity'}:{data:Bucket[];kind?:'activity'|'cost'|'tokens'}) {
  const id=useId()
  const [index,setIndex]=useState<number|null>(null)
  if(!data.length || !data.some(bucket=>bucket.success||bucket.failed||bucket.cost||bucket.tokens)) return <Empty>No completed telemetry in this range.</Empty>
  const values=data.map(p=>kind==='activity'?p.success:kind==='cost'?p.cost:p.tokens)
  const raw=Math.max(...values,...(kind==='activity'?data.map(b=>b.failed):[]),kind==='cost'?.001:1)
  const max=kind==='activity'?Math.ceil(raw/4)*4:raw
  const interval=data.length>1?Date.parse(data[1].time)-Date.parse(data[0].time):0
  const boundary=(i:number)=>new Date(Date.parse(data[0].time)+interval*i).toISOString()
  const tick=(i:number)=>interval>=86400000/2?new Date(boundary(i)).toLocaleDateString([],{month:'short',day:'numeric'}):time(boundary(i))
  const x=(i:number)=>42+(i+.5)*646/data.length
  const y=(v:number)=>139-v*113/max
  const points=values.map((v,i)=>[x(i),y(v)])
  function smooth(list:number[][]) {
    return list.reduce((path,[px,py],i)=> {
      if(!i) return 'M'+px+','+py
      const [previousX,previousY]=list[i-1]
      const midpoint=(previousX+px)/2
      return path+' C'+midpoint+','+previousY+' '+midpoint+','+py+' '+px+','+py
    },'')
  }
  const line=smooth(points)
  const selected=index===null?null:data[index]
  return <div className="chart" tabIndex={0} aria-label={kind+' chart. Use arrow keys to inspect buckets'} onKeyDown={e=>{
    if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();setIndex(i=>Math.max(0,Math.min(data.length-1,(i??0)+(e.key==='ArrowRight'?1:-1))))}
  }} onMouseLeave={()=>setIndex(null)}>
    <svg viewBox="0 0 720 170" role="img" aria-label={kind+' over time'} preserveAspectRatio="none">
      <defs><linearGradient id={id} x2="0" y2="1"><stop stopColor="var(--brand)" stopOpacity=".16"/><stop offset="1" stopColor="var(--brand)" stopOpacity=".015"/></linearGradient></defs>
      {[0,1,2,3,4].map(n=><g key={n}><path d={'M42 '+y(max*n/4)+'H688'} className="gridline"/><text x="5" y={y(max*n/4)+4}>{kind==='cost'?money(max*n/4):compact(Math.round(max*n/4))}</text></g>)}
      <path d={line+' L'+x(data.length-1)+',139 H'+x(0)+' Z'} fill={'url(#'+id+')'}/><path d={line} fill="none" stroke="var(--brand)" strokeWidth="2.4" vectorEffect="non-scaling-stroke"/>
      {kind==='activity' && <path d={smooth(data.map((b,i)=>[x(i),y(b.failed)]))} fill="none" stroke="var(--red)" strokeWidth="1.5" vectorEffect="non-scaling-stroke"/>}
      {[0,2,4,6,8,10,12].map(i=><text key={i} x={x(i-.5)} y="162" textAnchor="middle">{tick(i)}</text>)}
      {data.map((p,i)=><g key={p.time}>

        <rect x={x(i-.5)} y="10" width={646/data.length} height="134" fill="transparent" onPointerEnter={()=>setIndex(i)} onClick={()=>setIndex(i)}/>
      </g>)}
      {index!==null&&<g pointerEvents="none"><path d={'M'+x(index)+' 20V139'} stroke="#71717a" strokeDasharray="3 4"/><circle cx={x(index)} cy={y(values[index])} r="4" fill="var(--brand)"/></g>}
    </svg>
    {selected&&<div className="chart-tip">{fullTime(selected.time)} – {fullTime(boundary(index!+1))} · {kind==='activity'?`${selected.success} succeeded / ${selected.failed} failed`:kind==='cost'?money(selected.cost,6):number(selected.tokens)+' tokens'}</div>}
  </div>
}

export function Copy({value,label}:{value:string;label:string}){
  const [state,set]=useState('')
  return <button type="button" className="link copy" onClick={async()=>{
    try{await navigator.clipboard.writeText(value);set('Copied')}catch{set('Clipboard unavailable')}
    window.setTimeout(()=>set(''),1800)
  }}>{state||'Copy '+label}</button>
}
