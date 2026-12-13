// The deployment selects one managed provider. Keep V6's "local" wire identifier.
export let gemini=false
export let hosted=false

export async function loadProvider(){
  if(location.protocol==='file:')return // standalone browser regression fixture
  const response=await fetch('/api/runtime',{cache:'no-store'})
  if(!response.ok)throw new Error('Provider settings unavailable')
  const data=await response.json()
  if(!['gemini','ollama'].includes(data.provider))throw new Error('Unknown inference provider')
  gemini=data.provider==='gemini'
  hosted=data.hosted===true
}

export function publicDemo(){return hosted && location.pathname!=='/console'}

export function judgeMode(){return hosted && location.pathname==='/judge/'}
