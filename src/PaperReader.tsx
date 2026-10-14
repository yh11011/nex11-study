import React, {useEffect, useRef, useState} from 'react';

type Question = {id:string;number:string;section?:string;stem:string;question_type?:string;page_hint?:number;flags?:string[];options?:Record<string,string>};
type Paper = {id:string;can_read_answers?:boolean;question_count?:number;material_flags?:string[];assets:{index:number;name:string;pages?:number}[]};
type Api = (path:string,init?:RequestInit)=>Promise<any>;

export function PaperReader({item,api,token}:{item:Paper;api:Api;token:string}) {
 const files=item.assets.filter(a=>a.pages);
 const [file,setFile]=useState(files[0]?.index??0),[page,setPage]=useState(1),[zoom,setZoom]=useState('100');
 const [url,setUrl]=useState(''),[error,setError]=useState(''),[loading,setLoading]=useState(false);
 const [questions,setQuestions]=useState<Question[]>([]),[selected,setSelected]=useState('');
 const [answer,setAnswer]=useState<{answer:string;explanation:string}|null>(null),[answerError,setAnswerError]=useState('');
 const selectedRef=useRef(selected);selectedRef.current=selected;
 const asset=files.find(a=>a.index===file),q=questions.find(q=>q.id===selected);
 useEffect(()=>{let alive=true;api(`/library/${item.id}/questions`).then(v=>{if(alive)setQuestions(v)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[item.id]);
 useEffect(()=>{
  const abort=new AbortController();let objectUrl='';setUrl('');setError('');setLoading(true);
  fetch(`/study/api/library/${encodeURIComponent(item.id)}/files/${file}/pages/${page}`,{headers:{Authorization:`Bearer ${token}`},signal:abort.signal})
   .then(async r=>{if(!r.ok)throw new Error('原卷頁面讀取失敗');return r.blob()})
   .then(blob=>{if(abort.signal.aborted)return;objectUrl=URL.createObjectURL(blob);setUrl(objectUrl);setLoading(false)})
   .catch(e=>{if(!abort.signal.aborted){setError(e.message);setLoading(false)}});
  return()=>{abort.abort();if(objectUrl)URL.revokeObjectURL(objectUrl)};
 },[item.id,file,page,token]);
 useEffect(()=>{setAnswer(null);setAnswerError('')},[selected]);
 if(!asset)return null;
 function choose(id:string){setSelected(id);const next=questions.find(q=>q.id===id);if(next){setFile(files[0].index);setPage(next.page_hint||1)}}
 async function reveal(){if(!q)return;const id=q.id;setAnswerError('');try{const value=await api(`/library/${item.id}/questions/${id}/answer`);if(selectedRef.current===id)setAnswer(value)}catch(e){if(selectedRef.current===id)setAnswerError((e as Error).message)}}
 return <section className="paper-reader" aria-label="完整原卷閱讀">
  <h3>原卷閱讀</h3>
  <p>以完整原卷為準，文章、圖表及公式均保留。逐題文字可用來搜尋與定位。</p>
  {Boolean(item.material_flags?.length)&&<ul className="paper-notes">{item.material_flags?.map(f=><li key={f}>{f}</li>)}</ul>}
  <div className="library-filters paper-controls">
   <label>閱讀附件<select aria-label="閱讀附件" value={file} onChange={e=>{setFile(Number(e.target.value));setPage(1)}}>{files.map(a=><option key={a.index} value={a.index}>{a.name}</option>)}</select></label>
   <label>定位題目<select aria-label="定位題目" value={selected} onChange={e=>choose(e.target.value)}><option value="">整卷閱讀（{questions.length} 筆來源索引）</option>{questions.map(q=><option key={q.id} value={q.id}>{q.section||q.question_type} · {q.number}</option>)}</select></label>
  </div>
  {q&&<div className="paper-question">
   <details><summary>逐題文字（輔助定位）</summary><pre className="library-text">{q.stem}{q.options&&Object.keys(q.options).length>0?'\n\n'+Object.entries(q.options).map(([k,v])=>`(${k}) ${v}`).join('\n'):''}</pre></details>
   {Boolean(q.flags?.length)&&<ul>{q.flags?.map(f=><li key={f}>{f}</li>)}</ul>}
   {item.can_read_answers&&<button onClick={reveal}>查看參考答案</button>}
   {answer&&<div className="paper-answer"><h4>參考答案／評分依據</h4><pre className="library-text">{answer.answer||'逐題來源未明列可靠答案，請核對原卷所附答案。'}</pre><p>公式、圖示與評分表請同時查看原卷或評分附件。</p></div>}
   {answerError&&<p role="alert">{answerError}</p>}
  </div>}
  <div className="library-filters paper-pages">
   <button aria-label="原卷上一頁" disabled={page===1} onClick={()=>setPage(n=>n-1)}>← 上一頁</button>
   <label>頁次<select aria-label="原卷頁次" value={page} onChange={e=>setPage(Number(e.target.value))}>{Array.from({length:asset.pages||1},(_,n)=><option key={n} value={n+1}>{n+1} / {asset.pages}</option>)}</select></label>
   <button aria-label="原卷下一頁" disabled={page===(asset.pages||1)} onClick={()=>setPage(n=>n+1)}>下一頁 →</button>
  </div>
  <label className="paper-zoom">原卷縮放<select aria-label="原卷縮放" value={zoom} onChange={e=>setZoom(e.target.value)}>{[100,150,200,300,400].map(n=><option key={n} value={n}>{n}%</option>)}</select></label>
  <div className="paper-sheet" aria-busy={loading}>{loading&&<p role="status">正在讀取原卷…</p>}{error&&<p role="alert">{error}</p>}{url&&<img src={url} alt={`${asset.name} 第 ${page} 頁`} style={{width:zoom+"%"}} />}</div>
 </section>;
}
