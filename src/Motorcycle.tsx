import React, {useEffect, useState} from 'react';
import './motorcycle.css';

type Weakness = {concept:string;wrong:number;uncertain:number;items:{number:string;stem:string;explanation:string;unanswered:boolean;question_id:string}[]};
type Paper = {id:string;stage:'diagnostic'|'adaptive'|'reinforcement';completed:boolean;count:number;answered:number;score?:number;uncertain?:number;weaknesses?:Weakness[];verification?:boolean;reached?:boolean;target_count?:number;target_rate?:number|null;general_count?:number;general_rate?:number|null};
type Progress = {sessions:Paper[];bank_count:number;official_url:string;video_url:string;video_verified:boolean};
type Api = (path:string,init?:RequestInit)=>Promise<any>;
const titles = {diagnostic:'第一份 · 診斷',adaptive:'第二份 · 弱點補強',reinforcement:'追加 · 10 題補強'};

export function Motorcycle({api}:{api:Api}) {
  const [data,setData]=useState<Progress|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function load(){try{setError('');setData(await api('/motorcycle/progress'));}catch(e){setError((e as Error).message);}}
  useEffect(()=>{void load();},[]);
  async function start(stage:Paper['stage'],source?:string){
    setBusy(true);setError('');
    try {const s=await api('/motorcycle/sessions',{method:'POST',body:JSON.stringify({stage,source_diagnostic:source})});location.hash='session/'+s.id;}
    catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  const diagnostic=data?.sessions.find(s=>s.stage==='diagnostic');
  const adaptive=data?.sessions.find(s=>s.stage==='adaptive');
  const open=data?.sessions.find(s=>!s.completed);
  const last=[...(data?.sessions||[])].reverse().find(s=>s.completed);
  return <div className="motorcycle-page">
    <section className="motorcycle-hero">
      <span className="motorcycle-eyebrow">機車筆試 · 以及格為目標</span>
      <h1>先找弱點，再把分數補起來。</h1>
      <p>先做 50 題，看懂錯題與不確定的觀念，再做一份為你安排的 50 題。不用從頭刷完整個題庫。</p>
      <ol className="motorcycle-steps"><li><strong>01</strong> 診斷 50 題</li><li><strong>02</strong> 看懂弱點</li><li><strong>03</strong> 換題驗收 50 題</li></ol>
      {data && <div className="actions">
        {open ? <a className="primary" href={'#session/'+open.id}>繼續{titles[open.stage]} · {open.count} 題</a>
          : !diagnostic ? <button className="primary" disabled={busy||data.bank_count<50} onClick={()=>void start('diagnostic')}>開始 50 題診斷</button>
          : !adaptive ? <button className="primary" disabled={busy} onClick={()=>void start('adaptive',diagnostic.id)}>開始第二份 50 題</button>
          : <button className="secondary" disabled={busy} onClick={()=>void start('reinforcement',diagnostic.id)}>再補 10 題弱點</button>}
        <a className="secondary" href={data.official_url} target="_blank" rel="noreferrer">官方模擬考</a>
        <a className="secondary" href={data.video_url} target="_blank" rel="noreferrer">危險感知影片練習</a>
      </div>}
      <p className="motorcycle-small">官方及格標準 85 分；本站練習目標 90 分，預留失誤空間。題數與達標不代表保證考過。</p>
    </section>
    {error && <div className="notice error" role="alert">{error} <button onClick={()=>void load()}>重新載入</button></div>}
    {!data && !error && <p role="status">正在讀取準備進度…</p>}
    {data && <>
      <div className="notice">已收錄 {data.bank_count} 題可練習原題。影片尚未在本站驗收，請另外完成官方危險感知練習；本站結果不代表涵蓋完整正式考試。</div>
      {!!last && <section className="panel motorcycle-next" aria-label="準備狀態">
        <h2>{adaptive?.reached ? '達本站練習目標' : adaptive?.completed ? '還有幾個觀念需要補強' : '診斷完成，先看弱點再做第二份'}</h2>
        <p>{adaptive?.reached ? '第二份達 90 分、不確定題不超過 5 題，弱點題達 80%（若有）。接著用官方模擬考與影片檢查剩餘範圍。'
          : adaptive?.completed ? '優先看下面的錯題與不確定觀念，再補 10 題。第二份是依弱點安排，分數不等於正式考試通過率。'
          : (diagnostic?.score||0)>=90&&(diagnostic?.uncertain||0)<=5 ? '第一份已達練習門檻，第二份會全面覆蓋不同觀念，使用未做過的原題驗收。'
          : '第二份優先安排 30 題弱點變化題，加上 20 題跨主題檢查；弱點題不足時以其他未見題補齊。'}</p>
      </section>}
      <div className="motorcycle-results">
        {data.sessions.map((paper,index)=><section className="panel" key={paper.id}>
          <div className="motorcycle-paper-title"><h2>{titles[paper.stage]}{paper.verification?' · 全面驗收':''}</h2><a href={'#session/'+paper.id}>{paper.completed?'查看作答與檢討':'繼續作答'}</a></div>
          {paper.completed ? <>
            <div className="motorcycle-scores"><div><strong>{paper.score}</strong><span>分 · 未答計入缺口</span></div><div><strong>{paper.uncertain}</strong><span>題不確定／猜的</span></div></div>
            {paper.stage!=='diagnostic' && <p>弱點題 {paper.target_count} 題 · 正確率 {paper.target_rate==null?'無指定弱點':paper.target_rate+'%'}；跨主題 {paper.general_count} 題 · 正確率 {paper.general_rate==null?'—':paper.general_rate+'%'}</p>}
            {paper.weaknesses?.length ? <><h3>需要補的觀念</h3><p>先看錯最多的項目。展開後比對題意與正確選項，尤其留意反向問法。</p>{paper.weaknesses.map(w=><details key={w.concept} open={index===data.sessions.length-1&&paper.weaknesses?.length===1}>
              <summary>{w.concept} · 錯／未答 {w.wrong} 題 · 不確定 {w.uncertain} 題</summary>
              {w.items.map(item=><article className="motorcycle-explanation" key={item.question_id}><strong>原題 {item.number}{item.unanswered?' · 未作答':''}</strong><p>{item.stem}</p><p className="motorcycle-rule">{item.explanation}</p><a href={'#session/'+paper.id+(item.unanswered?'':'/'+item.question_id)}>到整份檢討查看選項與附圖</a></article>)}
            </details>)}</> : <p>這份沒有答錯或標記不確定的題目。</p>}
          </> : <p>共 {paper.count} 題。答案會自動保存，整份交卷後才顯示診斷。</p>}
        </section>)}
      </div>
      <p className="motorcycle-small">題源：<a href="https://www.thb.gov.tw/News_Download.aspx?n=82" target="_blank" rel="noreferrer">公路局機車題庫 115.1</a>。解說由本站整理，答案依官方原題；抽題為本站觀念覆蓋策略，非官方出題比例。</p>
    </>}
  </div>;
}
