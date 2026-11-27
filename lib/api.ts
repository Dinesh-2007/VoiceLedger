export const API_BASE = (process.env.EXPO_PUBLIC_API_URL || (typeof window !== 'undefined' ? `${window.location.protocol}//${window.location.hostname}:8000/api` : 'http://localhost:8000/api')).replace(/\/$/,'');
export async function api<T=any>(path:string, init:RequestInit={}):Promise<T> {
  const response=await fetch(`${API_BASE}${path}`,{...init,headers:{'Content-Type':'application/json',...(init.headers||{})}});
  const data=await response.json().catch(()=>({detail:'The server returned an unreadable response'}));
  if(!response.ok) throw new Error(data.detail||'Request failed');
  return data as T;
}
export const post=(path:string,body:unknown)=>api(path,{method:'POST',body:JSON.stringify(body)});
export const put=(path:string,body:unknown)=>api(path,{method:'PUT',body:JSON.stringify(body)});
export const formatINR=(value:number)=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(value||0);
export async function transcribeAudio(uri:string):Promise<string>{
  const body=new FormData();
  if(typeof window!=='undefined') {
    const blob=await (await fetch(uri)).blob();
    body.append('audio',blob,'recording.webm');
  } else {
    (body.append as any)('audio',{uri,name:'recording.m4a',type:'audio/m4a'});
  }
  const response=await fetch(`${API_BASE}/voice/transcribe`,{method:'POST',body});
  const data=await response.json().catch(()=>({detail:'Speech recognition returned an unreadable response'}));
  if(!response.ok) throw new Error(data.detail||'Speech recognition failed');
  return data.text||'';
}
