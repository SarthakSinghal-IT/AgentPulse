import {publicDemo} from './provider'
import {gemini} from './provider'
import {useState} from 'react'
import {Brand,ThemeButton} from './navigation'
import {Icon} from './ui'
import {roleIcons} from './Workspace'
import {title} from './model'

const stages=['Failure','Full restart','Selective recovery']
const roles=Object.keys(roleIcons)
const descriptions=[
  'Interpret the task and set the objective.',
  'Extract evidence from supplied context.',
  'Turn requirements into an ordered plan.',
  'Propose an implementation from the plan.',
  'Check the proposal against requirements.',
  'Consolidate the approved work into a report.'
]
export function Landing({dark,toggle,demo}:{dark:boolean;toggle:()=>void;demo:()=>void}){
  const [step,choose]=useState(2)
  const [index,select]=useState(3)
  const jump=(id:string)=>document.getElementById(id)?.scrollIntoView()
  return <div className="site">
    <header><Brand/><nav><button onClick={()=>jump('method')}>How it works</button><button onClick={()=>jump('developers')}>Developers</button>{publicDemo()?<a href="/console#overview">Operator sign-in</a>:<a href="/docs">API docs ↗</a>}</nav>
      <div className="actions"><ThemeButton dark={dark} toggle={toggle}/><a className="control" href="#overview">Open console <Icon name="arrow" size={15}/></a></div>
    </header>
    <main>
      <section className="hero">
        <div className="eyebrow"><span className="mark-bars">▰▰▰</span> {publicDemo()?'Interactive simulation':gemini?'Gemini cloud workflows':'Local-first agent infrastructure'}</div>
        <h1>When AI agents fail,<br/>don’t <em>start over.</em></h1>
        <p>AgentPulse helps developers observe, investigate and selectively recover multi-agent AI workflows with real execution evidence.</p>
        <div className="actions"><a href="#overview" className="primary">Launch AgentPulse <Icon name="arrow"/></a>
          <button className="control" onClick={demo}><Icon name="play" size={16}/>Explore the demo</button></div>
      </section>
      <section className="product-sample" aria-label="Interactive recovery illustration">
        <div className="sample-top"><div><Icon name="network"/><b>Execution path</b><small>Interactive example</small></div>
          <div className="tabs">{stages.map((stage,i)=><button key={stage} aria-pressed={step===i} onClick={()=>choose(i)}>{stage}</button>)}</div>
        </div>
        <div key={step} className={"sample-graph phase-"+step}>
          {roles.map((role,i)=>{
            const state=step===2&&i<3?'Reused':step===1?'Run again':step===2?'Re-execute':i===3?'Failed':i>3?'Blocked':'Succeeded'
            return <button key={role} aria-pressed={index===i} onClick={()=>select(i)} className={'sample-node '+state.toLowerCase()}>
              <Icon name={roleIcons[role]} size={20}/><b>{title(role)}</b><small>{state}</small>
            </button>
          })}
        </div>
        <div className="sample-caption"><div><b>{title(roles[index])}</b>　{descriptions[index]}</div><span>{['Coding stops the chain','Six steps run again','3 of 6 calls avoided · earlier outputs reused'][step]}</span></div>
      </section>
      <section className="marketing" id="method">
        <div className="eyebrow">How it works</div><h2>Follow the work.<br/>Keep what’s useful.</h2>
        {[
          ['01','Observe every handoff','See which agent is working, what it received and how much time and token usage each step reported.'],
          ['02','Investigate the break','Open the failed span from an incident. Read the recorded error alongside its dependencies, inputs and output.'],
          ['03','Resume from the failure','Selectively retry the failed step. Earlier successful outputs come from SQLite, with a link to each source trace.'],
          ['04','Check the recovery','Recovery Intelligence separates attempt duration, operator wait and output completeness. Compare against a matching recorded full run when one exists.']
        ].map(([n,h,p])=><div key={n}><small>{n}</small><h3>{h}</h3><p>{p}</p></div>)}
      </section>
      <section id="developers" className="developer">
        <div><div className="eyebrow">For developers</div><h2>{gemini?'Run with Google Gemini.':'Run on your machine.'}</h2>
          <p>{gemini?'Six agents use Google Gemini sequentially. Only submit non-sensitive tasks.':'Six roles share a single local Qwen model through Ollama.'} FastAPI commits spans to SQLite and delivers live events to React over WebSocket.</p>
          <p>Already have agents? Send external telemetry through the Python SDK and inspect the traces in their own environment.</p>
          <a href="#integrations" className="link">View integrations →</a>
        </div>
        {gemini?<pre>Cloud AI · Gemini{'\n'}Choose Cloud AI → Agent Network → New workflow{'\n'}Export reports before the instance restarts.</pre>:<pre><span># From the AgentPulse repository</span>{'\n'}ollama pull qwen3:4b{'\n'}sh scripts/start.sh{'\n\n'}<span># In a second terminal</span>{'\n'}python3 -m scripts.send_telemetry</pre>}
      </section>
    </main>
    <footer><Brand/><a href="#overview">Launch AgentPulse ↗</a></footer>
  </div>
}
