import React, { useEffect, useRef, useState } from 'react';
import Markdown from 'react-markdown';
import { requestWithTimeout } from './request';
import {
  Check,
  Copy,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  BookOpen,
} from 'lucide-react';

type Api = (p: string, i?: RequestInit) => Promise<any>;
type Summary = {
  id: string;
  title: string;
  content: string;
  concepts: string[];
  sources: string[];
  created: number;
};

const ENDPOINT = 'https://nex11.me/study/mcp';
const EXAMPLE_PROMPT =
  '把我的 RSA 筆記整理成分類，補上相關筆記連結，並把重複內容整合成一篇筆記。';

export function Mcp({ api }: { api: Api }) {
  const [rows, setRows] = useState<Summary[]>([]);
  const [error, setError] = useState('');
  const [next, setNext] = useState<number | null>(null);
  const [copiedUrl, setCopiedUrl] = useState(false);
  const [copiedPrompt, setCopiedPrompt] = useState(false);
  const [loading, setLoading] = useState(false);
  const inFlight = useRef(false);
  const alive = useRef(true);
  const copyTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  async function load(offset = 0) {
    if (inFlight.current) return;
    inFlight.current = true;
    setLoading(true);
    setError('');
    try {
      const r = await requestWithTimeout(api, '/learning-summaries?offset=' + offset);
      if (!alive.current) return;
      setRows((old) => {
        const merged = offset ? [...old, ...r.items] : r.items;
        const ids = new Set<string>();
        return merged.filter((row: Summary) => {
          if (ids.has(row.id)) return false;
          ids.add(row.id);
          return true;
        });
      });
      setNext(r.next_offset);
    } catch (e) {
      if (alive.current) setError((e as Error).message);
    } finally {
      inFlight.current = false;
      if (alive.current) setLoading(false);
    }
  }

  useEffect(() => {
    alive.current = true;
    void load();
    return () => {
      alive.current = false;
      Object.values(copyTimers.current).forEach(clearTimeout);
    };
  }, []);

  async function copyValue(key: string, value: string, setter: (v: boolean) => void) {
    try {
      await navigator.clipboard.writeText(value);
      setter(true);
      if (copyTimers.current[key]) clearTimeout(copyTimers.current[key]);
      copyTimers.current[key] = setTimeout(() => setter(false), 1800);
    } catch {
      setError('無法自動複製，請手動選取文字複製。');
    }
  }

  return (
    <div className="mcp-page">
      <div className="page-heading">
        <div>
          <div className="eyebrow">STUDY MCP</div>
          <h1>AI 連接與學習摘要</h1>
          <p>透過 OAuth 安全授權，讓 AI 讀取你的學習進度、整理筆記並同步對話摘要。</p>
        </div>
      </div>

      <section className="library-panel mcp-panel">
        <div className="mcp-card-head">
          <div>
            <h2>連接 ChatGPT 與相容 MCP 客戶端</h2>
            <p className="mcp-subtitle">完成以下三個步驟，即可在對話中直接存取 Study 與筆記庫。</p>
          </div>
          <a
            className="mcp-doc-link"
            href="https://developers.openai.com/plugins/deploy/connect-chatgpt"
            target="_blank"
            rel="noreferrer"
          >
            <span>官方連接說明</span>
            <ExternalLink size={14} aria-hidden="true" />
          </a>
        </div>

        <ol className="mcp-steps" aria-label="設定步驟">
          <li>
            <span className="mcp-step-num" aria-hidden="true">1</span>
            <div>
              <strong>啟用開發者模式</strong>
              <p>在 ChatGPT 設定中確認工作區或帳號已開啟開發者模式，並選擇新增自訂 MCP 連接。</p>
            </div>
          </li>
          <li>
            <span className="mcp-step-num" aria-hidden="true">2</span>
            <div>
              <strong>填入 Study MCP 連線網址</strong>
              <p>驗證方式選擇 <strong>OAuth</strong>，將下方端點貼上並儲存。</p>
            </div>
          </li>
          <li>
            <span className="mcp-step-num" aria-hidden="true">3</span>
            <div>
              <strong>使用 nex11 帳號登入授權</strong>
              <p>授權後即可讀取學習紀錄、新增摘要；若需整理筆記，請一併勾選筆記管理權限。</p>
            </div>
          </li>
        </ol>

        <div className="mcp-endpoint-block">
          <label htmlFor="study-mcp-endpoint">MCP 連線網址</label>
          <div className="mcp-endpoint-row">
            <input
              id="study-mcp-endpoint"
              className="mcp-endpoint-input"
              readOnly
              value={ENDPOINT}
              onFocus={(e) => e.currentTarget.select()}
            />
            <button
              type="button"
              className={`mcp-copy-btn${copiedUrl ? ' is-copied' : ''}`}
              aria-live="polite"
              onClick={() => copyValue('url', ENDPOINT, setCopiedUrl)}
            >
              {copiedUrl ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}
              <span>{copiedUrl ? '已複製' : '複製網址'}</span>
            </button>
          </div>
        </div>

        <div className="mcp-meta-grid">
          <div className="mcp-meta-card">
            <div className="mcp-meta-title">
              <BookOpen size={15} aria-hidden="true" />
              <span>可存取內容</span>
            </div>
            <p>依你的帳號權限讀取題庫、教材、CTF、筆記與學習紀錄，並可新增對話學習摘要。</p>
            <div className="mcp-chip-row">
              <span className="mcp-chip">題庫與紀錄</span>
              <span className="mcp-chip">學習摘要</span>
              <span className="mcp-chip">權限隔離</span>
            </div>
          </div>

          <div className="mcp-meta-card">
            <div className="mcp-meta-title">
              <ShieldCheck size={15} aria-hidden="true" />
              <span>筆記管理與版本保護</span>
            </div>
            <p>支援新增、編輯、分類、建立連結、搬移、垃圾桶與還原，以及固定 ID 遷移預覽。每次修改會檢查版本，避免覆蓋同時編輯。</p>
            <p className="mcp-note-hint">既有連接若要使用筆記整理功能，請重新授權筆記管理權限。</p>
          </div>
        </div>

        <div className="mcp-prompt-card">
          <div className="mcp-prompt-head">
            <span className="mcp-prompt-label">
              <Sparkles size={14} aria-hidden="true" />
              試試這樣問 AI
            </span>
            <button
              type="button"
              className="mcp-prompt-copy"
              aria-live="polite"
              onClick={() => copyValue('prompt', EXAMPLE_PROMPT, setCopiedPrompt)}
            >
              {copiedPrompt ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
              <span>{copiedPrompt ? '已複製' : '複製範例'}</span>
            </button>
          </div>
          <blockquote>「{EXAMPLE_PROMPT}」</blockquote>
        </div>
      </section>

      <section className="library-panel mcp-panel">
        <div className="mcp-summary-head">
          <div>
            <h2>對話學習摘要</h2>
            <p className="mcp-subtitle">由 AI 整理並儲存在你帳號下的重點筆記。</p>
          </div>
          <button type="button" className="mcp-refresh-btn" onClick={() => load()} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'is-spinning' : ''} aria-hidden="true" />
            <span>{loading ? '載入中…' : '重新整理摘要'}</span>
          </button>
        </div>

        {error && (
          <p role="alert" className="mcp-error">
            {error}
          </p>
        )}

        {!rows.length && !error && (
          <div className="mcp-empty">
            <Sparkles size={20} aria-hidden="true" />
            <strong>尚無學習摘要</strong>
            <p>連接 AI 後，請它把討論整理成學習摘要並儲存，內容就會出現在這裡。</p>
          </div>
        )}

        <div className="mcp-summary-list">
          {rows.map((r) => (
            <article key={r.id} className="mcp-summary-item">
              <div className="mcp-summary-meta">
                <h3>{r.title}</h3>
                <small>{new Date(r.created * 1000).toLocaleString()}</small>
              </div>
              {r.concepts.length > 0 && (
                <div className="mcp-chip-row">
                  {r.concepts.map((c) => (
                    <span key={c} className="mcp-chip">{c}</span>
                  ))}
                </div>
              )}
              <div className="mcp-summary-body">
                <Markdown
                  skipHtml
                  components={{ img: ({ alt }) => <span>[圖片：{alt || '未提供說明'}]</span> }}
                >
                  {r.content}
                </Markdown>
              </div>
              {r.sources.length > 0 && (
                <p className="mcp-summary-sources">來源：{r.sources.join('、')}</p>
              )}
            </article>
          ))}
        </div>

        {next !== null && (
          <div className="mcp-load-more">
            <button type="button" className="mcp-refresh-btn" onClick={() => load(next)} disabled={loading}>
              載入更多摘要
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
