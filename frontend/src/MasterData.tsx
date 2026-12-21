import {useEffect,useState} from 'react'
import type {FormEvent} from 'react'
import {Plus,Search,X} from 'lucide-react'
import {api,type Branch} from './api'
type Department={id:string;name:string;code:string;active:boolean}
type Doctor={id:string;full_name:string;registration_number:string;specialty:string;department:string;department_name:string;active:boolean}
type RecordItem=Department|Doctor
const sampleDepartments:Department[]=[{id:'demo-gen',name:'General Medicine',code:'GEN',active:true},{id:'demo-card',name:'Cardiology',code:'CARD',active:true},{id:'demo-ortho',name:'Orthopaedics',code:'ORTH',active:true}]
const sampleDoctors:Doctor[]=[{id:'demo-a',full_name:'Demo Doctor A',registration_number:'DEMO-001',specialty:'General Medicine',department:'demo-gen',department_name:'General Medicine',active:true},{id:'demo-b',full_name:'Demo Doctor B',registration_number:'DEMO-002',specialty:'Cardiology',department:'demo-card',department_name:'Cardiology',active:true}]
export function BranchDirectory({demo,branches}:{demo:boolean;branches:Branch[]}){
 const rows=demo?[{id:'demo-east',hospital:'Demo Hospital',name:'Main Branch',city:'Bengaluru'},{id:'demo-west',hospital:'Demo Hospital',name:'West Branch',city:'Bengaluru'}]:branches
 return <><div className="page-head"><div><h1>Hospitals &amp; branches</h1><p>Facilities available in your workspace. {demo?'Synthetic examples.':'Manage facilities in Django admin.'}</p></div></div><article className="card list-card"><div className="card-head"><h2>Branch directory</h2></div><div className="table-wrap"><table><thead><tr><th>Hospital</th><th>Branch</th><th>City</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td>{r.hospital}</td><td>{r.name}</td><td>{r.city||'—'}</td></tr>)}</tbody></table>{rows.length===0&&<p className="empty">No authorized branches.</p>}</div></article></>
}
export default function MasterData({kind,demo,branch}:{kind:'departments'|'practitioners';demo:boolean;branch:string}){
 const doctors=kind==='practitioners',title=doctors?'Doctors':'Departments'
 const [departments,setDepartments]=useState<Department[]>([]),[practitioners,setPractitioners]=useState<Doctor[]>([]),[search,setSearch]=useState(''),[error,setError]=useState(''),[loading,setLoading]=useState(false)
 const [editing,setEditing]=useState<RecordItem|null>(null),[open,setOpen]=useState(false),[name,setName]=useState(''),[code,setCode]=useState(''),[specialty,setSpecialty]=useState(''),[department,setDepartment]=useState(''),[active,setActive]=useState(true)
 useEffect(()=>{
  let cancelled=false
  setError('');setOpen(false);setSearch('');setDepartments([]);setPractitioners([])
  if(demo){setDepartments(sampleDepartments);setPractitioners(sampleDoctors);return}
  if(!branch)return
  setLoading(true)
  Promise.all([api<Department[]>('departments/?branch='+branch),doctors?api<Doctor[]>('practitioners/?branch='+branch):Promise.resolve([])]).then(([d,p])=>{if(!cancelled){setDepartments(d);setPractitioners(p)}}).catch(e=>{if(!cancelled)setError(e.message)}).finally(()=>{if(!cancelled)setLoading(false)})
  return ()=>{cancelled=true}
 },[demo,branch,kind])
 function begin(item?:RecordItem){
  setEditing(item||null);setName(item?('full_name'in item?item.full_name:item.name):'');setCode(item?('registration_number'in item?item.registration_number:item.code):'');setSpecialty(item&&'specialty'in item?item.specialty:'');setDepartment(item&&'department'in item?item.department:departments[0]?.id||'');setActive(item?.active??true);setError('');setOpen(true)
 }
 async function save(e:FormEvent){
  e.preventDefault();setLoading(true);setError('')
  try{
   if(doctors&&!department)throw new Error('Create a department first.')
   const payload=doctors?{full_name:name.trim(),registration_number:code.trim(),specialty:specialty.trim(),department,active}:{name:name.trim(),code:code.trim().toUpperCase(),active}
   if(!name.trim()||!code.trim())throw new Error('Name and identifier are required.')
   if(demo){
    const id=editing?.id||crypto.randomUUID()
    if(doctors){
     if(practitioners.some(x=>x.department===department&&x.registration_number===code.trim()&&x.id!==id))throw new Error('Duplicate registration number.')
     const row={...payload,id,department_name:departments.find(d=>d.id===department)?.name||''} as Doctor
     setPractitioners(old=>editing?old.map(x=>x.id===id?row:x):[...old,row])
    }else{
     if(departments.some(x=>x.code===code.trim().toUpperCase()&&x.id!==id))throw new Error('Duplicate department code.')
     const row={...payload,id} as Department
     setDepartments(old=>editing?old.map(x=>x.id===id?row:x):[...old,row])
    }
   }else{
    const saved=await api<RecordItem>(kind+'/'+(editing?editing.id+'/':'')+'?branch='+branch,{method:editing?'PATCH':'POST',body:JSON.stringify(payload)})
    if(doctors)setPractitioners(old=>editing?old.map(x=>x.id===saved.id?saved as Doctor:x):[...old,saved as Doctor])
    else setDepartments(old=>editing?old.map(x=>x.id===saved.id?saved as Department:x):[...old,saved as Department])
   }
   setOpen(false)
  }catch(e){setError((e as Error).message)}finally{setLoading(false)}
 }
 const rows:RecordItem[]=doctors?practitioners:departments
 const visible=rows.filter(x=>Object.values(x).join(' ').toLowerCase().includes(search.toLowerCase()))
 return <><div className="page-head"><div><h1>{title}</h1><p>{doctors?'Maintain practitioner records and department assignments.':'Organize clinical and operational departments.'}</p></div><button className="primary-btn" disabled={loading||(!demo&&!branch)||(doctors&&!departments.length)} onClick={()=>begin()}><Plus size={18}/> {doctors?'Add doctor':'Add department'}</button></div>
 {!open&&error&&<div className="error" role="alert">{error}</div>}
 {doctors&&!departments.length&&!loading&&<div className="demo-banner">Create a department before adding a doctor.</div>}
 <article className="card list-card"><div className="card-head"><h2>{title} directory</h2><div className="search"><Search size={17}/><input aria-label={'Search '+title} placeholder={'Search '+title.toLowerCase()} value={search} onChange={e=>setSearch(e.target.value)}/></div></div><div className="table-wrap"><table><thead><tr><th>Name</th><th>{doctors?'Registration':'Code'}</th>{doctors&&<><th>Department</th><th>Specialty</th></>}<th>Status</th><th>Action</th></tr></thead><tbody>{visible.map(x=><tr key={x.id}><td>{'full_name'in x?x.full_name:x.name}</td><td>{'registration_number'in x?x.registration_number:x.code}</td>{'department'in x&&<><td>{x.department_name}</td><td>{x.specialty||'—'}</td></>}<td><span className={'status '+(!x.active?'waiting':'')}>{x.active?'Active':'Inactive'}</span></td><td><button className="text-btn" onClick={()=>begin(x)}>Edit</button></td></tr>)}</tbody></table>{visible.length===0&&<p className="empty">{loading?'Loading…':'No matching records.'}</p>}</div></article>
 {open&&<div className="modal-bg" onClick={()=>{if(!loading)setOpen(false)}}><section className="modal card" role="dialog" aria-modal="true" aria-label={editing?'Edit record':'Create record'} onClick={e=>e.stopPropagation()}><div className="card-head"><h2>{editing?'Edit':'Add'} {doctors?'doctor':'department'}</h2><button className="icon-btn" aria-label="Close" disabled={loading} onClick={()=>setOpen(false)}><X size={20}/></button></div>{error&&<div className="error">{error}</div>}<form onSubmit={save}>{demo&&<p>Use fictional information only. Demo changes reset when you leave the module.</p>}<label>Name<input required maxLength={doctors?160:120} value={name} onChange={e=>setName(e.target.value)}/></label><label>{doctors?'Registration number':'Department code'}<input required maxLength={doctors?80:20} value={code} onChange={e=>setCode(e.target.value)}/></label>{doctors&&<><label>Department<select value={department} required onChange={e=>setDepartment(e.target.value)}>{departments.map(d=><option key={d.id} value={d.id}>{d.name}{d.active?'':' (inactive)'}</option>)}</select></label><label>Specialty<input maxLength={120} value={specialty} onChange={e=>setSpecialty(e.target.value)}/></label></>}<label>Status<select value={active?'yes':'no'} onChange={e=>setActive(e.target.value==='yes')}><option value="yes">Active</option><option value="no">Inactive</option></select></label><button className="primary-btn" disabled={loading}>{loading?'Saving…':'Save record'}</button></form></section></div>}
 </>
}
