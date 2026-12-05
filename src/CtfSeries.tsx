import React,{useEffect,useRef,useState} from 'react';
import type {Item} from './Library';
type Props={items:Item[];error:string;initialSeries?:string;initialDifficulty?:string;reload:()=>Promise<void>;renderDetail:(item:Item,close:()=>void,registerLeave:(guard:()=>boolean)=>void)=>React.ReactNode};
const modeLabels:Record<string,string>={offline:'離線分析',service:'互動服務','vm-required':'獨立 VM'};
const difficultyOptions:[string,string][]=[['','所有難度'],['1','入門'],['2','基礎'],['3','中階'],['4','進階'],['5','挑戰'],['99','待評級']];
const completed=(i:Item)=>Boolean(i.progress?.solved||i.progress?.status==='done');
const difficultyLabel=(i:Item)=>(i.difficulty?.label||'待評級')+(i.difficulty?.basis==='points'?'（估計）':'');
const matchesDifficulty=(i:Item,diff:string)=>{if(!diff)return true;const rank=i.difficulty?.rank??99;if(diff==='99')return rank===99;return Math.round(rank)===Number(diff)};
export function CtfSeries({items,error,initialSeries='',initialDifficulty='',reload,renderDetail}:Props){
 const leaveGuard=useRef<()=>boolean>(()=>true);
 const [series,setSeries]=useState(initialSeries),[selected,setSelected]=useState(''),[query,setQuery]=useState(''),[readiness,setReadiness]=useState('ready'),[mode,setMode]=useState(''),[difficulty,setDifficulty]=useState(initialDifficulty),[notice,setNotice]=useState('');
 useEffect(()=>{if(initialSeries)setSeries(initialSeries);if(initialDifficulty)setDifficulty(initialDifficulty)},[initialSeries,initialDifficulty]);
 const groups=[...new Set(items.map(i=>i.series?.id||i.subject))].map(id=>{
  const questions=items.filter(i=>(i.series?.id||i.subject)===id).sort((a,b)=>(a.series_position||999)-(b.series_position||999)||a.id.localeCompare(b.id));
  const meta=questions[0].series;
  return {id,title:meta?.title||id,description:meta?.description||'',order:meta?.order??99,questions};
 }).sort((a,b)=>a.order-b.order);
 const group=groups.find(g=>g.id===series);
 const matches=(i:Item)=>`${i.title} ${i.year} ${i.collection||''}`.toLowerCase().includes(query.toLowerCase());
 const visible=group?.questions.filter(i=>matches(i)&&(readiness==='all'||i.readiness===readiness)&&(!mode||i.mode===mode)&&matchesDifficulty(i,difficulty))||[];
 const question=items.find(i=>i.id===selected);
 const questionIndex=group&&question?group.questions.findIndex(i=>i.id===question.id):-1;
 const previousQuestion=group&&questionIndex>0?group.questions[questionIndex-1]:undefined;
 const nextQuestion=group&&questionIndex>=0&&questionIndex<group.questions.length-1?group.questions[questionIndex+1]:undefined;
 useEffect(()=>{if(selected)window.scrollTo({top:0,behavior:'smooth'})},[selected]);
 async function back(skipGuard=false){if(!skipGuard&&!leaveGuard.current())return;setSelected('');try{await reload()}catch(e){setNotice((e as Error).message)}}
 function openSeries(id:string){if(query&&groups.find(g=>g.id===id)?.title.includes(query))setQuery('');setSeries(id);setSelected('');setMode('');setDifficulty('');setReadiness('ready')}
 return <><div className="page-heading"><div><div className="eyebrow">CTF · LEARNING SERIES</div><h1>{group?.title||'CTF 系列練習'}</h1><p>{group?.description||'先選一個主題，再沿著由易到難的順序練習。'}</p></div></div>
 {(error||notice)&&<p role="alert">{error||notice}</p>}
 {!items.length&&!error&&<p className="library-panel">CTF 題庫目前限 YH 個人帳號使用。</p>}
 {items.length>0&&<>
 <div className="series-breadcrumb"><button onClick={()=>{if(!leaveGuard.current())return;setSeries('');setSelected('');setQuery('');setDifficulty('');reload().catch(e=>setNotice(e.message))}}>全部系列</button>{group&&<><span>／</span><button onClick={()=>back()}>{group.title}</button></>}{question&&<span>／ {question.title}</span>}</div>
 {!question&&<div className="library-filters"><input aria-label="搜尋題目或年度" placeholder="搜尋題名、年度或賽事" value={query} onChange={e=>setQuery(e.target.value)}/>{group&&<><select aria-label="難度分級" value={difficulty} onChange={e=>setDifficulty(e.target.value)}>{difficultyOptions.map(([k,v])=><option key={k||'all'} value={k}>{v}</option>)}</select><select aria-label="作答條件" value={readiness} onChange={e=>setReadiness(e.target.value)}><option value="ready">資料備齊，可開始分析</option><option value="setup">需先啟動已驗證沙盒</option><option value="blocked">尚未可作答</option><option value="all">全部（含未就緒題目）</option></select><select aria-label="環境需求" value={mode} onChange={e=>setMode(e.target.value)}><option value="">所有環境需求</option>{Object.entries(modeLabels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></>}</div>}
 {!group?<><div className="series-grid">{groups.filter(g=>!query||g.questions.some(matches)||g.title.includes(query)).map(g=>{
  const ready=g.questions.filter(i=>i.readiness==='ready').length,done=g.questions.filter(completed).length,setup=g.questions.filter(i=>i.readiness==='setup').length;
  return <button className="series-card" key={g.id} onClick={()=>openSeries(g.id)}><span className="subject-en">{g.id.toUpperCase()} · {g.questions.length} 題</span><h2>{g.title}</h2><p>{g.description}</p><div className="series-availability"><span>{ready} 題資料備齊</span>{setup>0&&<span>{setup} 題需沙盒</span>}</div><progress max={g.questions.length} value={done} aria-label={g.title+'完成進度'}/><div className="card-footer"><span>{done} / {g.questions.length} 已完成（含自評）</span><span>進入系列 →</span></div>{query&&<small>{g.questions.filter(matches).length} 題符合搜尋</small>}</button>
 })}</div><details className="library-panel"><summary>難度排序與練習方式</summary><p>每個系列由入門、基礎、中階、進階到挑戰排序，沒有可靠資料的題目放在最後。優先採原作者的難度；固定配分只作估計並加註來源，動態配分不當作難度。</p><p>選擇系列後，先練習資料備齊的題目。互動服務與未就緒題目另有篩選，環境狀態不會被當成難度。進度沿用原本的旗標與自評紀錄。</p></details><details className="library-panel"><summary>CSAW 五日練習安排</summary><ol><li>第 1 天：密碼學系列入門題，先練習 30 分鐘再看解答。</li><li>第 2 天：數位鑑識系列，練習檔案辨識與證據整理。</li><li>第 3 天：Web 安全系列，先準備已驗證的隔離環境。</li><li>第 4 天：逆向工程與二進位利用系列，依可用環境挑題。</li><li>第 5 天：跨三個系列進行 90 分鐘模擬，整理卡點與筆記。</li></ol></details></>:question?<><p className="series-position">系列第 {question.series_position} / {group.questions.length} 題 · {difficultyLabel(question)}</p>{renderDetail(question,()=>back(true),guard=>{leaveGuard.current=guard})}<nav className="series-navigation" aria-label="系列題目導覽"><button disabled={!previousQuestion} onClick={()=>previousQuestion&&leaveGuard.current()&&setSelected(previousQuestion.id)}>← 上一題{previousQuestion&&<span>{previousQuestion.title}</span>}</button><button className="primary" disabled={!nextQuestion} onClick={()=>nextQuestion&&leaveGuard.current()&&setSelected(nextQuestion.id)}>下一題 →{nextQuestion&&<span>{nextQuestion.title}</span>}</button></nav></>:<>
 <section className="series-summary"><strong>{group.questions.filter(completed).length} / {group.questions.length} 已完成</strong><span>{visible.length} 題符合目前條件 · 由易到難排序</span><progress max={group.questions.length} value={group.questions.filter(completed).length} aria-label="系列完成進度"/></section>
 <p className="series-explanation">「估計」來自原賽事固定配分，跨年度不一定等難；待評級題放在最後。點開難度說明可查看依據。</p>
 {visible.length===0&&<div className="library-panel"><p>目前條件沒有題目。這個系列仍有 {group.questions.filter(i=>i.readiness==='setup').length} 題需啟動沙盒、{group.questions.filter(i=>i.readiness==='blocked').length} 題尚未就緒。</p><button onClick={()=>{setReadiness('all');setMode('');setDifficulty('')}}>查看系列所有題目</button></div>}
 <div className="series-question-list">{visible.map((i,index)=>{
  const previous=visible[index-1];const newLevel=!previous||previous.difficulty?.rank!==i.difficulty?.rank;
  return <React.Fragment key={i.id}>{newLevel&&<h2 className="series-level">{i.difficulty?.rank===99?'難度待評':`難度 ${i.difficulty?.rank??'—'} · ${({1:'入門',2:'基礎',3:'中階',4:'進階',5:'挑戰'} as Record<number,string>)[i.difficulty?.rank||99]||'待評級'}`}</h2>}<article className="series-question" data-difficulty-rank={i.difficulty?.rank??99}><span className="series-number">{String(i.series_position).padStart(2,'0')}</span><div className="series-question-main"><h3><button onClick={()=>setSelected(i.id)}>{i.title}</button></h3><p>{i.collection} · {i.year} · {modeLabels[i.mode||'offline']} · {i.readiness_label}</p><div className="series-question-tags"><span className="difficulty-badge">{difficultyLabel(i)}</span><span>{i.progress?.solved?'已解出':i.progress?.status==='done'?'已自評完成':i.progress?.status==='working'?'練習中':'尚未開始'}</span>{Boolean(i.progress?.revealed)&&<span>已看解答</span>}<details><summary>難度依據</summary><p>{i.difficulty?.explanation||'尚無評級資料'}</p></details></div></div><button className="series-open" onClick={()=>setSelected(i.id)}>{i.readiness==='blocked'?'查看缺漏':i.readiness==='setup'?'準備環境':i.progress?.status==='working'?'繼續練習':'開始練習'} →</button></article></React.Fragment>
 })}</div></>}
 </>}
 </>;
}
