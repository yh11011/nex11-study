import React, {useEffect, useRef, useState} from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import {IdeCodeBlock} from './MathText';
import './apcs.css';

type Api = (path:string, init?:RequestInit)=>Promise<any>;
type Problem = {id:string;version:string;title:string;kind:'coding'|'concept';exam:string;topic:string;language:string;body:string;options?:string[];samples?:{input:string;output:string}[];assets?:{index:number;name:string}[];judge_ready:boolean;judge_label:string;content_status:string;sources:{url:string;label:string}[];progress?:{attempts:number;solved:number};draft?:{code:string;revision:number};history?:Submission[]};
type Submission = {id:string;state:string;mode:string;created:number;code?:string;result:{verdict?:string;passed?:number;total?:number;scope?:string;correct?:string;explanation?:string;samples?:{verdict:string;stdout:string;stderr:string;expected:string}[]}};
const verdicts:Record<string,string>={AC:'通過',WA:'答案錯誤',RE:'執行錯誤',TLE:'超過時間限制',MLE:'超過記憶體限制',OLE:'輸出超過限制',IE:'評測系統錯誤，請重試'};
const markdownPlugins=[remarkGfm,remarkMath];
function Markdown({text}:{text:string}) {return <ReactMarkdown remarkPlugins={markdownPlugins} rehypePlugins={[rehypeKatex]} skipHtml components={{a:({children,href})=><a href={href} target="_blank" rel="noreferrer">{children}</a>,img:()=>null,code:({className,children,...props})=>{const m=/language-([\w+-]+)/.exec(className||'');if(m)return <IdeCodeBlock language={m[1]} code={String(children).replace(/\n$/,'')}/>;return <code className={className} {...props}>{children}</code>}}}>{text}</ReactMarkdown>;}

function Asset({pid,index,name,token}:{pid:string;index:number;name:string;token:string}) {
  const [url,setUrl]=useState(''); const [error,setError]=useState('');
  useEffect(()=>{let live=true;let object='';const controller=new AbortController();
    fetch(`/study/api/apcs/problems/${pid}/assets/${index}`,{headers:{Authorization:`Bearer ${token}`},signal:controller.signal})
      .then(r=>{if(!r.ok)throw Error('附圖載入失敗');return r.blob()}).then(blob=>{if(live){object=URL.createObjectURL(blob);setUrl(object)}})
      .catch(e=>{if(live)setError(e.message)});
    return ()=>{live=false;controller.abort();if(object)URL.revokeObjectURL(object)};
  },[pid,index,token]);
  return <figure>{url?<a href={url} target="_blank" rel="noreferrer" title="開啟原尺寸"><img src={url} alt={name}/></a>:<p>{error||'載入附圖…'}</p>}<figcaption>{name} · 點圖放大</figcaption></figure>;
}
function Result({s}:{s:Submission}) {
  const r=s.result;
  return <section className="apcs-result" aria-live="polite"><strong>{s.state==='queued'?'排隊中':s.state==='running'?'評測中':s.mode==='sample'&&r.verdict==='AC'?'範例通過（不計整題完成）':verdicts[r.verdict||'']||'等待結果'}</strong>
    {r.total!==undefined&&<p>通過 {r.passed} / {r.total} 組 · {s.mode==='sample'?'公開範例':'本站測資'}</p>}
    {r.correct&&<p>正解：{r.correct}</p>}{r.explanation&&<Markdown text={r.explanation}/>}
    {r.samples?.map((sample,i)=><details key={i} open={sample.verdict!=='AC'}><summary>範例 {i+1}：{verdicts[sample.verdict]}</summary><p>你的輸出</p><pre>{sample.stdout||'（空白）'}</pre><p>預期輸出</p><pre>{sample.expected}</pre>{sample.stderr&&<><p>執行訊息</p><pre>{sample.stderr}</pre></>}</details>)}
  </section>;
}

export function Apcs({api,uid,token,initialId}:{api:Api;uid:string;token:string;initialId?:string}) {
  const apiRef=useRef(api);apiRef.current=api;
  const [items,setItems]=useState<Problem[]>([]);const [inventory,setInventory]=useState<any>({});const [error,setError]=useState('');
  const [kind,setKind]=useState('all');const [exam,setExam]=useState('');const [topic,setTopic]=useState('');const [progress,setProgress]=useState('');const [search,setSearch]=useState('');const [loaded,setLoaded]=useState(false);
  const refresh=()=>apiRef.current('/apcs/problems').then(r=>{setItems(r.problems);setInventory(r.inventory);setLoaded(true)}).catch(e=>setError(e.message));
  useEffect(()=>{void refresh()},[uid,initialId]);
  if(initialId)return <Workspace key={uid+'/'+initialId} pid={initialId} api={api} uid={uid} token={token}/>;
  const filtered=items.filter(p=>(kind==='all'||p.kind===kind)&&(!exam||p.exam===exam)&&(!topic||p.topic===topic)&&(!progress||(progress==='solved'?p.progress?.solved:!p.progress?.solved))&&(!search||`${p.title} ${p.topic}`.toLowerCase().includes(search.toLowerCase())));
  return <section className="apcs"><div className="apcs-heading"><div><p className="eyebrow">APCS · PYTHON</p><h1>程式，一題一題練。</h1><p>歷屆觀念與實作題，留下每一次思考與修改。</p></div><a className="button" href="#practice/APCS">24 題原創練習 →</a></div>
    {error&&<p role="alert">{error}</p>}
    <div className="apcs-stats"><div><strong>{items.filter(p=>p.kind==='concept').length}</strong>觀念題</div><div><strong>{items.filter(p=>p.kind==='coding').length}</strong>實作題</div><div><strong>{items.filter(p=>p.kind==='coding'&&p.judge_ready).length}</strong>可提交評測</div><div><strong>{items.filter(p=>p.progress?.solved).length}</strong>已完成</div></div>
    <div className="apcs-filters"><label>題型<select aria-label="題型" value={kind} onChange={e=>setKind(e.target.value)}><option value="all">全部</option><option value="concept">觀念題</option><option value="coding">實作題</option></select></label>
      <label>場次<select aria-label="場次" value={exam} onChange={e=>setExam(e.target.value)}><option value="">全部場次</option>{[...new Set(items.map(p=>p.exam))].sort().reverse().map(x=><option key={x}>{x}</option>)}</select></label>
      <label>主題<select aria-label="主題" value={topic} onChange={e=>setTopic(e.target.value)}><option value="">全部主題</option>{[...new Set(items.map(p=>p.topic))].sort().map(x=><option key={x}>{x}</option>)}</select></label>
      <label>進度<select aria-label="進度" value={progress} onChange={e=>setProgress(e.target.value)}><option value="">全部進度</option><option value="solved">已完成</option><option value="unsolved">尚未完成</option></select></label>
      <label>搜尋題目<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="題名或主題"/></label></div>
    <p className="muted">{filtered.length} 題 · 實作使用 Python 3。自建測資的判分不等同官方級分。</p>
    {loaded&&!items.length&&<p>此帳號目前沒有可存取的歷屆題目，仍可使用原創練習。</p>}
    <div className="apcs-list">{filtered.map(p=><a href={'#apcs/'+p.id} className="apcs-card" key={p.id}><div><span className="apcs-badge">{p.kind==='concept'?'觀念':'實作'}</span><span className="muted">{p.exam} · {p.language}</span></div><h2>{p.title}</h2><p>{p.topic}</p><div className="apcs-card-bottom"><span>{p.judge_label}</span><span>{p.progress?.solved?'✓ 已完成':p.progress?.attempts?'練習中':'開始練習 →'}</span></div></a>)}</div>
    {inventory.notes&&<details className="apcs-inventory"><summary>收錄範圍與待補項目</summary>{inventory.notes.map((n:string)=><p key={n}>{n}</p>)}<p>核對日期：{inventory.as_of}</p>{inventory.missing?.map((m:any,i:number)=><p key={i}>{m.id}：{m.reason}</p>)}</details>}
  </section>;
}

function Workspace({pid,api,uid,token}:{pid:string;api:Api;uid:string;token:string}) {
  const apiRef=useRef(api);apiRef.current=api;
  const [p,setP]=useState<Problem|null>(null);const [code,setCode]=useState('');const [answer,setAnswer]=useState('');const [error,setError]=useState('');const [saveStatus,setSaveStatus]=useState('');
  const [busy,setBusy]=useState(false);const [current,setCurrent]=useState<Submission|null>(null);const [history,setHistory]=useState<Submission[]>([]);const [solution,setSolution]=useState<any>(null);
  const revision=useRef(0);const codeRef=useRef('');const dirty=useRef(false);const saving=useRef(false);const conflict=useRef(false);const live=useRef(true);
  const localKey=`study-apcs:${uid}:${pid}`;
  const request=useRef<{payload:string;id:string}|null>(null);
  const remember=(text:string)=>{try{localStorage.setItem(localKey,JSON.stringify({code:text,revision:revision.current}))}catch{setSaveStatus('瀏覽器無法保存草稿，請手動儲存或複製程式')}};
  useEffect(()=>{live.current=true;apiRef.current('/apcs/problems/'+pid).then(r=>{if(!live.current)return;setP(r);setHistory(r.history);revision.current=r.draft.revision;
    let text=r.draft.code;try{const local=JSON.parse(localStorage.getItem(localKey)||'null');if(local){text=local.code;dirty.current=text!==r.draft.code;if(dirty.current&&local.revision!==r.draft.revision){conflict.current=true;setError('伺服器草稿已變更。本機稿已保留，請先比較或複製內容；按「儲存本機稿」才會覆寫伺服器稿。')}}}catch{}
    codeRef.current=text;setCode(text);setSaveStatus(dirty.current?'本機草稿已恢復':'草稿已同步');
    const pending=r.history.find((s:Submission)=>s.state==='queued'||s.state==='running');if(pending)setCurrent(pending);
  }).catch(e=>setError(e.message));return()=>{live.current=false}},[pid,uid]);
  const save=async(manual=false)=>{
    if(!p||saving.current||!dirty.current||(conflict.current&&!manual))return;
    saving.current=true;const text=codeRef.current;setSaveStatus('儲存中…');
    try{const r=await apiRef.current(`/apcs/problems/${pid}/draft`,{method:'PUT',body:JSON.stringify({code:text,revision:revision.current})});revision.current=r.revision;conflict.current=false;
      if(codeRef.current===text){dirty.current=false;localStorage.removeItem(localKey)}else remember(codeRef.current);
      if(live.current)setSaveStatus(dirty.current?'尚有修改待儲存':'草稿已同步');
    }catch(e:any){if(e.status===409){conflict.current=true;const fresh=await apiRef.current('/apcs/problems/'+pid).catch(()=>null);if(fresh)revision.current=fresh.draft.revision}if(live.current){setError(e.message);setSaveStatus('已保留本機草稿；同步失敗')}}finally{saving.current=false}
  };
  const saveRef=useRef(save);saveRef.current=save;
  useEffect(()=>{const timer=window.setInterval(()=>void saveRef.current(),1200);const before=(e:BeforeUnloadEvent)=>{if(dirty.current){e.preventDefault();e.returnValue=''}};window.addEventListener('beforeunload',before);return()=>{clearInterval(timer);window.removeEventListener('beforeunload',before)}},[]);
  useEffect(()=>{if(!current||current.state==='done')return;let cancelled=false;const timer=setInterval(()=>{
    apiRef.current('/apcs/submissions/'+current.id).then(r=>{if(cancelled)return;setCurrent(r);if(r.state==='done'){setHistory(h=>[r,...h.filter(x=>x.id!==r.id)]);clearInterval(timer)}}).catch(e=>{if(!cancelled)setError(e.message)});
  },1000);return()=>{cancelled=true;clearInterval(timer)}},[current?.id,current?.state]);
  const change=(text:string)=>{setCode(text);codeRef.current=text;dirty.current=true;remember(text);setSaveStatus('本機已保存，等待同步')};
  const submit=async(mode:string)=>{
    if(!p)return;setBusy(true);setError('');const payload={version:p.version,mode,code:mode==='concept'?'':codeRef.current,answer:mode==='concept'?answer:''};const serialized=JSON.stringify(payload);
    if(request.current?.payload!==serialized)request.current={payload:serialized,id:crypto.randomUUID()};
    try{await save();const r=await apiRef.current(`/apcs/problems/${pid}/submissions`,{method:'POST',body:JSON.stringify({...payload,request_id:request.current.id})});setCurrent(r);setHistory(h=>[r,...h.filter(x=>x.id!==r.id)]);request.current=null}catch(e:any){setError(e.message)}finally{setBusy(false)}
  };
  if(!p)return <section className="apcs"><a href="#apcs">← 題庫</a><p role={error?'alert':'status'}>{error||'載入題目…'}</p></section>;
  return <section className="apcs"><a href="#apcs" onClick={()=>{void save()}}>← APCS 題庫</a><div className="apcs-heading"><div><p className="eyebrow">{p.exam} · {p.language}</p><h1>{p.title}</h1><p>{p.topic} · {p.judge_label}</p></div></div>
    {error&&<p role="alert" className="notice error">{error}</p>}
    <div className="apcs-workspace"><article className="apcs-statement"><Markdown text={p.body}/>{p.assets?.map(a=><Asset key={a.index} pid={pid} {...a} token={token}/>)}<details><summary>題目來源與核對狀態</summary><p>{p.content_status}</p>{p.sources.map(s=><p key={s.url}><a href={s.url} target="_blank" rel="noreferrer">{s.label}</a></p>)}</details></article>
    <aside className="apcs-editor">{p.kind==='coding'?<><div className="apcs-editor-title"><h2>Python 3</h2><span role="status">{saveStatus}</span></div><label htmlFor="apcs-code">你的程式</label><textarea id="apcs-code" spellCheck={false} value={code} onChange={e=>change(e.target.value)} onKeyDown={e=>{if(e.key==='Tab'){e.preventDefault();const t=e.currentTarget;const start=t.selectionStart;const end=t.selectionEnd;change(code.slice(0,start)+'    '+code.slice(end));requestAnimationFrame(()=>{t.selectionStart=t.selectionEnd=start+4})}}}/><div className="apcs-actions"><button onClick={()=>void save(true)}>儲存本機稿</button><button disabled={busy||!code.trim()||!p.samples?.length} onClick={()=>void submit('sample')}>範例試跑</button><button className="primary" disabled={busy||!code.trim()||!p.judge_ready} onClick={()=>void submit('judge')}>提交評測</button></div><p className="muted">{p.judge_ready?'以 Study 測資判分，不換算官方級分。':'測資尚待核對，目前提供範例試跑；通過範例不計整題完成。'}</p></>:<><h2>第 {p.title.match(/第 (\d+) 題/)?.[1]} 題作答</h2><fieldset><legend>選擇答案</legend>{p.options?.map(o=><label className="apcs-option" key={o}><input type="radio" name="answer" checked={answer===o} onChange={()=>setAnswer(o)}/>{o}</label>)}</fieldset><button className="primary" disabled={!answer||busy} onClick={()=>void submit('concept')}>交卷並檢討</button></>}
      {current&&<Result s={current}/>}
      <details className="apcs-history"><summary>提交紀錄（{history.length}）</summary>{history.map(s=><button key={s.id} onClick={()=>apiRef.current('/apcs/submissions/'+s.id).then(setCurrent).catch(e=>setError(e.message))}>{new Date(s.created*1000).toLocaleString()} · {s.mode==='sample'?'範例':s.mode==='concept'?'觀念':'評測'} · {s.state==='done'?verdicts[s.result.verdict||'']:s.state==='running'?'評測中':'排隊中'}</button>)}</details>
      {current?.code&&<details><summary>查看這次提交的程式</summary><IdeCodeBlock code={current.code} language="python" filename="submission.py"/></details>}
      <button onClick={()=>apiRef.current(`/apcs/problems/${pid}/solution`).then(setSolution).catch(e=>setError(e.message))}>顯示參考解答</button>{solution&&<section className="apcs-solution"><h3>參考解答</h3>{solution.correct&&<p>正解：{solution.correct}</p>}<Markdown text={solution.solution||'本站尚未整理解析。'}/>{solution.url&&<a href={solution.url} target="_blank" rel="noreferrer">查看來源解析 ↗</a>}</section>}
    </aside></div></section>;
}
