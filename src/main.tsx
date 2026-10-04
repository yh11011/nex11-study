import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowLeft,
  BookOpen,
  ChartNoAxesCombined,
  History,
  House,
  LogOut,
  RotateCcw,
  Check,
  ChevronRight,
  Expand,
  Leaf,
  Atom,
  FlaskConical,
  Calculator,
  Bookmark,
  Clock,
  CheckCircle2,
  AlertCircle,
  X,
  Languages,
  BookMarked,
  Globe2,
  Landmark,
  Scale,
  Code2,
} from "lucide-react";
import katex from "katex";
import "katex/dist/katex.min.css";
import "./style.css";
import { Library } from "./Library";
const Notes = React.lazy(() => import("./Notes").then(m => ({default:m.Notes})));
import { Mcp } from "./Mcp";

type Question = {
  id: string;
  source_id: string;
  subject: string;
  year: number;
  exam?: number;
  number: string;
  kind: string;
  concept: string;
  body: string;
  options: string[];
  images: string[];
  page: number;
  source: string;
};
type Work = {
  answer: string | string[];
  note: string;
  confidence: string;
  elapsed: number;
  revision: number;
};
type Attempt = {
  id: string;
  question_id: string;
  session_id: string;
  question: Question;
  answer: string | string[];
  note: string;
  confidence: string;
  method: string;
  result: string;
  reference: string;
  reference_images: string[];
  created: number;
  elapsed: number;
  reason: string;
};
type Session = {
  id: string;
  cursor?: string;
  questions: Question[];
  drafts: Record<string, Work>;
  attempts: Attempt[];
  filters: { subject: string };
};
type Summary = {
  id: string;
  questions: string[];
  filters: { subject: string };
  submitted: number;
  created: number;
};
type Group = {
  subject: string;
  concept: string;
  total: number;
  correct: number;
  rate: number | null;
  state: string;
  self: Record<string, number>;
  uncertain: number;
};
type Analytics = {
  unique: number;
  attempts: number;
  correct: number;
  auto_total: number;
  review: number;
  pending: number;
  improved: number;
  groups: Group[];
  reasons: Record<string, number>;
};
type Catalog = {
  subjects: {
    name: string;
    ready: number;
    pending: number;
    concepts: string[];
    exams: number[];
    years: number[];
  }[];
  years: number[];
};
const labels: Record<string, string> = {
  single: "單選題",
  multiple: "多選題",
  written: "非選／填充題",
  correct: "答對",
  wrong: "答錯",
  partial: "部分正確",
  pending: "待自評",
  sure: "確定",
  unsure: "不確定",
  guess: "猜的",
  concept: "觀念不熟",
  calculation: "計算失誤",
  reading: "看錯題目",
  start: "不知道怎麼開始",
  other: "其他",
};
const emptyAnalytics: Analytics = {
  unique: 0,
  attempts: 0,
  correct: 0,
  auto_total: 0,
  review: 0,
  pending: 0,
  improved: 0,
  groups: [],
  reasons: {},
};
const subjectIcons: Record<string, typeof Calculator> = {
  國語文: BookMarked,
  英語文: Languages,
  "數學 A": Calculator,
  "數學 B": Calculator,
  物理: Atom,
  化學: FlaskConical,
  地科: Globe2,
  歷史: Landmark,
  公民: Scale,
  APCS: Code2,
};
const subjectCopy: Record<string, { en: string; description: string }> = {
  國語文: { en: "CHINESE", description: "國學常識、閱讀理解與文學素養" },
  英語文: { en: "ENGLISH", description: "字彙、文法、克漏字與閱讀理解" },
  "數學 A": { en: "MATHEMATICS A", description: "三角函數、弧度量與幾何" },
  "數學 B": { en: "MATHEMATICS B", description: "三角函數、圖形與生活應用" },
  物理: { en: "PHYSICS", description: "直線運動、拋體與力的平衡" },
  化學: { en: "CHEMISTRY", description: "化學反應、反應熱與物質分離" },
  地科: { en: "EARTH SCIENCE", description: "地質、大氣、海洋與天文觀測" },
  歷史: { en: "HISTORY", description: "古代文明、宗教與世界史發展" },
  公民: { en: "CIVICS", description: "憲法、人權、政府體制與法律" },
  APCS: { en: "PROGRAMMING", description: "程式識讀、演算法與資料結構" },
};
function yearLabel(year: number, subject?: string) {
  return subject === "APCS" || !year ? "APCS 類型練習" : `${year} 學年度`;
}
function navigate(path: string) {
  location.hash = path;
}
function math(text: string) {
  return text.split(/(\$[^$]+\$)/g).map((s, i) =>
    s.startsWith("$") ? (
      <span
        key={i}
        dangerouslySetInnerHTML={{
          __html: katex.renderToString(s.slice(1, -1), {
            throwOnError: false,
            trust: false,
          }),
        }}
      />
    ) : (
      <React.Fragment key={i}>{s}</React.Fragment>
    ),
  );
}
function formatAnswer(a: string | string[]) {
  return Array.isArray(a) ? a.join("、") : a;
}
function App() {
  const [token, setToken] = useState(localStorage.getItem("study_token") || "");
  const [route, setRoute] = useState(location.hash.slice(1) || "home");
  const [access,setAccess]=useState<{gsat:boolean;ctf:boolean}|null>(null);
  const [account,setAccount]=useState<{username:string;role:string}|null>(null);
  const [catalog, setCatalog] = useState<Catalog | null>(null),
    [stats, setStats] = useState<Analytics>(emptyAnalytics),
    [sessions, setSessions] = useState<Summary[]>([]);
  const [error, setError] = useState(""),
    [expired, setExpired] = useState(false),
    [refresh, setRefresh] = useState(0);
  let uid = "";
  try {
    uid = JSON.parse(
      decodeURIComponent(
        escape(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))),
      ),
    ).sub;
  } catch {}
  const api = async (path: string, init: RequestInit = {}) => {
    const r = await fetch("/study/api" + path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? {Authorization: `Bearer ${token}`} : {}),
        ...init.headers,
      },
    });
    const body = await r.json().catch(() => ({ detail: "伺服器回應異常" }));
    if (!r.ok) {
      if (r.status === 401) {
        setExpired(true);
      }
      throw new Error(
        typeof body.detail === "string" ? body.detail : "請確認輸入內容",
      );
    }
    return body;
  };
  useEffect(() => {
    const fn = () => setRoute(location.hash.slice(1) || "home");
    addEventListener("hashchange", fn);
    return () => removeEventListener("hashchange", fn);
  }, []);
  useEffect(() => {
    if (!token) return;
    let alive = true;
    Promise.all([api("/catalog"), api("/analytics"), api("/sessions"),api("/access"),api("/me")])
      .then(([c, a, s, permissions, me]) => {
        if (alive) {
          setCatalog(c);
          setAccess(permissions);setAccount(me);
          setStats(a);
          setSessions(s);
          setError("");
        }
      })
      .catch((e) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [token, refresh]);
  const login = (t: string) => {
    localStorage.setItem("study_token", t);
    setToken(t);
    setAccess(null);setAccount(null);setCatalog(null);setStats(emptyAnalytics);setSessions([]);
    if(location.hash==="#login")navigate("home");
    setExpired(false);
    setError("");
    setRefresh((v) => v + 1);
  };
  const logout = () => {
    localStorage.removeItem("study_token");
    setToken("");
    setAccess(null);setAccount(null);
    setCatalog(null);
    setStats(emptyAnalytics);
    setSessions([]);
    navigate("home");
  };
  const updated = () => setRefresh((v) => v + 1);
  const editor = location.pathname.replace(/\/$/, "") === "/study/editor";
  const active = editor && route !== "login" ? "notes" : route.split("/")[0];
  return (
    <div className={editor ? "shell editor-shell" : "shell"}>
      <aside className="sidebar">
        <a className="brand" href="#home">
          <span className="brand-icon">
            s<span>•</span>
          </span>
          <span>
            Study<span className="brand-dot">.</span>
          </span>
        </a>
        <div className="workspace-label">你的學習空間</div>
        <nav>
          {[
            ["home", "學習首頁", House],
            ["practice", "段考練習", BookOpen],
            ["gsat", "學測", BookMarked],
            ["information", "資訊類", Code2],
            ["notes", "Markdown 筆記", BookMarked],
            ["mcp", "AI 連接與摘要", Globe2],
            ["review", "錯題複習", RotateCcw],
            ["analytics", "學習分析", ChartNoAxesCombined],
            ["history", "作答紀錄", History],
          ].filter(([p]) => p !== "gsat" || access?.gsat).map(([p, l, I]) => {
            const Icon = I as typeof House;
            return (
              <a
                key={String(p)}
                className={active === p ? "active" : ""}
                href={"#" + p}
              >
                <Icon size={19} />
                {String(l)}
                {p === "review" && stats.review > 0 && (
                  <span className="nav-count">{stats.review}</span>
                )}
              </a>
            );
          })}
          {import.meta.env.VITE_EXAM_VOCABULARY_ENABLED === "true" && (
            <a href="https://word.nex11.me/exam-vocabulary">
              <BookOpen size={19} />
              英文生字
            </a>
          )}
        </nav>
        <div className="sidebar-bottom">
          <div className="scope">
            <Leaf size={18} />
            <div>
              專注當下的進度<small>段考 · 學測 · 資訊</small>
            </div>
          </div>
          <p>每一道題，向前一步。</p>
          {token && (
            <button className="logout" onClick={logout}>
              <LogOut size={16} /> 登出帳號
            </button>
          )}
        </div>
      </aside>
      <main>
        <header className="topbar">
          <span>
            學習系統 <span className="slash">/</span>{" "}
            {active === "session"
              ? "練習中"
              : (
                  {
                    home: "學習首頁",
                    practice: "開始練習",
                    review: "錯題複習",
                    analytics: "學習分析",
                    history: "作答紀錄",
                    mcp: "AI 連接與摘要",
                    notes: editor ? "筆記工作區" : "知識庫",
                  } as Record<string, string>
                )[active] || "Study"}
          </span>
          <span className="term-tag">
            {account ? `${account.username} · ${account.role === "admin" ? "管理員" : "nex11 帳號"}` : "nex11 帳號"}
            {token ? <button onClick={logout}>登出／切換帳號</button> : <a href="#login">登入</a>}
          </span>
        </header>
        {!token || active === "login" ? (
          <Login onLogin={login} />
        ) : (
          <div className="content">
            {error && (
              <div className="notice error" role="alert">
                {error} <button onClick={updated}>重試</button>
              </div>
            )}
            {active === "gsat" && (access?.gsat ? <Library key={token+"gsat"} track="gsat" api={api} token={token}/> : <p>此帳號沒有可存取的學測資料。</p>)}
            {active === "ctf" && <Library key={token+"ctf"} track="ctf" api={api} token={token} />}
            {active === "mcp" && <Mcp key={uid} api={api} />}
            {active === "notes" && <React.Suspense fallback={<p>正在載入筆記工作區…</p>}><Notes key={uid} api={api} uid={uid} editor={editor} /></React.Suspense>}
            {active === "information" && <><h1>資訊類</h1><div className="subject-grid"><button className="subject-card" onClick={() => navigate("practice/APCS")}><h2>APCS</h2><p>程式識讀、演算法與資料結構</p></button><button className="subject-card" onClick={() => navigate("ctf")}><h2>CTF</h2><p>CSAW 題庫、旗標驗證與五日練習</p></button></div></>}
            {active === "home" && (
              <Home stats={stats} catalog={catalog} sessions={sessions} showGsat={Boolean(access?.gsat)} />
            )}
            {(active === "practice" || active === "review") && (
              <Practice
                catalog={catalog}
                api={api}
                mode={active === "review" ? "review" : "practice"}
                route={route}
              />
            )}
            {active === "session" && (
              <SessionPage
                key={uid+"/"+route.split("/")[1]}
                sid={route.split("/")[1]}
                token={token}
                uid={uid}
                api={api}
                updated={updated}
              />
            )}
            {active === "analytics" && (
              <Analysis stats={stats} catalog={catalog} />
            )}
            {active === "history" && <HistoryPage api={api} />}
          </div>
        )}
      </main>
      {expired && (
        <div className="modal-backdrop">
          <div className="modal">
            <h2>重新登入，接著練習</h2>
            <p>登入已過期。這次的草稿仍保留在原帳號中。</p>
            <Login onLogin={login} compact />
          </div>
        </div>
      )}
    </div>
  );
}
function Login({
  onLogin,
  compact = false,
}: {
  onLogin: (t: string) => void;
  compact?: boolean;
}) {
  const [name, setName] = useState(""),
    [password, setPassword] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/study/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username_or_email: name, password }),
      });
      const b = await r.json();
      if (!r.ok) throw new Error(b.detail || "登入失敗");
      onLogin(b.access_token);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className={compact ? "login compact" : "login"}>
      {!compact && (
        <>
          <div className="eyebrow">A LITTLE PROGRESS, EVERY DAY</div>
          <h1>
            把練習，變成
            <br />
            <em>看得見的進步。</em>
          </h1>
          <p>
            從一道題開始，找到不熟悉的觀念。
            <br />
            你的每次作答，都會好好保存。
          </p>
        </>
      )}
      <form onSubmit={submit}>
        <h2>使用 nex11 帳號登入</h2>
        <label>
          帳號或 Email
          <input
            autoComplete="username"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </label>
        <label>
          密碼
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {busy ? "登入中…" : "進入 Study"} <ArrowRight size={17} />
        </button>
        <small>沿用你的 nex11 帳號，作答紀錄僅自己可見。</small>
      </form>
    </section>
  );
}
function Home({
  showGsat,
  stats,
  catalog,
  sessions,
}: {
  stats: Analytics;
  catalog: Catalog | null;
  sessions: Summary[];
  showGsat:boolean;
}) {
  const unfinished = sessions.find((s) => s.submitted < s.questions.length);
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">YOUR LEARNING JOURNEY</div>
          <h1>今天，往前一點點。</h1>
          <p>不急著做完所有題目，先把一個觀念弄懂。</p>
        </div>
        <div className="date-note">
          三大学習領域<span>按自己的目標前進</span>
        </div>
      </div>
      <div className="subject-grid learning-tracks">{[["practice","段考","台中一中歷屆試題 · 九科練習"],["gsat","學測","官方原卷 · 年度與科目"],["information","資訊類","APCS · CTF 競賽練習"]].filter(([p])=>p!=="gsat"||showGsat).map(([p,t,d])=><button className="subject-card" key={p} onClick={()=>navigate(p)}><h2>{t}</h2><p>{d}</p></button>)}</div>
      <section className="hero">
        <div>
          <span className="pill">專注練習 · 累積理解</span>
          <h2>
            {unfinished ? "接著上次的進度，繼續前進。" : "從一組小練習開始。"}
          </h2>
          <p>
            {unfinished
              ? `${unfinished.filters.subject} · 已完成 ${unfinished.submitted} / ${unfinished.questions.length} 題，草稿已為你保留。`
              : "九科題庫都準備好了。每次 10 題，逐步找到你的學習節奏。"}
          </p>
          <button
            className="primary"
            onClick={() =>
              navigate(unfinished ? "session/" + unfinished.id : "practice")
            }
          >
            {unfinished ? "繼續練習" : "開始今天的練習"}
            <ArrowRight size={18} />
          </button>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />
          <div className="paper paper-back" />
          <div className="paper">
            <span className="paper-label">ONE STEP AT A TIME</span>
            <div className="paper-line long" />
            <div className="paper-line" />
            <div className="paper-check">
              <Check size={26} />
            </div>
            <div className="paper-line long" />
            <div className="paper-line" />
          </div>
          <span className="spark s1">✦</span>
          <span className="spark s2">✦</span>
        </div>
      </section>
      <div className="stats-grid">
        {[
          [BookOpen, stats.unique, "已練習題目", "以不同題目計算"],
          [
            CheckCircle2,
            stats.auto_total
              ? Math.round((stats.correct / stats.auto_total) * 100) + "%"
              : "—",
            "首次正確率",
            `${stats.auto_total} 題自動判分`,
          ],
          [Bookmark, stats.review, "待複習題目", "錯題與不確定的題目"],
          [
            ChartNoAxesCombined,
            stats.improved,
            "重做後答對",
            "每一步進步都算數",
          ],
        ].map(([I, n, l, d]) => {
          const Icon = I as typeof BookOpen;
          return (
            <div className="stat" key={String(l)}>
              <Icon size={19} />
              <strong>{String(n)}</strong>
              <span>{String(l)}</span>
              <small>{String(d)}</small>
            </div>
          );
        })}
      </div>
      <div className="section-title">
        <h2>段考 · 選一科，開始練習</h2>
        <span>原始試卷核對 · 逐題保存紀錄</span>
      </div>
      <div className="subject-grid">
        {catalog?.subjects.filter(s => s.name !== "APCS").map((s, i) => {
          const Icon = subjectIcons[s.name] || BookOpen;
          const copy = subjectCopy[s.name] || {
            en: s.name,
            description: "高二上一段歷屆試題",
          };
          return (
            <button
              className={"subject-card subject-" + i}
              key={s.name}
              onClick={() => navigate("practice/" + s.name)}
            >
              <span className="subject-icon">
                <Icon size={24} />
              </span>
              <span className="subject-en">{copy.en}</span>
              <h3>{s.name}</h3>
              <p>{copy.description}</p>
              <div className="card-footer">
                <span>
                  {s.ready} 題可練習
                  {s.pending > 0 && <small> · {s.pending} 題待確認</small>}
                </span>
                <ArrowRight size={18} />
              </div>
            </button>
          );
        })}
      </div>
      <section className="bottom-note">
        <Leaf size={24} />
        <div>
          <h3>理解，比記住答案更重要。</h3>
          <p>
            首次作答與重做分開記錄。題數還不夠的觀念，會先標示「資料不足」。
          </p>
        </div>
        <a href="#analytics">
          看看學習分析 <ChevronRight size={16} />
        </a>
      </section>
    </>
  );
}
function Practice({
  catalog,
  api,
  mode,
  route,
}: {
  catalog: Catalog | null;
  api: Api;
  mode: string;
  route: string;
}) {
  const [subject, setSubject] = useState(
      decodeURIComponent(route.split("/")[1] || "數學 A"),
    ),
    [concept, setConcept] = useState(""),
    [selection, setSelection] = useState<"exam" | "concept">("exam"),
    [exam, setExam] = useState(""),
    [year, setYear] = useState(""),
    [count, setCount] = useState(10),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    setSubject(decodeURIComponent(route.split("/")[1] || "數學 A"));
    const routeConcept = decodeURIComponent(route.split("/")[2] || "");
    setConcept(routeConcept);
    setSelection(routeConcept || route.split("/")[1] === "APCS" ? "concept" : "exam");
  }, [route]);
  const subjectInfo = catalog?.subjects.find((s) => s.name === subject);
  const isApcs = subject === "APCS";
  const selectedExam = exam && subjectInfo?.exams.includes(Number(exam)) ? exam : "";
  async function start(recommended = false) {
    setBusy(true);
    setError("");
    try {
      const s = await api("/sessions", {
        method: "POST",
        body: JSON.stringify({
          subject,
          concept: selection === "concept" ? concept : "",
          exam: !isApcs && selection === "exam" ? Number(selectedExam) : 0,
          year: Number(year),
          count,
          mode: recommended ? "recommended" : mode,
        }),
      });
      navigate("session/" + s.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="eyebrow">
        {mode === "review" ? "REVISIT & UNDERSTAND" : "MAKE ROOM FOR PRACTICE"}
      </div>
      <h1>
        {mode === "review" ? "再練一次，把觀念補起來。" : "這次，想練習什麼？"}
      </h1>
      <p className="lead">
        {mode === "review"
          ? "從最近仍答錯、部分正確或不確定的題目開始。"
          : "高二上一段，依自己的進度選擇。每題提交後就能查看結果。"}
      </p>
      <section className="panel practice-panel">
        <h2>安排一組練習</h2>
        <label className="practice-subject-select">選擇科目
          <select aria-label="選擇科目" value={subject} onChange={(e) => {
            setSubject(e.target.value); setConcept(""); setExam(""); setYear("");
            setSelection(e.target.value === "APCS" ? "concept" : "exam");
          }}>
            {catalog?.subjects.filter(s => decodeURIComponent(route.split("/")[1] || "") === "APCS" ? s.name === "APCS" : s.name !== "APCS").map(s =>
              <option key={s.name} value={s.name}>{s.name} · {s.ready} 題可練習</option>
            )}
          </select>
        </label>
        {!isApcs && <label className="practice-method-select">選題方式
          <select aria-label="選題方式" value={selection} onChange={e => {
            const next = e.target.value as "exam" | "concept";
            setSelection(next); setConcept(""); setExam("");
          }}>
            <option value="exam">依第幾次段考</option>
            <option value="concept">依知識點</option>
          </select>
        </label>}
        <div className="form-grid">
          {!isApcs && selection === "exam" ? <label>段考次別
            <select aria-label="段考次別" value={selectedExam} onChange={e => setExam(e.target.value)}>
              <option value="">所有已收錄段考</option>
              {(subjectInfo?.exams || []).map(n => <option key={n} value={n}>第 {n} 次段考</option>)}
            </select>
          </label> : <label>
            知識點
            <select
              aria-label="知識點"
              value={concept}
              onChange={(e) => setConcept(e.target.value)}
            >
              <option value="">全部知識點</option>
              {subjectInfo?.concepts.map((c) => (
                  <option key={c}>{c}</option>
                ))}
            </select>
          </label>}
          <label>
            試卷年度
            <select
              aria-label="試卷年度"
              value={year}
              onChange={(e) => setYear(e.target.value)}
            >
              <option value="">全部年度</option>
              {(subjectInfo?.years || []).map((y) => (
                <option key={y} value={y}>
                  {yearLabel(y, subject)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>這次練習幾題？</label>
        <div className="count-options">
          {[5, 10, 20].map((n) => (
            <button
              key={n}
              className={n === count ? "selected" : ""}
              onClick={() => setCount(n)}
            >
              {n} 題
            </button>
          ))}
        </div>
        <p className="muted">
          題目不足時會採實際題數，不會重複湊題。非選題可用紙筆計算，再對照答案自評。
        </p>
        {error && (
          <div role="alert" className="notice error">
            {error}
          </div>
        )}
        <div className="actions">
          <button className="primary" disabled={busy} onClick={() => start()}>
            {busy ? "準備題目中…" : "開始練習"}
            <ArrowRight size={17} />
          </button>
          {mode === "practice" && (
            <button
              className="secondary"
              disabled={busy}
              onClick={() => start(true)}
            >
              依弱項推薦
            </button>
          )}
        </div>
      </section>
    </>
  );
}
type Api = (path: string, init?: RequestInit) => Promise<any>;
function SessionPage({
  sid,
  token,
  uid,
  api,
  updated,
}: {
  sid: string;
  token: string;
  uid: string;
  api: Api;
  updated: () => void;
}) {
  const [session, setSession] = useState<Session | null>(null),
    [index, setIndex] = useState(0),
    [error, setError] = useState(""),
    [summary, setSummary] = useState(false);
  const load = () =>
    api("/sessions/" + sid)
      .then((s: Session) => {
        setSession(s);
        setIndex((i) => Math.min(i, s.questions.length - 1));
        setError("");
      })
      .catch((e) => setError(e.message));
  useEffect(() => {
    api("/sessions/" + sid)
      .then((s: Session) => {
        setSession(s);
        const target = decodeURIComponent(
          location.hash.split("/")[2] || s.cursor || "",
        );
        let i = target
          ? s.questions.findIndex((q) => q.id === target)
          : s.questions.findIndex(
              (q) => !s.attempts.some((a) => a.question_id === q.id),
            );
        setIndex(i >= 0 && i < s.questions.length ? i : 0);
      })
      .catch((e) => setError(e.message));
  }, [sid, token]);
  useEffect(() => {
    if (session)
      api("/sessions/" + sid + "/position", {
        method: "PUT",
        body: JSON.stringify({ question_id: session.questions[index].id }),
      }).catch(() => {});
  }, [session?.id, index]);
  if (error)
    return (
      <div className="notice error">
        {error}
        <button onClick={load}>重新載入</button>
      </div>
    );
  if (!session) return <div className="loading">正在準備你的練習…</div>;
  const current = session.questions[index],
    attempt = session.attempts.find((a) => a.question_id === current.id);
  const onAttempt = (a: Attempt) => {
    setSession((s) =>
      s
        ? {
            ...s,
            attempts: [
              ...s.attempts.filter(
                (x) => x.id !== a.id && x.question_id !== a.question_id,
              ),
              a,
            ],
          }
        : s,
    );
    updated();
  };
  if (summary) {
    const autos = session.attempts.filter((a) => a.method === "auto");
    return (
      <section className="panel summary">
        <span className="summary-icon">
          <CheckCircle2 size={38} />
        </span>
        <div className="eyebrow">A LITTLE FURTHER THAN BEFORE</div>
        <h1>這一組，練習完成。</h1>
        <p>
          已提交 {session.attempts.length} / {session.questions.length}{" "}
          題。還沒做的題目可以下次繼續。
        </p>
        <div className="summary-stats">
          <div>
            <strong>
              {autos.filter((a) => a.result === "correct").length} /{" "}
              {autos.length}
            </strong>
            <span>自動判分答對</span>
          </div>
          <div>
            <strong>
              {
                session.attempts.filter(
                  (a) => a.method === "self" && a.result !== "pending",
                ).length
              }
            </strong>
            <span>已自評題目</span>
          </div>
          <div>
            <strong>
              {session.attempts.filter((a) => a.result === "pending").length}
            </strong>
            <span>待自評</span>
          </div>
        </div>
        <div className="actions">
          <button className="primary" onClick={() => navigate("analytics")}>
            查看學習分析 <ArrowRight size={16} />
          </button>
          <button className="secondary" onClick={() => setSummary(false)}>
            回到這組題目
          </button>
        </div>
      </section>
    );
  }
  return (
    <>
      <div className="session-title">
        <div>
          <span className="eyebrow">PRACTICE, AT YOUR PACE</span>
          <h1>{session.filters.subject}練習</h1>
        </div>
        <button className="secondary" onClick={() => setSummary(true)}>
          查看本次成果
        </button>
      </div>
      <div className="progress-meta">
        <span>
          第 {index + 1} / {session.questions.length} 題
        </span>
        <span>{session.attempts.length} 題已提交</span>
      </div>
      <div className="progress-track">
        <span
          style={{
            width: `${(session.attempts.length / session.questions.length) * 100}%`,
          }}
        />
      </div>
      <div className="question-nav">
        {session.questions.map((q, i) => (
          <button
            title={`第 ${i + 1} 題`}
            aria-label={`前往第 ${i + 1} 題`}
            key={q.id}
            className={
              (index === i ? "current " : "") +
              (session.attempts.some((a) => a.question_id === q.id)
                ? "done"
                : "")
            }
            onClick={() => setIndex(i)}
          >
            {i + 1}
          </button>
        ))}
      </div>
      <QuestionWork
        key={current.id + token}
        q={current}
        sid={sid}
        uid={uid}
        token={token}
        api={api}
        draft={session.drafts[current.id]}
        attempt={attempt}
        onAttempt={onAttempt}
      />
      <div className="question-bottom">
        <button
          className="secondary"
          disabled={index === 0}
          onClick={() => setIndex((i) => i - 1)}
        >
          <ArrowLeft size={16} />
          上一題
        </button>
        <span>{attempt ? "這次作答已保存" : "未作答不計為錯題"}</span>
        <button
          className="secondary"
          onClick={() =>
            index + 1 < session.questions.length
              ? setIndex((i) => i + 1)
              : setSummary(true)
          }
        >
          {index + 1 < session.questions.length
            ? attempt
              ? "下一題"
              : "稍後再做"
            : "查看成果"}
          <ArrowRight size={16} />
        </button>
      </div>
    </>
  );
}
function SecureImage({
  url,
  token,
  alt,
}: {
  url: string;
  token: string;
  alt: string;
}) {
  const [src, setSrc] = useState(""),
    [error, setError] = useState(false),
    [zoom, setZoom] = useState(false),
    [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let object = "";
    setError(false);
    fetch(url, {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.blob();
      })
      .then((b) => {
        object = URL.createObjectURL(b);
        setSrc(object);
      })
      .catch((e) => {
        if (e.name !== "AbortError") setError(true);
      });
    return () => {
      controller.abort();
      if (object) URL.revokeObjectURL(object);
    };
  }, [url, token, retry]);
  useEffect(() => {
    if (!zoom) return;
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") setZoom(false);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [zoom]);
  if (error)
    return (
      <div className="notice error">
        圖片載入失敗。
        <button onClick={() => setRetry((r) => r + 1)}>重試</button>
      </div>
    );
  return (
    <>
      {src ? (
        <button
          className="question-image"
          onClick={() => setZoom(true)}
          aria-label={"放大" + alt}
        >
          <img src={src} alt={alt} />
          <span>
            <Expand size={14} /> 點擊放大
          </span>
        </button>
      ) : (
        <div className="image-loading">原題載入中…</div>
      )}
      {zoom && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="原題放大"
          className="image-modal"
          onClick={() => setZoom(false)}
        >
          <button
            autoFocus
            aria-label="關閉放大"
            className="close-image"
            onClick={() => setZoom(false)}
          >
            <X />
          </button>
          <img onClick={(e) => e.stopPropagation()} src={src} alt={alt} />
        </div>
      )}
    </>
  );
}
function QuestionWork({
  q,
  sid,
  uid,
  token,
  api,
  draft,
  attempt,
  onAttempt,
}: {
  q: Question;
  sid: string;
  uid: string;
  token: string;
  api: Api;
  draft?: Work;
  attempt?: Attempt;
  onAttempt: (a: Attempt) => void;
}) {
  const key = `study_draft:${uid}:${sid}:${q.id}`;
  const initial = () => {
    let local;
    try {
      local = JSON.parse(localStorage.getItem(key) || "null");
    } catch {}
    if (draft && (!local || draft.revision > local.revision)) return draft;
    return (
      local ||
      draft || {
        answer: q.kind === "written" ? "" : [],
        note: "",
        confidence: "",
        elapsed: 0,
        revision: 0,
      }
    );
  };
  const [work, setWork] = useState<Work>(initial),
    [save, setSave] = useState("已儲存"),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [retrySubmission, setRetrySubmission] = useState(false);
  const ref = useRef(work),
    revision = useRef(work.revision || 0),
    elapsed = useRef(work.elapsed || 0),
    queue = useRef(Promise.resolve()),
    timer = useRef<ReturnType<typeof setTimeout> | null>(null),
    submitted = useRef(!!attempt),
    payload = useRef<any>(null);
  const [seconds, setSeconds] = useState(elapsed.current);
  useEffect(() => {
    submitted.current = !!attempt;
    if (attempt) {
      localStorage.removeItem(key);
      if (timer.current) clearTimeout(timer.current);
    }
  }, [attempt]);
  const persist = () => {
    try {
      localStorage.setItem(
        key,
        JSON.stringify({
          ...ref.current,
          elapsed: elapsed.current,
          revision: revision.current,
        }),
      );
    } catch {
      setSave("本機儲存空間不足，請保持頁面開啟");
    }
  };
  const saveNow = () => {
    if (submitted.current) return queue.current;
    const snap = { ...ref.current, elapsed: elapsed.current };
    queue.current = queue.current
      .catch(() => {})
      .then(async () => {
        if (submitted.current) return;
        setSave("儲存中…");
        try {
          const r = await api(`/sessions/${sid}/drafts/${q.id}`, {
            method: "PUT",
            body: JSON.stringify({ ...snap, revision: revision.current }),
          });
          revision.current = r.revision;
          persist();
          setSave("已儲存");
        } catch (e) {
          setSave("尚未同步");
          setError((e as Error).message);
          throw e;
        }
      });
    queue.current.catch(() => {});
    return queue.current;
  };
  const change = (partial: Partial<Work>) => {
    ref.current = { ...ref.current, ...partial };
    setWork(ref.current);
    persist();
    setSave("儲存中…");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      saveNow();
    }, 650);
  };
  useEffect(() => {
    const interval = setInterval(() => {
      if (!document.hidden && !submitted.current) {
        elapsed.current = Math.min(86400, elapsed.current + 1);
        setSeconds(elapsed.current);
        if (elapsed.current % 15 === 0) {
          persist();
          saveNow();
        }
      }
    }, 1000);
    const online = () => saveNow();
    window.addEventListener("online", online);
    return () => {
      clearInterval(interval);
      window.removeEventListener("online", online);
      if (timer.current) clearTimeout(timer.current);
      if (!submitted.current) {
        persist();
        saveNow();
      }
    };
  }, []);
  const select = (option: string) => {
    const a = Array.isArray(work.answer) ? work.answer : [];
    change({
      answer:
        q.kind === "single"
          ? [option]
          : a.includes(option)
            ? a.filter((x) => x !== option)
            : [...a, option],
    });
  };
  async function submit() {
    setBusy(true);
    setError("");
    if (timer.current) clearTimeout(timer.current);
    try {
      await queue.current.catch(() => {});
      if (!payload.current)
        payload.current = {
          ...ref.current,
          elapsed: elapsed.current,
          submission_id: crypto.randomUUID(),
        };
      const a = await api(`/sessions/${sid}/attempts/${q.id}`, {
        method: "POST",
        body: JSON.stringify(payload.current),
      });
      submitted.current = true;
      localStorage.removeItem(key);
      setRetrySubmission(false);
      onAttempt(a);
    } catch (e) {
      setError((e as Error).message);
      setRetrySubmission(true);
    } finally {
      setBusy(false);
    }
  }
  const disabled = busy || !!attempt || retrySubmission;
  return (
    <div className="work-grid">
      <section className="panel question-panel">
        <div className="question-tags">
          <span>{yearLabel(q.year, q.subject)}</span>
          <span>{labels[q.kind]}</span>
          <span>第 {q.number} 題</span>
        </div>
        <h2>{q.concept}</h2>
        <p className="question-instruction">{q.body}</p>
      </section>
      <aside className="answer-panel panel">
        <div className="answer-heading">
          <h2>{attempt ? "作答結果" : "你的作答"}</h2>
          <span>
            <Clock size={14} />
            {Math.floor((attempt?.elapsed ?? seconds) / 60)}:
            {String((attempt?.elapsed ?? seconds) % 60).padStart(2, "0")}
          </span>
        </div>
        {!attempt ? (
          <>
            <fieldset disabled={disabled}>
              <legend>
                {q.kind === "multiple"
                  ? "可複選，全部選項相符才算答對"
                  : q.kind === "single"
                    ? "選擇一個答案"
                    : "先在紙上計算，再輸入答案"}
              </legend>
              {q.kind === "written" ? (
                <textarea
                  aria-label="你的答案"
                  rows={4}
                  value={typeof work.answer === "string" ? work.answer : ""}
                  onChange={(e) => change({ answer: e.target.value })}
                  placeholder="輸入答案；提交後對照參考答案自評"
                />
              ) : (
                <div className="options">
                  {q.options.map((o) => (
                    <label
                      className={
                        Array.isArray(work.answer) && work.answer.includes(o)
                          ? "option selected"
                          : "option"
                      }
                      key={o}
                    >
                      <input
                        type={q.kind === "single" ? "radio" : "checkbox"}
                        name={q.id}
                        checked={
                          Array.isArray(work.answer) && work.answer.includes(o)
                        }
                        onChange={() => select(o)}
                      />
                      <span>{o}</span>
                      <span className="option-caption">選項 {o}</span>
                      <Check className="option-check" size={17} />
                    </label>
                  ))}
                </div>
              )}
              <label className="field-title">
                對這題有多大把握？ <small>選填</small>
              </label>
              <div className="confidence">
                {["sure", "unsure", "guess"].map((v) => (
                  <button
                    type="button"
                    key={v}
                    className={work.confidence === v ? "selected" : ""}
                    onClick={() =>
                      change({ confidence: work.confidence === v ? "" : v })
                    }
                  >
                    {labels[v]}
                  </button>
                ))}
              </div>
              <label className="field-title">
                解題筆記 <small>選填</small>
                <textarea
                  rows={3}
                  value={work.note}
                  onChange={(e) => change({ note: e.target.value })}
                  placeholder="記下思路，或卡住的地方…"
                  maxLength={5000}
                />
              </label>
            </fieldset>
            {error && (
              <div className="notice error" role="alert">
                {error}
              </div>
            )}
            <div className="submit-area">
              <button
                className="primary"
                disabled={
                  busy ||
                  (!retrySubmission &&
                    (Array.isArray(work.answer)
                      ? work.answer.length === 0
                      : !work.answer.trim()))
                }
                onClick={submit}
              >
                {busy ? "提交中…" : retrySubmission ? "重試提交" : "提交答案"}
                <ArrowRight size={17} />
              </button>
              <div className="save-status" aria-live="polite">
                {save === "已儲存" ? <Check size={13} /> : <Clock size={13} />}{" "}
                {save}
                {save === "尚未同步" && !retrySubmission && (
                  <button onClick={() => saveNow()}>重試</button>
                )}
              </div>
            </div>
          </>
        ) : (
          <Result
            attempt={attempt}
            token={token}
            api={api}
            onChange={onAttempt}
          />
        )}
      </aside>
    </div>
  );
}
function Result({
  attempt: a,
  token,
  api,
  onChange,
}: {
  attempt: Attempt;
  token: string;
  api: Api;
  onChange: (a: Attempt) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function change(result?: string, reason?: string) {
    setBusy(true);
    try {
      onChange(
        await api("/attempts/" + a.id, {
          method: "PATCH",
          body: JSON.stringify({
            result: result ?? null,
            reason: reason ?? a.reason,
          }),
        }),
      );
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className={"result-banner " + a.result}>
        {a.result === "correct" ? (
          <CheckCircle2 size={22} />
        ) : a.result === "pending" ? (
          <Clock size={22} />
        ) : (
          <AlertCircle size={22} />
        )}
        <div>
          <strong>{labels[a.result]}</strong>
          <small>{a.method === "auto" ? "答案比對判定" : "自行評估"}</small>
        </div>
      </div>
      <div className="result-answer">
        <label>你的答案</label>
        <p>{formatAnswer(a.answer)}</p>
        <label>參考答案</label>
        <div className="reference">{math(a.reference)}</div>
        {a.reference_images.map((_, i) => (
          <SecureImage
            key={i}
            token={token}
            url={`/study/api/media/${a.question_id}/answer/${i}`}
            alt="此小題參考答案圖"
          />
        ))}
        <small>依原卷簡答核對；本題未另附完整詳解。</small>
      </div>
      {a.method === "self" && (
        <div className="self-assessment">
          <label>對照答案，這次表現如何？</label>
          <div className="assessment-options">
            {["correct", "partial", "wrong", "pending"].map((v) => (
              <button
                disabled={busy}
                key={v}
                className={a.result === v ? "selected" : ""}
                onClick={() => change(v)}
              >
                {v === "pending" ? "暫時無法判斷" : labels[v]}
              </button>
            ))}
          </div>
        </div>
      )}
      <label className="field-title">
        錯誤原因 <small>自行標記，選填</small>
        <select
          disabled={busy}
          value={a.reason}
          onChange={(e) => change(undefined, e.target.value)}
        >
          <option value="">尚未標記</option>
          {["concept", "calculation", "reading", "start", "other"].map((v) => (
            <option key={v} value={v}>
              {labels[v]}
            </option>
          ))}
        </select>
      </label>
      {a.note && (
        <div className="saved-note">
          <label>解題筆記</label>
          <p>{a.note}</p>
        </div>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <a
        className="related"
        href={
          "#practice/" +
          a.question.subject +
          "/" +
          encodeURIComponent(a.question.concept)
        }
      >
        同觀念再練 <ArrowRight size={16} />
      </a>
    </>
  );
}
function Analysis({
  stats,
  catalog,
}: {
  stats: Analytics;
  catalog: Catalog | null;
}) {
  const [subject, setSubject] = useState("全部");
  const groups = stats.groups.filter(
    (g) => subject === "全部" || g.subject === subject,
  );
  return (
    <>
      <div className="eyebrow">UNDERSTAND YOUR PROGRESS</div>
      <h1>看見進步，也找到下一步。</h1>
      <p className="lead">根據你的作答紀錄整理，首次表現與重做分開計算。</p>
      <div className="stats-grid">
        {[
          ["不同題目", stats.unique],
          ["累積作答", stats.attempts],
          ["重做後答對", stats.improved],
          ["待自評", stats.pending],
        ].map(([l, n]) => (
          <div className="stat" key={l}>
            <strong>{n}</strong>
            <span>{l}</span>
          </div>
        ))}
      </div>
      <div className="section-title">
        <h2>知識點表現</h2>
        <select value={subject} onChange={(e) => setSubject(e.target.value)}>
          <option>全部</option>
          {catalog?.subjects.map((s) => (
            <option key={s.name}>{s.name}</option>
          ))}
        </select>
      </div>
      <div className="notice">
        至少完成 5 道不同題目的首次自動判分，才會標示表現；低於 70%
        列為優先複習。非選題自評另外呈現。
      </div>
      {groups.length ? (
        <div className="concept-list">
          {groups
            .sort(
              (a, b) =>
                (a.state === "weak" ? -1 : 1) - (b.state === "weak" ? -1 : 1),
            )
            .map((g) => (
              <section
                className="panel concept-row"
                key={g.subject + g.concept}
              >
                <div>
                  <small>{g.subject}</small>
                  <h3>{g.concept}</h3>
                  <p>
                    首次答對 {g.correct} / {g.total} 題 · 不確定或猜的{" "}
                    {g.uncertain} 題
                  </p>
                  <small>
                    非選自評：答對 {g.self.correct} · 部分 {g.self.partial} ·
                    答錯 {g.self.wrong} · 待評 {g.self.pending}
                  </small>
                </div>
                <div className="concept-score">
                  <span className={"state " + g.state}>
                    {g.state === "weak"
                      ? "優先複習"
                      : g.state === "steady"
                        ? "目前穩定"
                        : "資料不足"}
                  </span>
                  <strong>{g.rate === null ? "—" : g.rate + "%"}</strong>
                  <a
                    href={
                      "#practice/" +
                      g.subject +
                      "/" +
                      encodeURIComponent(g.concept)
                    }
                  >
                    練習此觀念 <ArrowRight size={14} />
                  </a>
                </div>
              </section>
            ))}
        </div>
      ) : (
        <div className="empty">
          <ChartNoAxesCombined size={36} />
          <h2>先累積幾道題目吧。</h2>
          <p>有了作答紀錄，這裡就會出現你的知識點表現。</p>
          <a className="primary" href="#practice">
            開始練習 <ArrowRight size={16} />
          </a>
        </div>
      )}
      <section className="panel">
        <h2>你標記的錯誤原因</h2>
        <div className="reason-grid">
          {["concept", "calculation", "reading", "start", "other"].map((r) => (
            <div key={r}>
              <span>{labels[r]}</span>
              <strong>{stats.reasons[r] || 0}</strong>
            </div>
          ))}
        </div>
        <small className="muted">
          只統計你自行標記的原因，未標記的作答不推測原因。
        </small>
      </section>
    </>
  );
}
function HistoryPage({ api }: { api: Api }) {
  const [rows, setRows] = useState<Attempt[]>([]),
    [error, setError] = useState(""),
    [filter, setFilter] = useState("all");
  useEffect(() => {
    api("/history")
      .then(setRows)
      .catch((e) => setError(e.message));
  }, []);
  return (
    <>
      <div className="eyebrow">EVERY ATTEMPT COUNTS</div>
      <h1>每一次作答，都留在這裡。</h1>
      <p className="lead">重新回看當時的答案、筆記與結果。顯示最近 300 筆。</p>
      <div className="section-title">
        <h2>作答紀錄</h2>
        <select value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="all">全部結果</option>
          {["correct", "wrong", "partial", "pending"].map((v) => (
            <option key={v} value={v}>
              {labels[v]}
            </option>
          ))}
        </select>
      </div>
      {error && <p className="error">{error}</p>}
      {!rows.length && !error ? (
        <div className="empty">
          <History size={32} />
          <h2>還沒有作答紀錄</h2>
          <a href="#practice">開始第一組練習 →</a>
        </div>
      ) : (
        <div className="history-list">
          {rows
            .filter((a) => filter === "all" || a.result === filter)
            .map((a) => (
              <a
                href={
                  "#session/" +
                  a.session_id +
                  "/" +
                  encodeURIComponent(a.question_id)
                }
                className="panel history-row"
                key={a.id}
              >
                <div className={"history-icon " + a.result}>
                  {a.result === "correct" ? (
                    <Check size={19} />
                  ) : (
                    <BookOpen size={19} />
                  )}
                </div>
                <div>
                  <h3>
                    {a.question.subject} · {a.question.concept}
                  </h3>
                  <p>
                    {yearLabel(a.question.year, a.question.subject)} · 第 {a.question.number} 題 ·{" "}
                    {new Date(a.created * 1000).toLocaleString("zh-TW")}
                  </p>
                  <small>你的答案：{formatAnswer(a.answer).slice(0, 90)}</small>
                </div>
                <span className={"state " + a.result}>
                  {labels[a.result]}
                  {a.method === "self" ? "（自評）" : ""}
                </span>
                <ChevronRight size={18} />
              </a>
            ))}
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
