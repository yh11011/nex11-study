import React,{useEffect,useState} from 'react';
import {LibraryDetail} from './Library';
import type {Item} from './Library';
type Api=(path:string,init?:RequestInit)=>Promise<any>;
type Node={position:number;stage:number;item:Item;next_id:string|null};
const labels:Record<string,string>={unsolved:'○ Not Started',in_progress:'◐ In Progress',solved:'✓ Solved',assisted:'△ Assisted',revealed:'! Solution Viewed',mastered:'★ Mastered'};
export function CtfLearningPath({api,token,browse}:{api:Api;token:string;browse:()=>void}){
 const [nodes,setNodes]=useState<Node[]>([]),[stages,setStages]=useState<{id:number;title:string}[]>([]),[selected,setSelected]=useState(''),[practice,setPractice]=useState<Item|null>(null),[error,setError]=useState('');
 async function reload(){const p=await api('/ctf/path');setNodes(p.nodes);setStages(p.stages);if(practice)setPractice(await api('/library/'+practice.id))}
 useEffect(()=>{reload().catch(e=>setError(e.message))},[token]);
 const node=nodes.find(n=>n.item.id===selected),item=practice||node?.item;
 function open(id:string){setPractice(null);setSelected(id);window.scrollTo(0,0)}
 return <><div className="page-heading"><div><div className="eyebrow">CTF · GUIDED PRACTICE</div><h1>CTF Learning Path</h1><p>Web、Crypto、Forensics 主線 · 九階段，依序觀察 → 推理 → 驗證</p></div><button onClick={browse}>Browse All Challenges</button></div>
 {error&&<p role="alert">{error}</p>}
 {!nodes.length&&!error&&<p>CTF 題庫目前限 YH 個人帳號使用。</p>}
 {item?<><button onClick={()=>{setSelected('');setPractice(null);reload().catch(e=>setError(e.message))}}>← Learning Path</button><p>{practice?'Reinforcement':`Stage ${node?.stage} · ${node?.position} / 40`} · {labels[item.learning?.status||'unsolved']}</p>
 <LearningTools key={"tools-"+item.id} item={item} api={api} reload={reload} onPractice={setPractice}/>
 <LibraryDetail key={"detail-"+item.id} item={item} api={api} token={token} close={()=>{setSelected('');setPractice(null);reload().catch(e=>setError(e.message))}} onUpdate={reload}/>
 {item.learning_card&&<section className="library-panel" aria-label="Learning Card"><h2>Learning Card</h2>{Object.entries(item.learning_card).map(([title,body])=><p key={title}><strong>{title}</strong><br/>{body}</p>)}</section>}
 <nav className="series-navigation">{practice?<button onClick={()=>setPractice(null)}>返回原題</button>:node?.next_id?<button className="primary" onClick={()=>open(node.next_id!)}>Next Challenge → <span>{nodes.find(n=>n.item.id===node.next_id)?.item.title}</span></button>:<p>已到達主線最後一題。</p>}</nav></>:<>
 <p>{nodes.filter(n=>n.item.learning?.completed).length} / 40 已通過旗標驗證 · {nodes.filter(n=>n.item.learning?.status==='mastered').length} Mastered</p>
 {stages.map(stage=><section className="library-panel" key={stage.id}><h2>Stage {stage.id} — {stage.title}</h2><div className="series-question-list">{nodes.filter(n=>n.stage===stage.id).map(n=><article className="series-question" key={n.item.id}><span className="series-number">{n.position}</span><div className="series-question-main"><h3><button onClick={()=>open(n.item.id)}>{n.item.title}</button></h3><p>{n.item.learning_objective}</p><small>{labels[n.item.learning?.status||'unsolved']} · {n.item.readiness}</small></div><button onClick={()=>open(n.item.id)}>進入 →</button></article>)}</div></section>)}
 </>}
 </>;
}
export function LearningTools({item,api,reload,onPractice}:{item:Item;api:Api;reload:()=>Promise<void>;onPractice?:(i:Item)=>void}){
 const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[hints,setHints]=useState<Record<number,string>>({}),[runtime,setRuntime]=useState<any>(null),[events,setEvents]=useState<any[]>([]);
 async function action(fn:()=>Promise<void>){setBusy(true);setNotice('');try{await fn();await reload()}catch(e){setNotice((e as Error).message)}finally{setBusy(false)}}
 useEffect(()=>{if(item.mode==='service')api(`/ctf/${item.id}/runtime`).then(setRuntime).catch(e=>setNotice(e.message));if(item.learning?.hint_level)api(`/ctf/${item.id}/hints`).then(r=>setHints(r.hints)).catch(e=>setNotice(e.message))},[item.id]);
 return <section className="library-panel" aria-label="Challenge tools"><p>{item.learning_objective}</p><p>先備練習：{item.prerequisites?.join(', ')||'無'} · Flag：{item.expected_flag_format}</p>
 <div className="library-filters"><button className="primary" disabled={busy||item.readiness!=='ready'} onClick={()=>action(async()=>{setRuntime(await api(`/ctf/${item.id}/start`,{method:'POST'}));setNotice(item.mode==='offline'?'附件可在下方下載；已記錄開始練習。':'Sandbox 已啟動。')})}>{busy?'處理中…':'Start Challenge'}</button>{item.mode==='service'&&<><button disabled={busy} onClick={()=>action(async()=>setRuntime(await api(`/ctf/${item.id}/reset`,{method:'POST'})))}>Reset Sandbox</button><button disabled={busy} onClick={()=>action(async()=>setRuntime(await api(`/ctf/${item.id}/stop`,{method:'POST'})))}>Stop Sandbox</button><button disabled={busy} onClick={()=>action(async()=>setRuntime(await api(`/ctf/${item.id}/runtime`)))}>Healthcheck</button></>}</div>
 {runtime?.running&&<div><p>Health: {runtime.healthy?'OK':'Unavailable'} · <a href={runtime.url.startsWith('http')?runtime.url:undefined} target="_blank" rel="noreferrer">{runtime.url}</a></p><p>{runtime.connection_note}</p><pre>ssh -N -L {runtime.port}:127.0.0.1:{runtime.port} &lt;你的 SSH 主機別名&gt;</pre>{Object.entries(runtime.ports||{}).filter(([name])=>name!=='challenge').map(([name,port])=><p key={name}>{name}: http://127.0.0.1:{String(port)}（遠端亦需轉發此埠）</p>)}</div>}
 <p>協助紀錄：{item.learning?.help_used||'no hint'}</p><div className="library-filters">{[1,2,3].map(n=><button key={n} disabled={busy} onClick={()=>action(async()=>{const r=await api(`/ctf/${item.id}/hints/${n}`,{method:'POST'});setHints(h=>({...h,[n]:r.hint}))})}>Hint {n}</button>)}</div>
 {Object.entries(hints).map(([n,h])=><p key={n}><strong>Hint {n}</strong> {h}</p>)}
 {onPractice&&item.learning?.status==='revealed'&&<button disabled={busy} onClick={()=>action(async()=>onPractice(await api(`/ctf/${item.id}/reinforcement`,{method:'POST'})))}>開始同概念補強題 →</button>}
 <button disabled={busy} onClick={()=>action(async()=>{const r=await api(`/ctf/${item.id}/records`);setEvents(r.events)})}>查看學習紀錄</button>{events.length>0&&<ol>{events.map(e=><li key={e.id}>{e.event} · {new Date(e.created*1000).toLocaleString()}</li>)}</ol>}
 {notice&&<p role="status">{notice}</p>}
 </section>;
}
