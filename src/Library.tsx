import React,{useEffect,useRef,useState} from 'react';
import {CtfWorkspace} from './CtfWorkspace';
import {CtfLearningPath} from './CtfLearningPath';
import { CtfSeries } from './CtfSeries';
import { PaperReader } from './PaperReader';
import { useLibraryDraft } from './libraryDraft';
import { requestWithTimeout } from './request';
type Api=(path:string,init?:RequestInit)=>Promise<any>;
type ProgressWork={status:string;note:string;minutes:number};
const workValues=(progress?:Item['progress']|null):ProgressWork=>({status:progress?.status||'new',note:progress?.note||'',minutes:progress?.minutes||0});
const sameProgress=(a:ProgressWork,b:ProgressWork)=>a.status===b.status&&a.note===b.note&&a.minutes===b.minutes;
export type Item={learning?:{status:string;hint_level:number;help_used:string;completed:boolean};learning_card?:Record<string,string>;learning_objective?:string;prerequisites?:string[];expected_flag_format?:string;can_read_answers?:boolean;question_count?:number;material_flags?:string[];id:string;title:string;subject:string;year:number;description:string;collection?:string;event?:string;mode?:string;runtime_status?:string;sandbox_guide?:string;rights:string;source_url:string;can_grade:boolean;series?:{id:string;title:string;description:string;order:number};difficulty?:{rank:number;label:string;basis:string;explanation:string};series_position?:number;readiness?:'ready'|'setup'|'blocked';readiness_label?:string;blockers?:string[];material_note?:string;verification?:string;assets:{index:number;name:string;visibility:string;pages?:number}[];progress?:{status:string;note:string;minutes:number;solved:number;revealed:number}};
export function Library({track,api,token,initialId,initialQuery}:{initialId?:string;initialQuery?:string;track:'gsat'|'ctf'|'term';api:Api;token:string}){
 const ctfLeave=useRef<()=>boolean>(()=>true);
 const requestVersion=useRef(0);
 const parsedQuery=new URLSearchParams(initialQuery||'');
 const querySeries=parsedQuery.get('series')||'';
 const queryDifficulty=parsedQuery.get('difficulty')||'';
 const querySubject=parsedQuery.get('subject')||'';
 const [browse,setBrowse]=useState(track==='ctf'&&(parsedQuery.get('view')==='series'||Boolean(querySeries)));
 const [loadedQuery,setLoadedQuery]=useState<string|null>(null);
 const [items,setItems]=useState<Item[]>([]),[query,setQuery]=useState(''),[subject,setSubject]=useState(querySubject),[selected,setSelected]=useState<Item|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(false);
 async function fetchList(q:string,selectInitial=false){
  const version=++requestVersion.current;
  setLoading(true);setError('');
  try{
   const v=await requestWithTimeout(api,'/library?track='+track+'&q='+encodeURIComponent(q));
   if(version!==requestVersion.current)return;
   setItems(v);setLoadedQuery(q);setError('');
   if(selectInitial&&initialId)setSelected(v.find((i:Item)=>i.id===initialId)||null);
  }catch(e){if(version===requestVersion.current)setError((e as Error).message)}
  finally{if(version===requestVersion.current)setLoading(false)}
 }
 useEffect(()=>{setSelected(null);setError('');setSubject(new URLSearchParams(initialQuery||'').get('subject')||'');setQuery('');if(track==='ctf'){const p=new URLSearchParams(initialQuery||'');if(p.get('view')==='series'||p.get('series'))setBrowse(true)}},[track,token,initialQuery]);
 useEffect(()=>{const timer=setTimeout(()=>{void fetchList(query,true)},query?200:0);return()=>{clearTimeout(timer);requestVersion.current++}},[track,token,initialId,query]);
 if(track==='ctf'&&!browse)return <CtfLearningPath api={api} token={token} browse={()=>setBrowse(true)}/>;
 if(track==='ctf')return <><button onClick={()=>ctfLeave.current()&&setBrowse(false)}>← CTF 學習主線</button><CtfSeries items={items} error={error} initialSeries={querySeries} initialDifficulty={queryDifficulty} reload={()=>fetchList('')} renderDetail={(item,close,registerLeave)=><CtfWorkspace key={item.id} item={item} api={api} token={token} close={close} onUpdate={()=>fetchList('')} registerLeave={guard=>{ctfLeave.current=guard;registerLeave(guard)}}/>}/></>;
 const filtered=(loadedQuery===query?items:[]).filter(i=>!subject||i.subject===subject);
 return <><div className="page-heading"><div><div className="eyebrow">{track==='term'?'SCHOOL EXAMS · ORIGINAL PAPERS':'GSAT · OFFICIAL PAPERS'}</div><h1>{track==='term'?'段考歷屆原卷':'學測歷屆原卷'}</h1><p>{track==='term'?'全部已取得高二來源試卷 · 上下學期與各次段考':'111–115 學年度 · 官方完整 PDF'} · 整卷練習與自評</p></div></div>
 {error&&<div role="alert"><p>{error}</p><button className="secondary" disabled={loading} onClick={()=>void fetchList(query)}>重新載入清單</button></div>}{(loading||loadedQuery!==query)&&!error&&<p role="status">正在搜尋題目…</p>}
 <div className="library-filters"><input aria-label="搜尋題目或年度" placeholder="搜尋題目內容、科目或年度" value={query} onChange={e=>setQuery(e.target.value)}/><select aria-label="分類" value={subject} onChange={e=>setSubject(e.target.value)}><option value="">所有科目</option>{[...new Set(items.map(i=>i.subject))].sort().map(s=><option key={s}>{s}</option>)}</select><span>{filtered.length} / {items.length} 份</span></div>
 {selected?<LibraryDetail key={selected.id} item={selected} api={api} token={token} close={()=>{setSelected(null);void fetchList(query)}}/>:<div className="subject-grid">{filtered.map(i=><button className="subject-card" key={i.id} onClick={()=>setSelected(i)}><span className="subject-en">{track==='term'?'段考來源原卷':'大考中心'} · {i.year}</span><h3>{i.title}</h3><p>{i.subject}</p><div className="card-footer"><span>{i.question_count?`${i.question_count} 筆逐題索引 · `:""}{i.assets.length} 個附件</span><span>開始 →</span></div></button>)}</div>}</>;
}

export function LibraryDetail({item,api,token,close,onUpdate}:{item:Item;api:Api;token:string;close:()=>void;onUpdate?:()=>Promise<void>}){
 const draft=useLibraryDraft(token,item.id,{note:item.progress?.note||'',minutes:item.progress?.minutes||0,status:item.progress?.status||'working'});
 const {note,minutes,status}=draft.state;
 const setNote=(note:string)=>draft.update({note});
 const setMinutes=(minutes:number)=>draft.update({minutes});
 const setStatus=(status:string)=>draft.update({status});
 const base=useRef<ProgressWork|null>(item.progress?workValues(item.progress):null);
 const live=useRef<ProgressWork>({status,note,minutes});live.current={status,note,minutes};
 const [saving,setSaving]=useState(false),[saveError,setSaveError]=useState('');
 const [remote,setRemote]=useState<{values:ProgressWork;base:ProgressWork|null}|null>(null);
 const inFlight=useRef(false),flagInFlight=useRef(false);
 const [flagBusy,setFlagBusy]=useState(false);
 const [flag,setFlag]=useState(''),[message,setMessage]=useState(''),[solution,setSolution]=useState('');
 function leave(){if(!draft.storageError||!draft.dirty||window.confirm('本機草稿未能儲存，確定離開？'))close();}
 async function saveProgress(){
  if(inFlight.current||flagInFlight.current)return;
  inFlight.current=true;setSaving(true);setSaveError('');setMessage('');
  const snapshot={status,note,minutes};
  try{
   const result=await requestWithTimeout(api,`/library/${item.id}/progress`,{method:'PUT',body:JSON.stringify({...snapshot,base:base.current})});
   if(result?.saved!==true)throw new Error('保存結果尚未確認，請重試。');
   base.current=snapshot;draft.markSaved(snapshot);
   await onUpdate?.();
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
   draft.update(remote.values);draft.markSaved(remote.values);
   setMessage('已載入伺服器進度');
  }
 }
 async function checkFlag(){
  if(inFlight.current||flagInFlight.current)return;
  flagInFlight.current=true;setFlagBusy(true);setMessage('');
  try{
   const r=await requestWithTimeout(api,`/library/${item.id}/flag`,{method:'POST',body:JSON.stringify({flag})});
   setMessage(r.correct?'旗標正確，已記錄解出！':'旗標不正確，請再檢查');
   if(r.correct){setStatus('done');base.current={...(base.current||{status:'new',note:'',minutes:0}),status:'done'};await onUpdate?.()}
  }catch(e){setMessage((e as Error).message)}
  finally{flagInFlight.current=false;setFlagBusy(false)}
 }
 async function act(fn:()=>Promise<void>){try{setMessage('');await fn();await onUpdate?.()}catch(e){setMessage((e as Error).message)}}
 async function download(index:number,name:string){const r=await fetch(`/study/api/library/${item.id}/files/${index}`,{headers:token?{Authorization:`Bearer ${token}`}:{}});if(!r.ok)throw new Error('下載失敗或無存取權限');const u=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=u;a.download=name+(item.mode?'':'.pdf');a.click();setTimeout(()=>URL.revokeObjectURL(u),10000)}
 return <section className="library-panel"><button onClick={leave}>← 返回清單</button><h2>{item.title}</h2>{item.difficulty&&<p className="difficulty-badge" title={item.difficulty.explanation}>{item.difficulty.label} · {item.difficulty.basis==='author'?'原作者標示':item.difficulty.basis==='points'?'配分估計':item.difficulty.basis==='curriculum'?'課程標示':'難度待評'}</p>}{(item.readiness_label||item.runtime_status)&&<p>{item.readiness_label} · {item.runtime_status}</p>}{item.material_note&&<p>{item.material_note}</p>}{Boolean(item.blockers?.length)&&<div className="notice error"><strong>目前無法完整作答</strong><ul>{item.blockers?.map(b=><li key={b}>{b}</li>)}</ul></div>}{item.sandbox_guide&&<details><summary>隔離環境使用方式</summary><pre className="library-text">{item.sandbox_guide}</pre></details>}<pre className="library-text">{item.description}</pre>{item.verification&&<p><small>{item.verification}</small></p>}<div className="library-files">{item.assets.map(a=><button key={a.index} onClick={()=>act(()=>download(a.index,a.name))}>下載 {a.name} {a.visibility==='owner'?'（私人）':''}</button>)}</div><p>{item.source_url&&<a href={item.source_url} target="_blank" rel="noreferrer">原始來源 ↗</a>}</p><small>{item.rights}</small>{!item.mode&&item.assets.some(a=>a.pages)&&<PaperReader item={item} api={api} token={token}/>}
 {token?<><hr/>{draft.restored&&<p role="status">已還原未保存的練習草稿。</p>}{draft.storageError&&<p role="alert">{draft.storageError}</p>}<label>練習筆記<textarea value={note} onChange={e=>setNote(e.target.value)} rows={6} maxLength={20000}/></label><div className="library-filters"><label>花費分鐘 <input type="number" min={0} max={100000} value={minutes} onChange={e=>setMinutes(Number(e.target.value))}/></label><select aria-label="練習狀態" value={status} onChange={e=>setStatus(e.target.value)}><option value="working">練習中</option><option value="done">自評完成</option><option value="new">尚未開始</option></select><button className="primary" disabled={saving||flagBusy||!!remote} onClick={()=>void saveProgress()}>{saving?'保存中…':'保存進度'}</button></div>
 {saveError&&<p role="alert">{saveError}</p>}
 {remote&&<section role="group" aria-label="進度保存衝突" className="library-panel"><h3>本頁與伺服器進度不同</h3><p>本頁內容仍保留，請比較後選擇。</p>
  <strong>伺服器筆記</strong><pre className="library-text">{remote.values.note||'無筆記'}</pre>
  <p>分鐘：{remote.values.minutes} · 狀態：{{new:'尚未開始',working:'練習中',done:'自評完成'}[remote.values.status]||remote.values.status}</p>
  <div className="actions"><button className="primary" disabled={saving||flagBusy} onClick={()=>resolveProgress(true)}>保留本頁內容並儲存</button>
  <button className="secondary" disabled={saving||flagBusy} onClick={()=>resolveProgress(false)}>使用伺服器進度</button></div>
 </section>}
 {item.mode&&<><label>Flag<input placeholder="flag{…}" value={flag} onChange={e=>setFlag(e.target.value)}/></label><button disabled={saving||flagBusy||!!remote||item.readiness==='blocked'||!item.can_grade||!flag} onClick={()=>void checkFlag()}>{flagBusy?'驗證中…':'驗證旗標'}</button>{!item.can_grade&&<p>上游沒有可靠參考旗標，這題採筆記自評。</p>}<details onToggle={e=>{if(e.currentTarget.open&&!solution)act(async()=>{const r=await api(`/library/${item.id}/solution`,{method:'POST'});setSolution(r.solution)})}}><summary>揭露解答（會記錄為已看解答）</summary><pre className="library-text">{solution||'讀取中…'}</pre></details></>}
 </>:<p>登入後可保存個人練習筆記；私人參考答案僅供擁有者存取。</p>}{message&&<p role="status">{message==='筆記已儲存'&&draft.dirty?'已儲存送出的內容；目前還有未保存變更。':message}</p>}</section>
}
