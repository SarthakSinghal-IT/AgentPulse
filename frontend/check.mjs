import {json} from 'node:stream/consumers'
import {createServer} from 'vite'
import {createElement as h} from 'react'
import {renderToStaticMarkup as render} from 'react-dom/server'
import assert from 'node:assert/strict'

const server=await createServer({server:{ws:false,middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true}})
try {
  const load=name=>server.ssrLoadModule('/src/'+name)
  const {Network}=await load('Network.tsx')
  const {Run}=await load('Run.tsx')
  const {Incidents}=await load('Operations.tsx')
  const {timing,ancestors,currentGraph,displayState,streamMatches}=await load('evidence.ts')
  assert.equal(currentGraph(undefined,'old','new',true),'new')
  assert.equal(currentGraph(undefined,'old','new',true,'chosen'),'chosen')
  assert.equal(currentGraph('active','old','new',true,'chosen'),'active')
  assert.equal(streamMatches('local','demo'),false)
  assert.equal(streamMatches('local','local'),true)
  assert.equal(displayState('coding','running',false,false,'coding',true),'running')
  assert.equal(displayState('coding','success',false,false,'coding',true),'success')
  if(process.argv.includes('--live')){
    for(const {stage,trace,data} of await json(process.stdin)){
      const agents=data.agents.map(a=>({...a,status:trace.spans.find(s=>s.agent_id===a.id)?.status||'idle'}))
      const network=render(h(Network,{agents,...trace,demo:true}))
      assert.equal((network.match(/data-topology=/g)||[]).length,1)
      const readout=render(h(Run,{trace,data,demo:true}))
      if(stage==='running')assert.match(network,/animateMotion/)
      if(stage==='failed'){
        assert.match(network,/Blocked/)
        assert.match(readout,/Diagnose/)
        assert.equal(trace.incidents[0].category,'invalid_output')
      }
      if(stage==='retry')assert.match(network,/Recovering/)
      if(stage==='success'){
        assert.match(readout,/Recovered/)
        assert.doesNotMatch(network,/animateMotion|Recovering/)
        assert.equal(trace.spans.length,5)
      }
      console.log('Stream snapshot passed',stage)
    }
  }
  const agents=['planning','coding','verification'].map(id=>({id,name:id,status:'idle'}))
  const spans=agents.slice(0,2).map(({id},i)=>({span_id:id,agent_id:id,start_at:new Date(i*1000).toISOString(),end_at:i?undefined:new Date(900).toISOString(),parent_span_id:i?'planning':null,status:i?'running':'success',duration_ms:900,input_tokens:10,output_tokens:5,estimated_cost:.03}))
  assert.equal(timing(spans[1],1250),250)
  assert.deepEqual(ancestors(spans[1],new Map(spans.map(s=>[s.span_id,s]))),[spans[0]])
  const graph=()=>render(h(Network,{agents,spans,demo:true,playhead:1250}))
  agents[1].status='running'
  assert.match(graph(),/animateMotion/)
  spans[1].status=agents[1].status='failed'
  spans[1].end_at=new Date(1900).toISOString()
  assert.doesNotMatch(graph(),/animateMotion/)
  assert.match(graph(),/Blocked/)
  const incidents=[1,2].map(id=>({id,category:'timeout',agent_id:'coding',status:'open',severity:'critical',timestamp:new Date(id).toISOString()}))
  assert.match(render(h(Incidents,{incidents,agents})),/Timeout × 2/)
  const trace={spans,workflow:{label:'Run',status:'failed'},events:[]}
  const run=()=>render(h(Run,{trace,data:{agents,incidents},demo:true}))
  assert.match(run(),/Diagnose/)
  assert.match(run(),/30 tokens/)
  trace.workflow.status=spans[1].status='success'
  trace.events.push({event_type:'retry',agent_id:'planning'})
  assert.match(run(),/Recovered/)
  const {Result,LocalAnalytics}=await load('Local.tsx')
  trace.workflow.environment='local'
  trace.events=[{event_type:'retry',agent_id:'coding',metadata:{avoided:1,reused:{planning:'original'}}}]
  assert.match(run(),/1 upstream calls avoided/)
  assert.doesNotMatch(run(),/ est\./)
  const final={...spans[1],agent_id:'reporting',output:JSON.stringify({text:'<pre>test</pre>'})}
  assert.match(render(h(Result,{trace:{spans:[final]}})),/&lt;pre&gt;test/)
  assert.match(render(h(Network,{local:true,demo:true,agents,spans,events:trace.events})),/Reused/)
  assert.match(render(h(LocalAnalytics,{data:{inference:{prompt:20,generated:10,timed:2,duration:1000,speed:5},
    p50:500,p95:500,metrics:{tokens:30},by_agent:[],by_workflow:[],series:[]}})),/Hardware and electricity/)
  const {Markdown,reportText,TraceExport}=await load('Reports.tsx')
  const {Comparison,csv}=await load('Recovery.tsx')
  const {Composer}=await load('Local.tsx')
  const dialog=render(h(Composer,{health:{model:'qwen3:4b',status:'ready'}}))
  for(const label of ['No failure','Coding','Reporting','Timeout','Execution error'])assert.ok(dialog.includes(label))
  assert.match(render(h(Markdown,{text:'# Plan\n- **ship**\n<script>alert(1)</script>'})),/<h3>Plan<\/h3><ul><li><strong>ship<\/strong><\/li><\/ul><p>&lt;script&gt;/)
  const report={...trace,spans:[{...final,trace_id:'new',workflow_id:'workflow',inference:{stop_reason:'stop'}}]}
  assert.match(reportText(report,'demo'),/Workflow: workflow[\s\S]*Trace: new[\s\S]*Completed: 1970/)
  assert.match(render(h(TraceExport,{trace:report})),/Export JSON/)
  assert.match(render(h(Result,{trace:report})),/Export Markdown/)
  report.spans[0].inference.stop_reason='length'
  const incomplete=render(h(Result,{trace:report}))
  assert.match(incomplete,/Incomplete output/)
  assert.doesNotMatch(incomplete,/Export Markdown|Final generated result/)
  const original={id:'a',started:'2026-01-01',ended:'2026-01-01',duration_ms:10,status:'failed',tokens:12}
  const retry={...original,id:'b',status:'success'}
  const row={agent:'coding',original,failed:original,retry,chain:[original,retry],model:'qwen',avoided:1,reused:{planning:'a'},tokens:24}
  assert.match(render(h(Comparison,{row})),/No matching complete/)
  assert.match(csv([row],'local'),/2026-01-01.*planning=a/)
  assert.match(render(h(Network,{agents,spans,events:trace.events,demo:true,local:true})),/flow-node reused/)
  console.log('Fault controls, Markdown, incomplete warnings, exports and comparison checks passed')
  console.log('Local output escaping, reuse, recovery and inference readouts passed')
  console.log('Timing, hierarchy, packets, failure, grouping and showcase readout passed')
  const provider=await load('provider.ts')
  globalThis.location={protocol:'https:'}
  globalThis.fetch=async()=>({ok:true,json:async()=>({provider:'gemini',hosted:true})})
  await provider.loadProvider()
  assert.equal(provider.hosted,true)
  const cloud=render(h(Composer,{health:{model:'gemini-3.1-flash-lite',status:'ready'}}))
  assert.match(cloud,/Run on Gemini/)
  assert.match(cloud,/Google receives/)
  assert.doesNotMatch(cloud,/Run locally/)
  console.log('Hosted Gemini disclosure and launcher passed')
} finally { await server.close() }
