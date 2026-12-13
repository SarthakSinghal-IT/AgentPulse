import {useState,useEffect} from 'react'
export function useClock(active:boolean){
  const [now,set]=useState(Date.now)
  useEffect(()=>{
    if(!active)return
    set(Date.now())
    const timer=setInterval(()=>set(Date.now()),100)
    return ()=>clearInterval(timer)
  },[active])
  return active?now:Date.now()
}
