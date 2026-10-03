import React, {useEffect,useState} from 'react';
import Markdown from 'react-markdown';
type Api=(p:string,i?:RequestInit)=>Promise<any>;
type Summary={id:string;title:string;content:string;concepts:string[];sources:string[];created:number};
export function Mcp({api}:{api:Api}){
 const [rows,setRows]=useState<Summary[]>([]),[error,setError]=useState(''),[next,setNext]=useState<number|null>(null),[copied,setCopied]=useState(false);
 const endpoint='https://nex11.me/study/mcp';
 async function load(offset=0){try{const r=await api('/learning-summaries?offset='+offset);setRows(old=>offset?[...old,...r.items]:r.items);setNext(r.next_offset);setError('')}catch(e){setError((e as Error).message)}}
 useEffect(()=>{load()},[]);
 return <><div className="page-heading"><div><div className="eyebrow">STUDY MCP</div><h1>AI 連接與學習摘要</h1><p>讓 AI 讀取你的學習資訊，在對話中自由安排學習。</p></div></div>
 <section className="library-panel"><h2>連接 ChatGPT</h2><p>在 ChatGPT 啟用開發者模式，新增自訂 MCP 連接，填入以下網址並選擇 OAuth 授權。</p><label>MCP 網址<input aria-label="MCP 網址" readOnly value={endpoint}/></label><button onClick={async()=>{try{await navigator.clipboard.writeText(endpoint);setCopied(true)}catch{setError('無法複製，請手動選取網址。')}}}>{copied?'已複製':'複製網址'}</button><p>使用 nex11 帳號登入授權。AI 可讀取你有權限的題庫、教材、CTF、筆記與學習紀錄，也可新增學習摘要；私人內容仍依帳號權限限制。</p><p>這個連接不提供筆記修改、作答／旗標提交或沙盒執行。教學與摘要整理由 AI 負責。</p><p>若看不到自訂連接選項，請確認 ChatGPT 帳號或工作區的開發者模式權限。<a href="https://developers.openai.com/plugins/deploy/connect-chatgpt" target="_blank" rel="noreferrer">官方連接說明</a></p><p>例如：「讀取我的學習資料，陪我理解 RSA，並把這次討論重點存成學習摘要。」</p></section>
 <section className="library-panel"><h2>對話學習摘要</h2><button onClick={()=>load()}>重新整理摘要</button>{error&&<p role="alert">{error}</p>}{!rows.length&&!error&&<p>尚無摘要。連接 AI 後，AI 可將整理好的學習內容儲存在這裡。</p>}{rows.map(r=><article key={r.id}><h3>{r.title}</h3><small>{new Date(r.created*1000).toLocaleString()} · {r.concepts.join('、')}</small><Markdown skipHtml components={{img:({alt})=><span>[圖片：{alt}]</span>}}>{r.content}</Markdown>{r.sources.length>0&&<p>來源：{r.sources.join('、')}</p>}</article>)}{next!==null&&<button onClick={()=>load(next)}>載入更多摘要</button>}</section></>;
}
