import {Icon} from './ui'
export const sections=[
  ['Understand','overview','agents','analytics'],
  ['Execute','workflows','network'],
  ['Investigate','traces','incidents','replay'],
  ['Recover','recovery'],
  ['Assist','copilot'],
  ['Configure','settings','integrations']
]
export const pages=[
  ['overview','Overview','Overview',''],
  ['agents','Agents','Agents','Inspect execution reliability and resource use by role.'],
  ['analytics','Analytics','Analytics','Latency, volume and usage across completed spans.'],
  ['workflows','Workflows','Workflows','Run history and linked execution attempts.'],
  ['network','Agent Network','Agent Network',''],
  ['traces','Traces','Trace Explorer',''],
  ['incidents','Incidents','Incidents','Investigate failures and budget warnings across the latest 200 records.'],
  ['replay','Execution Replay','Execution Replay','Step through recorded events without running the model.'],
  ['recovery','Recovery Intelligence','Recovery Intelligence','Follow each retry from the original failure to its outcome.'],
  ['copilot','AI Copilot','AI Copilot',''],
  ['settings','Settings','Settings','Local workspace preferences and runtime information.'],
  ['integrations','Integrations','Integrations','Connect a local model or send events from another application.'],
  ['home','AgentPulse','AgentPulse','']
]
export function Brand(){
  return <a href="#home" className="wordmark" aria-label="AgentPulse home">
    <svg width="31" height="30" viewBox="0 0 32 30" aria-hidden="true" fill="none" stroke="var(--brand)" strokeWidth="4.2" strokeLinejoin="round">
      <path d="M0 20H6L13 4L18 16"/><path d="M12 15L17 26L24 10H32"/>
    </svg><span>AgentPulse</span>
  </a>
}
export function ThemeButton({dark,toggle}:{dark:boolean;toggle:()=>void}){
  const label=dark?'Use light theme':'Use dark theme'
  return <button aria-label={label} title={label} className="icon-button" onClick={toggle}><Icon name={dark?'sun':'moon'}/></button>
}
