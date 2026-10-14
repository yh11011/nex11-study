import React,{useEffect,useRef,useState} from 'react';
import { CtfSeries } from './CtfSeries';
import {requestWithTimeout} from './request';
type Api=(path:string,init?:RequestInit)=>Promise<any>;
export type Item={id:string;title:string;subject:string;year:number;description:string;collection?:string;event?:string;mode?:string;runtime_status?:string;sandbox_guide?:string;rights:string;source_url:string;can_grade:boolean;series?:{id:string;title:string;description:string;order:number};difficulty?:{rank:number;label:string;basis:string;explanation:string};series_position?:number;readiness?:'ready'|'setup'|'blocked';readiness_label?:string;blockers?:string[];material_note?:string;verification?:string;assets:{index:number;name:string;visibility:string}[];progress?:{status:string;note:string;minutes:number;solved:number;revealed:number}};
export function Library({track,api,token}:{track:'gsat'|'ctf';api:Api;token:string}){
 const [items,setItems]=useState<Item[]>([]),[query,setQuery]=useState(''),[subject,setSubject]=useState(''),[selected,setSelected]=useState<Item|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(true);
 const requestVersion=useRef(0);
 async function reload(){
  const version=++requestVersion.current;
  setLoading(true);setError('');
  try{
   const rows=await requestWithTimeout(api,'/library?track='+track);
   if(version===requestVersion.current)setItems(rows);
  }catch(e){if(version===requestVersion.current)setError((e as Error).message)}
  finally{if(version===requestVersion.current)setLoading(false)}
 }
 useEffect(()=>{
  setSelected(null);setItems([]);setSubject('');setQuery('');void reload();
  return()=>{requestVersion.current++};
 },[track,token]);
 if(track==='ctf')return <CtfSeries items={items} error={error} loading={loading} reload={reload} renderDetail={(item,close)=><LibraryDetail key={item.id} item={item} api={api} token={token} close={close}/>}/>;
 const filtered=items.filter(i=>(!subject||i.subject===subject)&&`${i.title} ${i.year}`.includes(query));
 return <><div className="page-heading"><div><div className="eyebrow">GSAT · OFFICIAL PAPERS</div><h1>學測歷屆原卷</h1><p>111–115 學年度 · 官方完整 PDF · 整卷練習與自評</p></div></div>
 {loading&&<p role="status">正在載入教材清單…</p>}{error&&<div role="alert"><p>{error}</p><button className="secondary" disabled={loading} onClick={()=>void reload()}>重新載入清單</button></div>}
 <div className="library-filters"><input aria-label="搜尋題目或年度" placeholder="搜尋科目或年度" value={query} onChange={e=>setQuery(e.target.value)}/><select aria-label="分類" value={subject} onChange={e=>setSubject(e.target.value)}><option value="">所有科目</option>{[...new Set(items.map(i=>i.subject))].sort().map(s=><option key={s}>{s}</option>)}</select><span>{filtered.length} / {items.length} 份</span></div>
 {!loading&&!error&&!selected&&filtered.length===0&&<p>目前沒有符合條件的學測原卷。</p>}
 {selected?<LibraryDetail key={selected.id} item={selected} api={api} token={token} close={()=>{setSelected(null);void reload()}}/>:<div className="subject-grid">{filtered.map(i=><button className="subject-card" key={i.id} onClick={()=>setSelected(i)}><span className="subject-en">大考中心 · {i.year}</span><h3>{i.title}</h3><p>{i.subject}</p><div className="card-footer"><span>{i.assets.length} 個附件</span><span>開始 →</span></div></button>)}</div>}</>;
}

type ProgressWork={status:string;note:string;minutes:number};
const workValues=(progress?:Item['progress']|null):ProgressWork=>({status:progress?.status||'new',note:progress?.note||'',minutes:progress?.minutes||0});
const sameProgress=(a:ProgressWork,b:ProgressWork)=>a.status===b.status&&a.note===b.note&&a.minutes===b.minutes;

function LibraryDetail({item,api,token,close}:{item:Item;api:Api;token:string;close:()=>void}){
 const [note,setNote]=useState(item.progress?.note||''),[minutes,setMinutes]=useState(item.progress?.minutes||0),[status,setStatus]=useState(item.progress?.status||'working'),[flag,setFlag]=useState(''),[message,setMessage]=useState(''),[solution,setSolution]=useState('');
 const base=useRef<ProgressWork|null>(item.progress?workValues(item.progress):null);
 const live=useRef({status,note,minutes});live.current={status,note,minutes};
 const [savedWork,setSavedWork]=useState({status,note,minutes}),[saving,setSaving]=useState(false),[saveError,setSaveError]=useState('');
 const [remote,setRemote]=useState<{values:ProgressWork;base:ProgressWork|null}|null>(null);
 const inFlight=useRef(false),flagInFlight=useRef(false);
 const [flagBusy,setFlagBusy]=useState(false);
 const dirty=!sameProgress({status,note,minutes},savedWork);
 async function saveProgress(){
  if(inFlight.current||flagInFlight.current)return;
  inFlight.current=true;setSaving(true);setSaveError('');setMessage('');
  const snapshot={status,note,minutes};
  try{
   const result=await requestWithTimeout(api,`/library/${item.id}/progress`,{method:'PUT',body:JSON.stringify({...snapshot,base:base.current})});
   if(result?.saved!==true)throw new Error('保存結果尚未確認，請重試。');
   base.current=snapshot;setSavedWork(snapshot);
   setMessage(sameProgress(live.current,snapshot)?'筆記已儲存':'已儲存送出的內容；目前還有未保存變更。');
  }catch(e){
   setSaveError((e as Error).message);
   if((e as Error&{status?:number}).status===409){
    try{
     const latest=await requestWithTimeout(api,`/library/${item.id}`);
     setRemote({values:workValues(latest.progress),base:latest.progress?workValues(latest.progress):null});
    }catch{setSaveError('無法讀取最新進度，本頁內容仍保留，請稍後重試。')}
   }
  }finally{inFlight.current=false;setSaving(false)}
 }
 function resolveProgress(keepLocal:boolean){
  if(!remote||inFlight.current||flagInFlight.current)return;
  base.current=remote.base;setRemote(null);setSaveError('');
  if(keepLocal)void saveProgress();
  else{
   setNote(remote.values.note);setMinutes(remote.values.minutes);setStatus(remote.values.status);
   setSavedWork(remote.values);setMessage('已載入伺服器進度');
  }
 }
 async function checkFlag(){
  if(inFlight.current||flagInFlight.current)return;
  flagInFlight.current=true;setFlagBusy(true);setMessage('');
  try{
   const r=await requestWithTimeout(api,`/library/${item.id}/flag`,{method:'POST',body:JSON.stringify({flag})});
   setMessage(r.correct?'旗標正確，已記錄解出！':'旗標不正確，請再檢查');
   if(r.correct){setStatus('done');base.current={...(base.current||{status:'new',note:'',minutes:0}),status:'done'};setSavedWork(old=>({...old,status:'done'}))}
  }catch(e){setMessage((e as Error).message)}
  finally{flagInFlight.current=false;setFlagBusy(false)}
 }
 async function act(fn:()=>Promise<void>){try{setMessage('');await fn()}catch(e){setMessage((e as Error).message)}}
 async function download(index:number,name:string){const r=await fetch(`/study/api/library/${item.id}/files/${index}`,{headers:token?{Authorization:`Bearer ${token}`}:{}});if(!r.ok)throw new Error('下載失敗或無存取權限');const u=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=u;a.download=name+(item.mode?'':'.pdf');a.click();setTimeout(()=>URL.revokeObjectURL(u),10000)}
 return <section className="library-panel"><button onClick={close}>← 返回清單</button><h2>{item.title}</h2>{item.difficulty&&<p className="difficulty-badge" title={item.difficulty.explanation}>{item.difficulty.label} · {item.difficulty.basis==='author'?'原作者標示':item.difficulty.basis==='points'?'配分估計':'難度待評'}</p>}<p>{item.readiness_label} · {item.runtime_status}</p>{item.material_note&&<p>{item.material_note}</p>}{Boolean(item.blockers?.length)&&<div className="notice error"><strong>目前無法完整作答</strong><ul>{item.blockers?.map(b=><li key={b}>{b}</li>)}</ul></div>}{item.sandbox_guide&&<details><summary>隔離環境使用方式</summary><pre className="library-text">{item.sandbox_guide}</pre></details>}<pre className="library-text">{item.description}</pre>{item.verification&&<p><small>{item.verification}</small></p>}<div className="library-files">{item.assets.map(a=><button key={a.index} onClick={()=>act(()=>download(a.index,a.name))}>下載 {a.name} {a.visibility==='owner'?'（私人）':''}</button>)}</div><p><a href={item.source_url} target="_blank" rel="noreferrer">原始來源 ↗</a></p><small>{item.rights}</small>
 {token?<><hr/><label>練習筆記<textarea value={note} onChange={e=>setNote(e.target.value)} rows={6} maxLength={20000}/></label><div className="library-filters"><label>花費分鐘 <input type="number" min={0} max={100000} value={minutes} onChange={e=>setMinutes(Number(e.target.value))}/></label><select aria-label="練習狀態" value={status} onChange={e=>setStatus(e.target.value)}><option value="working">練習中</option><option value="done">自評完成</option><option value="new">尚未開始</option></select><button className="primary" disabled={saving||flagBusy||!!remote} onClick={()=>void saveProgress()}>{saving?'保存中…':'保存進度'}</button></div>
 {dirty&&<p>目前有未保存變更。</p>}
 {saveError&&<p role="alert">{saveError}</p>}
 {remote&&<section role="group" aria-label="進度保存衝突" className="library-panel"><h3>本頁與伺服器進度不同</h3><p>本頁內容仍保留，請比較後選擇。</p>
  <strong>伺服器筆記</strong><pre className="library-text">{remote.values.note||'無筆記'}</pre>
  <p>分鐘：{remote.values.minutes} · 狀態：{{new:'尚未開始',working:'練習中',done:'自評完成'}[remote.values.status]||remote.values.status}</p>
  <div className="actions"><button className="primary" disabled={saving||flagBusy} onClick={()=>resolveProgress(true)}>保留本頁內容並儲存</button>
  <button className="secondary" disabled={saving||flagBusy} onClick={()=>resolveProgress(false)}>使用伺服器進度</button></div>
 </section>}

 {item.mode&&<><label>Flag<input placeholder="flag{…}" value={flag} onChange={e=>setFlag(e.target.value)}/></label><button disabled={saving||flagBusy||!!remote||item.readiness==='blocked'||!item.can_grade||!flag} onClick={()=>void checkFlag()}>{flagBusy?'驗證中…':'驗證旗標'}</button>{!item.can_grade&&<p>上游沒有可靠參考旗標，這題採筆記自評。</p>}<details onToggle={e=>{if(e.currentTarget.open&&!solution)act(async()=>{const r=await api(`/library/${item.id}/solution`,{method:'POST'});setSolution(r.solution)})}}><summary>揭露解答（會記錄為已看解答）</summary><pre className="library-text">{solution||'讀取中…'}</pre></details></>}
 </>:<p>登入後可保存個人練習筆記；私人參考答案僅供擁有者存取。</p>}{message&&<p role="status">{message==='筆記已儲存'&&dirty?'已儲存送出的內容；目前還有未保存變更。':message}</p>}</section>
}
