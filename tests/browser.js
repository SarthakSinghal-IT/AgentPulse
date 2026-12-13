// Runs only in the standalone regression page. Never contacts a running workspace.
sessionStorage.setItem('agentpulse-env','local')
localStorage.setItem('ap-theme','light')
location.hash='network/showcase'
let legacy=false
window.fetch=async (url,opts={})=>{
  if(url==='/api/copilot'){
    const q=JSON.parse(opts.body)
    check(q.minutes===10080&&q.environment==='local'&&!q.trace_id&&q.question==='What did selective recovery avoid?','Copilot scope')
    url+='/'+Number(q.use_model)
  }
  let result=data[url]
  if(legacy&&url.startsWith('/api/copilot'))result={...result,answer:'Insufficient evidence. Select a related workflow.',recovery:undefined}
  if(legacy&&url.startsWith('/api/recovery')){
    result=structuredClone(result)
    for(const k of ['complete_outputs','incomplete_outputs','comparable'])delete result[k]
    for(const r of result.items){delete r.states;delete r.executed}
  }
  return new Response(JSON.stringify(result??{}),{status:result?200:404,headers:{'X-AgentPulse-Version':legacy?'5.0':'6.0'}})
}
window.WebSocket=class {
  static OPEN=1
  readyState=1
  constructor(){setTimeout(()=>this.onopen?.(),10)}
  close(){}
}
const downloads=[]
const nativeClick=HTMLAnchorElement.prototype.click
HTMLAnchorElement.prototype.click=function(){
  downloads.push(this.download)
  if(location.search==='?native=1')nativeClick.call(this)
}
const settle=()=>new Promise(resolve=>setTimeout(resolve,300))
function check(ok,message){if(!ok)throw new Error(message)}
function single(){
  check(document.querySelectorAll('[data-topology]').length===1,'duplicate or missing topology')
}
const $=selector=>document.querySelector(selector)
async function change(label,value){
  const select=$('[aria-label="'+label+'"]')
  select.value=value
  select.dispatchEvent(new Event('change',{bubbles:true}))
  await settle()
}
async function visit(route){
  location.hash=route
  await settle()
  check(document.body.scrollWidth<=innerWidth+1,'overflow '+route)
}
async function ask(){
  const button=[...document.querySelectorAll('.suggestions button')].find(b=>b.textContent.includes('selective recovery'))
  if(button)button.click()
  else{
    const field=$('.chat-form input')
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(field,'What did selective recovery avoid?')
    field.dispatchEvent(new Event('input',{bubbles:true}))
    await settle()
    $('.chat-form button').click()
  }
  await settle()
  check([...document.querySelectorAll('.answer')].at(-1).textContent.includes('7 upstream calls avoided'),'seven day recovery')
  check(document.querySelectorAll('.evidence a[href^="#traces"]').length>=2,'retry references')
}
async function test(){
  await settle()
  single()
  const runs=data['/api/dashboard?environment=local&minutes=60'].workflows
  for(const index of [1,2,0]){
    document.querySelector('details.cluster').open=true
    document.querySelectorAll('details.cluster button')[index].click()
    await settle()
    single()
    check(!document.querySelector('.packet,.flow-node.recovering,.flow-node.running'),'terminal animation')
    if(index===1)check(document.querySelectorAll('.flow-node.blocked').length===2,'downstream failure')
    if(innerWidth>=1200)check($('.timeline').getBoundingClientRect().bottom<=innerHeight,'Showcase below fold')
    check(document.querySelector('.timeline a').hash.endsWith(runs[index].trace_id),'stale timeline')
  }
  check(!document.body.innerText.includes('Recovering'),'stale recovery')
  for(const name of ['JSON','Markdown','CSV']){
    const button=[...document.querySelectorAll('button')].find(b=>b.textContent==='Export '+name)
    check(button,'missing '+name)
    button.click()
  }
  check(['.json','.md','.csv'].every(ext=>downloads.some(f=>f.endsWith(ext))),'exports')
  location.hash='replay/'+runs[0].trace_id
  await settle()
  document.querySelector('.markers button:last-child').click()
  document.querySelector('[aria-label="Use dark theme"]').click()
  await settle()
  single()
  check(document.documentElement.dataset.theme==='dark','theme')
  check(document.querySelectorAll('.flow-node.reused').length===3,'replay reused')
  check(document.querySelectorAll('.flow-node.success').length===3,'replay finished agents')
  const before=$('.playback .mono').textContent
  ;[...document.querySelectorAll('.playback button')].find(b=>b.textContent.includes('Previous event')).click()
  await settle()
  check(before!==$('.playback .mono').textContent,'previous event')
  await visit('recovery')
  check($('.recovery-kpis').textContent.includes('Comparable runs')||document.body.innerText.includes('Comparable runs · 0'),'zero field')
  check(document.querySelectorAll('.path-row .success').length===3,'retry re-executions')
  await visit('incidents/'+runs[1].trace_id)
  check($('.case-detail').textContent.includes('View recovery')&&!$('.case-detail').textContent.includes('Selective retry'),'resolved action')
  await visit('traces/'+runs[0].trace_id)
  const s=data['/api/traces/'+runs[0].trace_id+'?environment=local'].spans[0]
  check($('.span button').innerText.includes(s.duration_ms+' ms'),'waterfall duration')
  check($('.trace-results').textContent.includes(s.duration_ms+' ms'),'table duration')
  check(document.querySelectorAll('.payload-tabs button').length===4,'span tabs')
  await change('Environment','external')
  await visit('copilot')
  await change('Environment','local')
  await change('Time range','10080')
  await ask()
  $('.model-choice input').click()
  await ask()
  check([...document.querySelectorAll('.evidence')].at(-1).textContent.includes('evidence selection'),'assisted mode')
  legacy=true
  await ask()
  await visit('recovery')
  check($('.recovery-kpis').textContent.includes('1 / 2'),'historical incomplete')
  check(!document.body.innerText.includes('Skipped')&&document.querySelectorAll('.path-row .success').length===5,'legacy span recovery')
  check(document.body.innerText.includes('Comparable runs · 0'),'missing field reconstruction')
  data['/api/recovery?environment=local&minutes=10080']=data.legacy_only
  await visit('workflows')
  await visit('recovery')
  check($('.recovery-kpis').textContent.includes('0 / 1'),'zero numerator')
}
window.addEventListener('load',()=>test().then(()=>document.title='PASS').catch(e=>document.title='FAIL '+e.message))
