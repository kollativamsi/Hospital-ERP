export type Branch = {id:string; name:string; city:string; hospital:string}
export type Patient = {id:string; full_name:string; uhid:string; phone:string; created_at:string}
export type Summary = {registered_patients:number; appointments:number|null; occupied_beds:number|null; total_beds:number; revenue:number|null}
export async function api<T>(path:string, options:RequestInit={}):Promise<T>{
  const csrf = document.cookie.split('; ').find(x=>x.startsWith('csrftoken='))?.split('=')[1] || ''
  const res = await fetch('/api/v1/'+path,{...options,credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':decodeURIComponent(csrf),...options.headers}})
  if (!res.ok) {
    if (res.status===400) {
      const body=await res.json().catch(()=>null)
      const messages=body&&typeof body==='object'?Object.values(body).flat().filter((v):v is string=>typeof v==='string'):[]
      throw new Error(messages.join(' ').slice(0,300)||'Invalid input. Please review the form.')
    }
    throw new Error(res.status===403?'Access denied or session expired.':res.status===401?'Incorrect credentials.':'Request failed ('+res.status+').')
  }
  return res.json()
}
