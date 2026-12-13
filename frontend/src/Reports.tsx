import {Fragment} from 'react'
import type {Trace} from './model'

export function download(name:string,type:string,content:string){
  const link=document.createElement('a')
  const url=URL.createObjectURL(new Blob([content],{type:type+';charset=utf-8'}))
  link.href=url
  link.download=name
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}

export function reportText(trace:Trace,text:string){
  const last=trace.spans.at(-1)!
  return [trace.workflow?.scenario==='gemini'?'# AgentPulse · Google Gemini cloud report':'# AgentPulse · Local AI report','','Generated output · task fulfillment unvalidated','', 'Workflow: '+last.workflow_id,'Trace: '+last.trace_id,
    'Started: '+trace.spans[0].start_at,'Completed: '+last.end_at,'','---','',text,''].join('\n')
}

export function TraceExport({trace}:{trace:Trace}){
  const id=trace.spans[0]?.trace_id||trace.events[0]?.trace_id
  return <button className="control" onClick={()=>download('trace-'+id+'.json','application/json',JSON.stringify(trace,null,2))}>Export JSON</button>
}

// A deliberately small Markdown subset. Model text never becomes HTML or a remote URL.
function inline(text:string){
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((v,i)=>i%2?
    v.startsWith('**')?<strong key={i}>{v.slice(2,-2)}</strong>:<code key={i}>{v.slice(1,-1)}</code>:v)
}
export function Markdown({text}:{text:string}){
  const lines=text.replaceAll('\r','').split('\n')
  const blocks=[]
  for(let i=0;i<lines.length;){
    const key=i
    const line=lines[i++]
    const heading=line.match(/^#{1,6}\s+(.+)/)
    const list=line.match(/^\s*([-*+]|\d+\.)\s+(.+)/)
    if(line.startsWith('```')){
      const code=[]
      while(i<lines.length&&!lines[i].startsWith('```'))code.push(lines[i++])
      i++
      blocks.push(<pre key={key}><code>{code.join('\n')}</code></pre>)
    }else if(heading)blocks.push(<h3 key={key}>{inline(heading[1])}</h3>)
    else if(list){
      const ordered=/\d/.test(list[1])
      const tag=ordered?/^\s*\d+\.\s+/:/^\s*[-*+]\s+/
      const items=[list[2]]
      while(i<lines.length&&tag.test(lines[i]))items.push(lines[i++].replace(tag,''))
      const List=ordered?'ol':'ul'
      blocks.push(<List key={key}>{items.map((v,n)=><li key={n}>{inline(v)}</li>)}</List>)
    }else if(line.trim())blocks.push(<Fragment key={key}><p>{inline(line)}</p></Fragment>)
  }
  return <article className="markdown">{blocks}</article>
}
