import React,{useEffect,useRef,useState} from 'react';
import {CtfWorkspace,learningLabels} from './CtfWorkspace';
import type {Item} from './Library';
type Api=(path:string,init?:RequestInit)=>Promise<any>;
type Node={position:number;stage:number;item:Item;next_id:string|null};
export function CtfLearningPath({api,token,browse}:{api:Api;token:string;browse:()=>void}){
 const leaveGuard=useRef<()=>boolean>(()=>true);
 const [nodes,setNodes]=useState<Node[]>([]),[stages,setStages]=useState<{id:number;title:string}[]>([]),[selected,setSelected]=useState(''),[practice,setPractice]=useState<Item|null>(null),[error,setError]=useState('');
 async function reload(){const p=await api('/ctf/path');setNodes(p.nodes);setStages(p.stages);if(practice){const updated=await api('/library/'+practice.id);setPractice(current=>current?.id===updated.id?updated:current)}}
 useEffect(()=>{reload().catch(e=>setError(e.message))},[token]);
 const node=nodes.find(n=>n.item.id===selected),item=practice||node?.item;
 function open(id:string){if(!leaveGuard.current())return;setPractice(null);setSelected(id);window.scrollTo(0,0)}
 return <><div className="page-heading"><div><div className="eyebrow">CTF · GUIDED PRACTICE</div><h1>CTF 學習主線</h1><p>Web、Crypto、Forensics 主線 · 九階段，依序觀察 → 推理 → 驗證</p></div><button onClick={()=>leaveGuard.current()&&browse()}>瀏覽全部題目</button></div>
 {error&&<p role="alert">{error}</p>}
 {!nodes.length&&!error&&<p>CTF 題庫目前限 YH 個人帳號使用。</p>}
 {item?<><p>{practice?'同概念補強':`第 ${node?.stage} 階段 · ${node?.position} / ${nodes.length}`}</p>
 <CtfWorkspace key={item.id} item={item} api={api} token={token} registerLeave={guard=>{leaveGuard.current=guard}} onPractice={setPractice} close={()=>{setSelected('');setPractice(null);reload().catch(e=>setError(e.message))}} onUpdate={reload}/>
 <nav className="series-navigation">{practice?<button onClick={()=>leaveGuard.current()&&setPractice(null)}>返回原題</button>:node?.next_id?<button className="primary" onClick={()=>open(node.next_id!)}>下一題 → <span>{nodes.find(n=>n.item.id===node.next_id)?.item.title}</span></button>:<p>已到達主線最後一題。</p>}</nav></>:<>
 <p>{nodes.filter(n=>n.item.learning?.completed).length} / 40 已通過旗標驗證 · {nodes.filter(n=>n.item.learning?.status==='mastered').length} 已精熟</p>
 {stages.map(stage=><section className="library-panel" key={stage.id}><h2>第 {stage.id} 階段 — {stage.title}</h2><div className="series-question-list">{nodes.filter(n=>n.stage===stage.id).map(n=><article className="series-question" key={n.item.id}><span className="series-number">{n.position}</span><div className="series-question-main"><h3><button onClick={()=>open(n.item.id)}>{n.item.title}</button></h3><p>{n.item.learning_objective}</p><small>{learningLabels[n.item.learning?.status||'unsolved']} · {n.item.readiness}</small></div><button onClick={()=>open(n.item.id)}>進入 →</button></article>)}</div></section>)}
 </>}
 </>;
}
