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
  Flag,
  Send,
  MapPin,
  Download,
  Smartphone,
  QrCode,
  SlidersHorizontal,
  FileText,
} from "lucide-react";
import { MathText } from "./MathText";
import "katex/dist/katex.min.css";
import "./style.css";
const Library = React.lazy(() => import("./Library").then(m => ({default:m.Library})));
const Apcs = React.lazy(() => import("./Apcs").then(m => ({default:m.Apcs})));
import { GsatPractice, TermPaperPicker, type ExamPaper } from "./GsatPractice";
import { Motorcycle } from "./Motorcycle";
import { Vocab } from "./Vocab";
import { Mcp } from "./Mcp";
import { InstallPrompt } from "./InstallPrompt";
import { CategoryPicker, type CategoryTab } from "./CategoryPicker";
import { useSwipe } from "./useSwipe";
import { useSessionWork, hasAnswer } from "./sessionWork";
import { requestWithTimeout, readApiResponse } from "./request";
import { parseQuestion } from "./presentation";

type Question = {
  id: string;
  source_id: string;
  subject: string;
  sub_subject?: string;
  year: number;
  exam?: number;
  semester?: number;
  number: string;
  display_number?: string;
  section_title?: string;
  paper_id?: string;
  paper_title?: string;
  paper_order?: number;
  exam_track?: "term" | "gsat" | "apcs" | "motorcycle" | "cap";
  language?: string;
  kind: string;
  concept: string;
  body: string;
  options: string[];
  images: string[];
  page: number;
  source: string;
  question_type?: string;
  stem?: string;
  option_a?: string | null;
  option_b?: string | null;
  option_c?: string | null;
  option_d?: string | null;
  option_e?: string | null;
  difficulty?: string;
  explanation?: string;
  content_origin?: "original" | "adapted" | "authored";
  source_summary?: string;
  review_status?: 'verified' | 'pending';
};
type Work = {
  answer: string | string[];
  note: string;
  confidence: string;
  elapsed: number;
  revision: number;
  uncertain?: boolean;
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
  source_reference?: {id:string;title:string}|null;
  explanation?: string;
  difficulty?: string;
  created: number;
  elapsed: number;
  reason: string;
  skipped_broken?: boolean;
  uncertain?: boolean;
};
type Session = {
  completed: boolean;
  id: string;
  cursor?: string;
  source?: string;
  title?: string;
  note?: string;
  scheduled_date?: string;
  slot?: string;
  time_limit_sec?: number;
  reviewed?: boolean;
  review_note?: string;
  questions: Question[];
  drafts: Record<string, Work>;
  attempts: Attempt[];
  filters: { subject: string; track?: string; mode?: string; paper_id?: string; paper_title?: string };
};
type AiQuiz = {
  id: string;
  quiz_type?: "question" | "vocab";
  title: string;
  note: string;
  scheduled_date: string;
  slot: string;
  time_limit_sec: number;
  mode: string;
  total_questions: number;
  answered_count: number;
  skipped_broken_count: number;
  correct_count: number;
  uncertain_count: number;
  completed: boolean;
  reviewed: boolean;
  review_note: string;
  created: number;
};
type Summary = {
  completed?: boolean;
  id: string;
  questions: string[];
  filters: { subject: string; track?: string; mode?: string; paper_title?: string };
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
    units: { id: number; name: string; ready: number }[];
    unclassified: number;
    exams: number[];
    semesters: number[];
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
  地理: MapPin,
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
  地理: { en: "GEOGRAPHY", description: "地形、氣候、水文與區域地理" },
  公民: { en: "CIVICS", description: "憲法、人權、政府體制與法律" },
  APCS: { en: "PROGRAMMING", description: "程式識讀、演算法與資料結構" },
};
function yearLabel(year: number, subject?: string) {
  return subject === "APCS" || !year ? "APCS 類型練習" : `${year} 學年度`;
}
function navigate(path: string) {
  location.hash = path;
}
function math(text: string) { return <MathText text={text} />; }
function formatAnswer(a: string | string[]) {
  return Array.isArray(a) ? a.join("、") : a;
}
function App() {
  const [token, setToken] = useState(localStorage.getItem("study_token") || "");
  const [route, setRoute] = useState(() => {
    const sp = new URLSearchParams(location.search);
    const sidParam = sp.get("session");
    if (sidParam) {
      const target = "session/" + sidParam;
      location.hash = target;
      return target;
    }
    return location.hash.slice(1) || "home";
  });
  const [access,setAccess]=useState<{gsat:boolean;ctf:boolean}|null>(null);
  const [account,setAccount]=useState<{username:string;role:string}|null>(null);
  const [catalog, setCatalog] = useState<Catalog | null>(null),
    [stats, setStats] = useState<Analytics>(emptyAnalytics),
    [sessions, setSessions] = useState<Summary[]>([]);
  const [error, setError] = useState(""),
    [expired, setExpired] = useState(false),
    [refresh, setRefresh] = useState(0);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerTab, setPickerTab] = useState<CategoryTab>("apcs");
  const openCategoryPicker = (tab: CategoryTab = "apcs") => {
    setPickerTab(tab);
    setPickerOpen(true);
  };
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
    if (r.status === 401) setExpired(true);
    return readApiResponse(r);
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
  const [routePath, routeQuery = ""] = route.split("?");
  const routeParts = routePath.split("/");
  const active = routeParts[0];
  return (
    <div className="shell">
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
            ["vocab", "國中 1200 單字", Languages],
            ["practice", "段考練習", BookOpen],
            ["cap", "會考歷屆", FileText],
            ["gsat", "學測", BookMarked],
            ["information", "資訊類", Code2],
            ["motorcycle", "機車筆試", MapPin],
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
                    vocab: "國中 1200 單字",
                    apcs: "APCS 題庫",
                    ctf: "CTF 資安",
                    gsat: "學測刷題",
                    cap: "會考歷屆",
                    "gsat-archive": "學測原卷備查",
                    term: "段考原卷",
                    information: "資訊類",
                    motorcycle: "機車筆試",
                    practice: "開始練習",
                    review: "錯題複習",
                    analytics: "學習分析",
                    history: "作答紀錄",
                    mcp: "AI 連接與摘要",
                  } as Record<string, string>
                )[active] || "Study"}
          </span>
          <span className="term-tag">
            {token && (
              <button
                type="button"
                className="topbar-filter-btn"
                onClick={() => openCategoryPicker(active === "practice" ? "exam" : active === "ctf" ? "ctf" : "apcs")}
              >
                <SlidersHorizontal size={14} /> 篩選類別
              </button>
            )}
            {account ? `${account.username} · ${account.role === "admin" ? "管理員" : (account.role === "guest" ? "訪客模式" : "nex11 帳號")}` : "nex11 帳號"}
            {token ? <button onClick={logout}>登出／切換帳號</button> : <a href="#login">登入</a>}
          </span>
        </header>
        {!token || active === "login" ? (
          <Login onLogin={login} />
        ) : (
          <div className="content">
            <InstallPrompt />
            {error && (
              <div className="notice error" role="alert">
                {error} <button onClick={updated}>重試</button>
              </div>
            )}
            {active === "term" && <React.Suspense fallback={<p role="status">正在載入題庫…</p>}><Library key={token+"term"} track="term" initialId={routeParts[1]} initialQuery={routeQuery} api={api} token={token}/></React.Suspense>}
            {active === "cap" && <React.Suspense fallback={<p role="status">正在載入會考題庫…</p>}><GsatPractice key={token+"cap"} track="cap" api={api} initialQuery={routeQuery} onNavigate={navigate}/></React.Suspense>}
            {active === "gsat" && (access?.gsat ? <React.Suspense fallback={<p role="status">正在載入學測題庫…</p>}><GsatPractice key={token+"gsat"} track="gsat" api={api} initialQuery={routeQuery} onNavigate={navigate}/></React.Suspense> : <p>此帳號沒有可存取的學測資料。</p>)}
            {active === "gsat-archive" && (access?.gsat ? <React.Suspense fallback={<p role="status">正在載入原卷備查…</p>}><Library key={token+"gsat-archive"} track="gsat" initialQuery={routeQuery} api={api} token={token}/></React.Suspense> : <p>此帳號沒有可存取的學測資料。</p>)}
            {active === "ctf" && <React.Suspense fallback={<p role="status">正在載入題庫…</p>}><Library key={token+"ctf"} track="ctf" initialQuery={routeQuery} api={api} token={token} /></React.Suspense>}
            {active === "motorcycle" && <Motorcycle key={uid} api={api} />}
            {active === "vocab" && (
              <Vocab
                key={uid}
                api={api}
                initialSessionId={routeParts[1] === "session" ? routeParts[2] : undefined}
                onNavigate={navigate}
              />
            )}
            {active === "mcp" && <Mcp key={uid} api={api} />}
            {active === "apcs" && <React.Suspense fallback={<p>載入 APCS…</p>}><Apcs key={uid} api={api} uid={uid} token={token} initialId={routeParts[1]} initialQuery={routeQuery} /></React.Suspense>}
            {active === "information" && <><h1>資訊類</h1><div className="subject-grid"><button className="subject-card" onClick={() => navigate("apcs")}><h2>APCS</h2><p>程式識讀、演算法與資料結構</p></button><button className="subject-card" onClick={() => navigate("ctf")}><h2>CTF</h2><p>CSAW 題庫、旗標驗證與五日練習</p></button></div></>}
            {active === "home" && (
              <Home
                stats={stats}
                catalog={catalog}
                sessions={sessions}
                showGsat={Boolean(access?.gsat)}
                onOpenPicker={openCategoryPicker}
                api={api}
                refreshKey={refresh}
              />
            )}
            {(active === "practice" || active === "review") && (
              <Practice
                catalog={catalog}
                api={api}
                mode={active === "review" ? "review" : "practice"}
                route={routePath}
              />
            )}
            {active === "session" && (
              <SessionPage
                key={uid+"/"+routeParts[1]}
                sid={routeParts[1]}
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
      <CategoryPicker
        open={pickerOpen}
        onClose={() => setPickerOpen(false)}
        subjects={catalog?.subjects || []}
        showGsat={Boolean(access?.gsat)}
        initialTab={pickerTab}
        onSelect={(target) => navigate(target)}
      />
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
    [busy, setBusy] = useState(false),
    [mode, setMode] = useState<"login" | "register">("login");
  const registering = mode === "register";
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await fetch(registering ? "/study/api/register" : "/study/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username_or_email: name, password }),
      });
      const b = await r.json();
      if (!r.ok) throw new Error(b.detail || (registering ? "註冊失敗" : "登入失敗"));
      onLogin(b.access_token);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function guestLogin() {
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/study/api/guest-login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const b = await r.json();
      if (!r.ok) throw new Error(b.detail || "訪客登入失敗");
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
        <h2>{registering ? "註冊 nex11 帳號" : "使用 nex11 帳號登入"}</h2>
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
          {registering ? "密碼（至少 8 個字元）" : "密碼"}
          <input
            type="password"
            autoComplete={registering ? "new-password" : "current-password"}
            minLength={registering ? 8 : undefined}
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
          {busy
            ? registering ? "註冊中…" : "登入中…"
            : registering ? "註冊並進入 Study" : "進入 Study"}{" "}
          <ArrowRight size={17} />
        </button>
        <button
          type="button"
          className="guest-login-btn"
          disabled={busy}
          onClick={() => {
            setMode(registering ? "login" : "register");
            setError("");
          }}
        >
          {registering ? "已有帳號？改為登入" : "沒有帳號？註冊新帳號"}
        </button>
        <div className="login-divider">
          <span>或</span>
        </div>
        <button
          type="button"
          className="guest-login-btn"
          disabled={busy}
          onClick={guestLogin}
        >
          {busy ? "連線中…" : "以訪客身分體驗"} <ArrowRight size={17} />
        </button>
        <small>訪客模式可直接體驗題庫練習與答題分析，無需註冊帳號。</small>
      </form>
    </section>
  );
}
const DEFAULT_COMMON_SUBJECTS = ["數學 A", "英語文", "物理", "化學"];

function Home({
  showGsat,
  stats,
  catalog,
  sessions,
  onOpenPicker,
  api,
  refreshKey,
}: {
  stats: Analytics;
  catalog: Catalog | null;
  sessions: Summary[];
  showGsat: boolean;
  onOpenPicker: (tab?: CategoryTab) => void;
  api: Api;
  refreshKey: number;
}) {
  const [aiQuizzes, setAiQuizzes] = useState<AiQuiz[]>([]);
  useEffect(() => {
    let alive = true;
    api("/ai-quizzes")
      .then((rows: AiQuiz[]) => {
        if (alive && Array.isArray(rows)) setAiQuizzes(rows);
      })
      .catch(() => {});
    return () => { alive = false; };
  }, [refreshKey]);
  const todayStr = new Date().toISOString().slice(0, 10);
  const slotLabels: Record<string, string> = { main: "主科", sub: "副科", extra: "加練" };
  const activeQuizzes = aiQuizzes.filter((q) => !q.completed || q.scheduled_date === todayStr);
  const historyQuizzes = aiQuizzes.filter((q) => q.completed && q.scheduled_date !== todayStr);
  const quizProgressText = (q: AiQuiz) => {
    if (q.completed) return "已完成";
    if (q.answered_count > 0) return `進行中 ${q.answered_count}/${q.total_questions}`;
    return "未開始";
  };
  const quizAccuracyText = (q: AiQuiz) => {
    const denom = Math.max(0, q.answered_count - q.skipped_broken_count);
    if (!denom) return "—";
    return `${Math.round((q.correct_count / denom) * 100)}%`;
  };
  const unfinished = sessions.find((s) => !s.completed && s.submitted < s.questions.length);
  const isInstalledApp =
    typeof window !== "undefined" &&
    (window.matchMedia("(display-mode: standalone)").matches ||
      (window.navigator as any).standalone === true ||
      /; wv\)|\bwv\b/i.test(window.navigator.userAgent));
  const examSubjects = (catalog?.subjects || []).filter((s) => s.name !== "APCS");
  const recentOrder = [
    ...new Set([
      ...sessions.map((s) => s.filters?.subject).filter(Boolean),
      ...stats.groups.map((g) => g.subject).filter(Boolean),
      ...DEFAULT_COMMON_SUBJECTS,
    ]),
  ];
  const featuredSubjects = recentOrder
    .map((name) => examSubjects.find((s) => s.name === name))
    .filter((s): s is NonNullable<typeof s> => Boolean(s))
    .slice(0, 4);
  const hiddenSubjectCount = Math.max(0, examSubjects.length - featuredSubjects.length);

  return (
    <>
      {aiQuizzes.length > 0 && (
        <section className="ai-quiz-section" aria-label="AI 指派測驗">
          <div className="ai-quiz-header">
            <div>
              <div className="eyebrow">AI 指派測驗</div>
              <h2>今日任務與專屬練習本</h2>
            </div>
          </div>
          {activeQuizzes.length > 0 && (
            <div className="ai-quiz-grid">
              {activeQuizzes.map((q) => (
                <button
                  key={q.id}
                  type="button"
                  className={`ai-quiz-card ${q.completed ? "is-done" : ""}`}
                  onClick={() => navigate(q.quiz_type === "vocab" ? "vocab/session/" + q.id : "session/" + q.id)}
                >
                  <div className="ai-quiz-meta">
                    {q.quiz_type === "vocab" ? (
                      <span className="ai-slot-badge slot-extra">1200 單字</span>
                    ) : (
                      q.slot && <span className={`ai-slot-badge slot-${q.slot}`}>{slotLabels[q.slot] || q.slot}</span>
                    )}
                    {q.scheduled_date && <span className="ai-quiz-date">{q.scheduled_date}</span>}
                    <span className="ai-quiz-progress">{quizProgressText(q)}</span>
                    {q.time_limit_sec > 0 && (
                      <span className="ai-quiz-timer"><Clock size={12} /> {Math.round(q.time_limit_sec / 60)} 分鐘</span>
                    )}
                  </div>
                  <h3>{q.title || "AI 指派測驗"}</h3>
                  {q.note && <p className="ai-quiz-note">{q.note}</p>}
                  <div className="ai-quiz-footer">
                    <span>共 {q.total_questions} 題{q.skipped_broken_count > 0 ? ` · 略過 ${q.skipped_broken_count}` : ""}</span>
                    <span className="ai-quiz-cta">{q.completed ? "重開檢視" : q.answered_count > 0 ? "繼續作答" : "開始作答"} <ArrowRight size={14} /></span>
                  </div>
                </button>
              ))}
            </div>
          )}
          {historyQuizzes.length > 0 && (
            <details className="ai-quiz-history">
              <summary>已完成歷史題本（{historyQuizzes.length}）</summary>
              <div className="ai-quiz-history-list">
                {historyQuizzes.map((q) => (
                  <button
                    key={q.id}
                    type="button"
                    className="ai-quiz-history-row"
                    onClick={() => navigate(q.quiz_type === "vocab" ? "vocab/session/" + q.id : "session/" + q.id)}
                  >
                    <span className="ai-quiz-history-title">{q.title || "AI 指派測驗"}</span>
                    <span className="ai-quiz-history-meta">{q.scheduled_date || "—"}</span>
                    <span className="ai-quiz-history-meta">正確率 {quizAccuracyText(q)}</span>
                    <span className={`ai-review-badge ${q.reviewed ? "is-reviewed" : "is-pending"}`}>
                      {q.reviewed ? "已復盤" : "待復盤"}
                    </span>
                  </button>
                ))}
              </div>
            </details>
          )}
        </section>
      )}
      <div className="page-heading">
        <div>
          <div className="eyebrow">YOUR LEARNING JOURNEY</div>
          <h1>今天，往前一點點。</h1>
          <p>畫面只保留最常用的入口；其餘科目與細分難度，隨時可點篩選展開。</p>
        </div>
        <button
          type="button"
          className="home-filter-btn"
          onClick={() => onOpenPicker("apcs")}
        >
          <SlidersHorizontal size={16} />
          <span>篩選詳細類別</span>
        </button>
      </div>
      <div className="subject-grid learning-tracks">
        <button className="subject-card" onClick={() => navigate("vocab")}>
          <span className="subject-en">MOE 1200 VOCABULARY</span>
          <h2>國中 1200 單字</h2>
          <p>48 組主題單字卡、英聽發音、三種測驗與自動錯字本</p>
        </button>
        <button className="subject-card" onClick={() => navigate("apcs")}>
          <span className="subject-en">APCS · 觀念與實作</span>
          <h2>APCS</h2>
          <p>觀念（理論）與實作初／中／中高／高級分組篩選</p>
        </button>
        <button className="subject-card" onClick={() => navigate("practice")}>
          <span className="subject-en">SCHOOL EXAMS</span>
          <h2>段考</h2>
          <p>歷屆分科練習 · 依段考、課文單元與知識點選題</p>
        </button>
        <button className="subject-card" onClick={() => navigate("ctf")}>
          <span className="subject-en">SECURITY · CTF</span>
          <h2>CTF</h2>
          <p>概念主線與七大領域實作挑戰</p>
        </button>
        <button
          type="button"
          className="category-more-card"
          onClick={() => onOpenPicker("apcs")}
        >
          <span className="subject-en">ALL CATEGORIES</span>
          <h2>
            <SlidersHorizontal size={18} /> 更多類別與詳細篩選
          </h2>
          <p>
            APCS 實作分級 · 全部段考科目 · CTF 領域難度
            {showGsat ? " · 學測原卷" : ""} · 機車筆試
          </p>
        </button>
      </div>
      <section className="hero">
        <div>
          <span className="pill">專注練習 · 累積理解</span>
          <h2>
            {unfinished ? "接著上次的進度，繼續前進。" : "從一組小練習開始。"}
          </h2>
          <p>
            {unfinished
              ? `${unfinished.filters.subject} · 已完成 ${unfinished.submitted} / ${unfinished.questions.length} 題，可繼續上次的練習。`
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
      {!isInstalledApp && (
      <section className="app-qr-section" aria-label="手機 App 掃碼下載">
        <div className="app-qr-container">
          <div className="app-qr-code-box">
            <img
              src="/study/qr-download.svg"
              alt="手機掃描立即下載 Study App"
              className="app-qr-image"
              width="168"
              height="168"
            />
            <span className="app-qr-scan-tag">
              <QrCode size={13} /> 相機直接掃描
            </span>
          </div>
          <div className="app-qr-content">
            <div className="app-qr-pill">
              <Smartphone size={14} /> 手機 App 專屬安裝
            </div>
            <h2>相機掃描 QR Code，即刻開始下載</h2>
            <p className="app-qr-desc">
              拿起手機打開相機或掃描器對準 QR 碼，開啟連結後<strong>立即自動啟動下載安裝檔（Study.apk）</strong>，完全無須額外點擊或繁瑣操作！
            </p>
            <div className="app-qr-footer">
              <a
                href="/study/api/app-download"
                className="app-qr-manual-btn"
                download="Study.apk"
              >
                <Download size={16} />
                <span>直接下載 Study.apk (13 KB)</span>
              </a>
              <span className="app-qr-badge-text">
                ✓ 支援 Android 實機安裝 · 離線極速運作 · 實體返回鍵適配
              </span>
            </div>
          </div>
        </div>
      </section>
      )}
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
        <div>
          <h2>常用段考科目</h2>
          <p><a href="#term">閱讀全部段考原卷與逐題索引 →</a></p>
        </div>
        <button
          type="button"
          className="section-filter-btn"
          onClick={() => onOpenPicker("exam")}
        >
          <SlidersHorizontal size={15} />
          {hiddenSubjectCount > 0 ? `查看其餘 ${hiddenSubjectCount} 科與全部類別` : "篩選全部類別"}
        </button>
      </div>
      <div className="subject-grid featured-subjects">
        {featuredSubjects.map((s, i) => {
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
    [practiceTab, setPracticeTab] = useState<"custom" | "paper">("custom"),
    [concept, setConcept] = useState(""),
    [selection, setSelection] = useState<"exam" | "concept" | "unit">("exam"),
    [unitId, setUnitId] = useState(""),
    [exam, setExam] = useState(""),
    [semester, setSemester] = useState(""),
    [year, setYear] = useState(""),
    [interactionKind, setInteractionKind] = useState(""),
    [count, setCount] = useState<5 | 10 | 20 | 30>(10),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    setSubject(decodeURIComponent(route.split("/")[1] || "數學 A"));
    setSemester("");
    setUnitId("");
    setInteractionKind("");
    const routeConcept = decodeURIComponent(route.split("/")[2] || "");
    setConcept(routeConcept);
    setSelection(routeConcept || route.split("/")[1] === "APCS" ? "concept" : "exam");
    if (mode === "review" || route.split("/")[1] === "APCS") setPracticeTab("custom");
  }, [route, mode]);
  const subjectInfo = catalog?.subjects.find((s) => s.name === subject);
  const isApcs = subject === "APCS";
  const selectedExam = exam && subjectInfo?.exams.includes(Number(exam)) ? exam : "";
  async function startPaper(paper: ExamPaper) {
    const s = await api("/sessions", {
      method: "POST",
      body: JSON.stringify({
        track: "term",
        mode: "paper",
        paper_id: paper.id,
      }),
    });
    navigate("session/" + s.id);
  }
  async function start(recommended = false) {
    setBusy(true);
    setError("");
    try {
      const s = await api("/sessions", {
        method: "POST",
        body: JSON.stringify({
          track: "term",
          subject,
          concept: selection === "concept" ? concept : "",
          unit_id: selection === "unit" ? Number(unitId) : 0,
          interaction_kind: interactionKind,
          exam: !isApcs && selection === "exam" ? Number(selectedExam) : 0,
          year: Number(year),
          semester: isApcs ? 0 : Number(semester),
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
          : "支援「條件篩選抽題」與「整份考卷依原卷順序作答」；作答時可自由切題，整組交卷後集中檢討。"}
      </p>
      {mode === "practice" && !isApcs && (
        <div className="practice-mode-tabs" role="tablist" aria-label="段考練習模式">
          <button
            type="button"
            role="tab"
            aria-selected={practiceTab === "custom"}
            className={practiceTab === "custom" ? "mode-tab active" : "mode-tab"}
            onClick={() => setPracticeTab("custom")}
          >
            <SlidersHorizontal size={16} />
            條件篩選抽題
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={practiceTab === "paper"}
            className={practiceTab === "paper" ? "mode-tab active" : "mode-tab"}
            onClick={() => setPracticeTab("paper")}
          >
            <FileText size={16} />
            整份考卷（原考卷順序）
          </button>
        </div>
      )}
      {practiceTab === "paper" && mode === "practice" && !isApcs ? (
        <section className="panel practice-panel">
          <h2>選擇段考考卷，依原考卷順序寫完整份</h2>
          <p><a href="#term">閱讀全部段考原卷與逐題索引 →</a></p>
          <TermPaperPicker api={api} initialSubject={subject} onStartPaper={startPaper} />
        </section>
      ) : (
      <section className="panel practice-panel">
        <h2>安排一組練習</h2>
        {isApcs ? <p><a href="#apcs">前往 APCS 歷屆觀念與實作題庫（含 Python 線上評測） →</a></p> : <p><a href="#term">閱讀全部段考原卷與逐題索引 →</a></p>}
        <label className="practice-subject-select">選擇科目
          <select aria-label="選擇科目" value={subject} onChange={(e) => {
            setSubject(e.target.value); setConcept(""); setUnitId(""); setExam(""); setSemester(""); setYear("");
            setSelection(e.target.value === "APCS" ? "concept" : "exam");
          }}>
            {catalog?.subjects.filter(s => decodeURIComponent(route.split("/")[1] || "") === "APCS" ? s.name === "APCS" : s.name !== "APCS").map(s =>
              <option key={s.name} value={s.name}>{s.name} · {s.ready} 題可練習</option>
            )}
          </select>
        </label>
        {!isApcs && <label className="practice-method-select">選題方式
          <select aria-label="選題方式" value={selection} onChange={e => {
            const next = e.target.value as "exam" | "concept" | "unit";
            setSelection(next); setConcept(""); setUnitId(""); setExam("");
          }}>
            <option value="exam">依第幾次段考</option>
            <option value="unit">依課文／單元</option>
            <option value="concept">依知識點</option>
          </select>
        </label>}
        <div className="form-grid">
          {!isApcs && <label>學期
            <select aria-label="學期" value={semester} onChange={e=>setSemester(e.target.value)}>
              <option value="">全部學期</option>
              {(subjectInfo?.semesters || []).map(n=><option key={n} value={n}>{n===1?'上學期':'下學期'}</option>)}
            </select>
          </label>}
          {!isApcs && selection === "exam" ? <label>段考次別
            <select aria-label="段考次別" value={selectedExam} onChange={e => setExam(e.target.value)}>
              <option value="">所有已收錄段考</option>
              {(subjectInfo?.exams || []).map(n => <option key={n} value={n}>第 {n} 次段考</option>)}
            </select>
          </label> : !isApcs && selection === "unit" ? <label>
            {subject === "國語文" ? "課文／單元" : "單元"}
            <select aria-label="課文／單元" value={unitId} onChange={e => setUnitId(e.target.value)}>
              <option value="">全部課文／單元（含待分類）</option>
              {(subjectInfo?.units || []).map(u => <option key={u.id} value={u.id}>{u.name} · {u.ready} 題</option>)}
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
          {!isApcs && (
            <label>
              題型篩選
              <select
                aria-label="題型篩選"
                value={interactionKind}
                onChange={(e) => setInteractionKind(e.target.value)}
              >
                <option value="">全部題型</option>
                <option value="single">單選題</option>
                <option value="multiple">多選題</option>
                <option value="fill">填充／選填題</option>
                <option value="essay">非選／申論題</option>
              </select>
            </label>
          )}
        </div>
        {!isApcs && selection === "unit" && <p className="muted">依文章與學習內容分類，同一題可屬於多個單元。{subjectInfo?.unclassified ? `另有 ${subjectInfo.unclassified} 題待分類，可選全部或使用其他選題方式。` : ""}</p>}
        <label>這次練習幾題？</label>
        <div className="count-options">
          {([5, 10, 20, 30] as const).map((n) => (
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
      )}
    </>
  );
}
type Api = (path: string, init?: RequestInit) => Promise<any>;
function SessionPage({sid, token, uid, api, updated}: {
  sid: string; token: string; uid: string; api: Api; updated: () => void;
}) {
  const [session, setSession] = useState<Session | null>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState('');
  const [view, setView] = useState<'work' | 'summary' | 'review'>('work');
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reviewIds, setReviewIds] = useState<string[]>([]);
  const [reviewAll, setReviewAll] = useState(false);
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewError, setReviewError] = useState(false);
  const [retry, setRetry] = useState(false);
  const [snapshotStored, setSnapshotStored] = useState(true);
  const [skipNotice, setSkipNotice] = useState('');
  const [timeLeftSec, setTimeLeftSec] = useState<number | null>(null);
  const submitting = useRef(false);
  const pending = useRef<{submission_id: string; answers: Record<string, Work>} | null>(null);
  const pendingKey = `study_submission:${uid}:${sid}`;
  const drafts = useSessionWork(uid, sid, api);
  const completed = !!session && (session.completed || session.attempts.length === session.questions.length);
  const persistPending = () => {
    if (!pending.current) return;
    try {
      localStorage.setItem(pendingKey, JSON.stringify(pending.current));
      setSnapshotStored(true);
    } catch { setSnapshotStored(false); }
  };
  const discardPending = () => {
    pending.current = null;
    setSnapshotStored(true);
    try { localStorage.removeItem(pendingKey); } catch {}
  };
  const load = async () => {
    try {
      const s: Session = await api('/sessions/' + sid);
      setSession(s);
      drafts.initialize(s);
      const done = s.completed || s.attempts.length === s.questions.length;
      if (done) {
        drafts.clear(s);
        discardPending();
        const target = decodeURIComponent(location.hash.split('/')[2] || '');
        const ids = s.questions.filter(q => s.attempts.some(a => a.question_id === q.id)).map(q => q.id);
        if (target && ids.includes(target)) {
          setReviewIds(ids); setReviewAll(true); setIndex(ids.indexOf(target)); setView('review');
        } else setView('summary');
      } else {
        try { pending.current = JSON.parse(localStorage.getItem(pendingKey) || 'null'); } catch {}
        if (pending.current) { drafts.pause(); setRetry(true); setConfirm(true); }
        const target = decodeURIComponent(location.hash.split('/')[2] || s.cursor || '');
        const i = target ? s.questions.findIndex(q => q.id === target)
          : s.questions.findIndex(q => !s.attempts.some(a => a.question_id === q.id));
        setIndex(Math.max(0, i));
      }
      setError('');
    } catch (e) { setError((e as Error).message); }
  };
  useEffect(() => { void load(); }, [sid, token]);
  useEffect(() => {
    if (session && view === 'work') void api(`/sessions/${sid}/position`, {
      method: 'PUT', body: JSON.stringify({question_id: session.questions[index].id}),
    }).catch(() => {});
  }, [session?.id, index, view]);
  useEffect(() => {
    if (!session || view !== 'work' || completed || !session.time_limit_sec) {
      setTimeLeftSec(null);
      return;
    }
    setTimeLeftSec((prev) => (prev === null ? session.time_limit_sec || 0 : prev));
    const timer = setInterval(() => {
      if (!document.hidden) setTimeLeftSec((prev) => (prev === null ? null : Math.max(0, prev - 1)));
    }, 1000);
    return () => clearInterval(timer);
  }, [session?.id, session?.time_limit_sec, view, completed]);
  const skipBrokenQuestion = async (qid: string) => {
    if (!session || busy) return;
    const w = drafts.works[qid] || {answer: [], note: '', confidence: '', elapsed: 0, revision: 0};
    setBusy(true);
    setError('');
    try {
      const a: Attempt = await api(`/sessions/${sid}/attempts/${qid}`, {
        method: 'POST',
        body: JSON.stringify({
          submission_id: crypto.randomUUID(),
          answer: w.answer,
          note: w.note,
          confidence: w.confidence,
          elapsed: w.elapsed || 0,
          uncertain: Boolean(w.uncertain),
          skipped_broken: true,
          broken_reason: '學生作答回報題目有誤・略過',
        }),
      });
      onAttempt(a);
      setSkipNotice('已標記排除此題，不計入正確率與錯題');
      setTimeout(() => setSkipNotice(''), 3500);
      if (index < session.questions.length - 1) setIndex(i => Math.min(session.questions.length - 1, i + 1));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const onAttempt = (a: Attempt) => {
    setSession(s => s ? {...s, attempts: [...s.attempts.filter(x => x.id !== a.id), a]} : s);
    updated();
  };
  const move = (delta: number) => {
    if (busy || confirm || retry || reviewBusy || reviewError) return;
    const length = view === 'review' ? reviewIds.length : session?.questions.length || 0;
    setIndex(i => Math.max(0, Math.min(length - 1, i + delta)));
  };
  const swipeRef = useSwipe<HTMLDivElement>({
    onSwipeLeft: () => move(1),
    onSwipeRight: () => move(-1),
    disabled: view !== 'work' && view !== 'review',
  });
  const startReview = (all = false) => {
    if (!session) return;
    const ids = session.questions.filter(q => session.attempts.some(a => a.question_id === q.id && (all || a.result !== 'correct'))).map(q => q.id);
    setReviewAll(all); setReviewIds(ids); setIndex(0); setView('review');
    setReviewError(false); setReviewBusy(false);
  };
  const handIn = async () => {
    if (!session || submitting.current) return;
    submitting.current = true; setBusy(true); setError('');
    try {
      // A retry uses its immutable snapshot, independent of newer drafts.
      if (!pending.current) {
        const works = await drafts.freeze();
        const answers = Object.fromEntries(Object.entries(works).filter(([, w]) => hasAnswer(w)));
        const snapshot = {submission_id: crypto.randomUUID(), answers};
        // Keep the immutable snapshot even if browser storage cannot write it.
        pending.current = snapshot;
        persistPending();
      } else if (!snapshotStored) {
        persistPending();
      }
      const result = await requestWithTimeout(api, `/sessions/${sid}/submit`, {method: 'POST', body: JSON.stringify(pending.current)});
      setSession({...session, completed: true, attempts: result.attempts});
      drafts.clear(session);
      discardPending(); setRetry(false); setConfirm(false); setView('summary'); updated();
    } catch (e) {
      setError((e as Error).message);
      if ((e as Error & {status?: number}).status === 409) {
        try {
          const latest: Session = await requestWithTimeout(api, '/sessions/' + sid);
          if (latest.completed) {
            setSession(latest); drafts.clear(latest);
            discardPending();
            setRetry(false); setConfirm(false); setView('summary'); updated();
            return;
          }
          setSession(latest); drafts.initialize(latest);
          discardPending();
        } catch { /* Keep the same snapshot when reconciliation is unavailable. */ }
      }
      if ([413, 422].includes((e as Error & {status?: number}).status || 0)) {
        discardPending();
      }
      setRetry(!!pending.current);
      if (!pending.current) drafts.resume();
    } finally { submitting.current = false; setBusy(false); }
  };
  useEffect(() => {
    if (!confirm) return;
    const previous = document.activeElement as HTMLElement | null;
    const dialog = document.querySelector<HTMLElement>('.batch-dialog');
    dialog?.focus();
    const handle = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !busy && !retry) setConfirm(false);
      if (event.key !== 'Tab') return;
      const items = dialog?.querySelectorAll<HTMLElement>('button:not(:disabled), [tabindex="0"]');
      if (!items?.length) { event.preventDefault(); return; }
      const first = items[0], last = items[items.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog)) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && (document.activeElement === last || document.activeElement === dialog)) { event.preventDefault(); first.focus(); }
    };
    window.addEventListener('keydown', handle);
    return () => { window.removeEventListener('keydown', handle); previous?.focus(); };
  }, [confirm, busy, retry]);
  if (!session) return error ? <div role="alert">{error}<button onClick={() => void load()}>重新載入</button></div> : <div className="loading">正在準備你的練習…</div>;
  const shownWorks = retry && pending.current ? pending.current.answers : drafts.works;
  const answered = session.questions.filter(q => session.attempts.some(a => a.question_id === q.id) || hasAnswer(shownWorks[q.id])).length;
  const missing = session.questions.filter(q => !session.attempts.some(a => a.question_id === q.id) && !hasAnswer(shownWorks[q.id]));
  if (view === 'summary') {
    const autos = session.attempts.filter(a => a.method === 'auto');
    const unanswered = session.questions.filter(q => !session.attempts.some(a => a.question_id === q.id));
    return <section className="panel summary">
      <span className="summary-icon"><CheckCircle2 size={38} /></span>
      <h1>這一組，練習完成。</h1>
      <p>已作答 {session.attempts.length} / {session.questions.length} 題。交卷後答案已保存並鎖定。</p>
      <div className="summary-stats">
        <div><strong>{autos.filter(a => a.result === 'correct').length} / {autos.length}</strong><span>自動判分答對</span></div>
        <div><strong>{session.attempts.filter(a => a.method === 'self' && a.result !== 'pending').length}</strong><span>已自評題目</span></div>
        <div><strong>{session.attempts.filter(a => a.result === 'pending').length}</strong><span>待自評</span></div>
      </div>
      {!!unanswered.length && <p>{session.filters.subject === '機車筆試' ? '未作答（納入診斷缺口）：' : '未作答（不計錯）：'}{unanswered.map(q => `第 ${session.questions.indexOf(q) + 1} 題`).join('、')}</p>}
      <div className="actions">
        <button className="primary" onClick={() => startReview()}>開始檢討 <ArrowRight size={16} /></button>
        <button className="secondary" onClick={() => startReview(true)}>查看全部已答題</button>
        <button className="secondary" onClick={() => navigate('analytics')}>查看學習分析</button>
        <button className="secondary" onClick={() => navigate(
          session.filters.subject === '機車筆試'
            ? 'motorcycle'
            : session.filters.track === 'gsat'
              ? 'gsat'
              : session.filters.track === 'cap'
                ? 'cap'
                : session.filters.track === 'apcs'
                  ? 'apcs?kind=concept'
                  : 'practice/' + session.filters.subject
        )}>{session.filters.subject === '機車筆試' ? '查看弱點與下一步' : session.filters.track === 'gsat' ? '返回學測刷題' : session.filters.track === 'cap' ? '返回會考歷屆' : '再練一組'}</button>
      </div>
    </section>;
  }
  const current = view === 'review' ? session.questions.find(q => q.id === reviewIds[index]) : session.questions[index];
  const attempt = session.attempts.find(a => a.question_id === current?.id);
  const reviewing = view === 'review';
  const length = reviewing ? reviewIds.length : session.questions.length;
  const isPaperMode = session.filters.mode === 'paper' || Boolean(session.filters.paper_id);
  const isAiQuiz = session.source === 'ai';
  const sessionHeading = isAiQuiz && session.title
    ? `${session.title}${reviewing ? ' · 檢討' : ''}`
    : session.filters.paper_title
      ? `${session.filters.paper_title}${reviewing ? ' · 檢討' : ' · 整份考卷'}`
      : `${session.filters.subject}${reviewing ? '檢討' : '練習'}`;
  return <>
    <div className="session-title">
      <div>
        <h1>{sessionHeading}</h1>
        {isAiQuiz && session.note && <p className="ai-session-note">{session.note}</p>}
      </div>
      {isAiQuiz && timeLeftSec !== null && !reviewing && (
        <div className={`ai-countdown ${timeLeftSec === 0 ? "is-over" : ""}`} role="status">
          <Clock size={14} />
          {timeLeftSec === 0
            ? "建議時間已到（仍可繼續作答）"
            : `剩餘 ${Math.floor(timeLeftSec / 60)}:${String(timeLeftSec % 60).padStart(2, "0")}`}
        </div>
      )}
      {reviewing && <div className="actions"><button className="secondary" disabled={reviewBusy} onClick={() => startReview(!reviewAll)}>{reviewAll ? '只看錯題與待自評' : '查看全部已答題'}</button><button className="secondary" disabled={reviewBusy} onClick={() => setView('summary')}>回到成果</button></div>}
    </div>
    {skipNotice && <div className="notice" role="status">{skipNotice}</div>}
    <div className="progress-meta"><span>{length ? `第 ${index + 1} / ${length} 題${isPaperMode && current?.section_title ? ` · ${current.section_title}` : ''}` : '沒有需要檢討的題目'}</span><span>{reviewing ? '← → 切換檢討題目' : `已填答 ${answered} / ${session.questions.length} 題`}</span></div>
    <div className="progress-track"><span style={{width: `${answered / session.questions.length * 100}%`}} /></div>
    {!reviewing && <div className="question-nav">{session.questions.map((q, i) => {
      const rawNum = isPaperMode ? (q.display_number || q.number || String(i + 1)) : String(i + 1);
      const navLabel = rawNum.replace(/^0+(?=\d)/, '');
      return <button key={q.id} title={`第 ${navLabel} 題`} aria-label={`前往第 ${i + 1} 題`} aria-current={index === i ? 'step' : undefined}
        disabled={busy || retry} className={(index === i ? 'current ' : '') + (session.attempts.some(a => a.question_id === q.id) || hasAnswer(shownWorks[q.id]) ? 'done' : '')}
        onClick={() => setIndex(i)}>{navLabel}</button>;
    })}</div>}
    {!reviewing && !retry && !!drafts.errors.length && <div className="notice error" role="alert">{drafts.errors[0]} 答案仍保留於本頁。</div>}
    {!reviewing && !retry && Object.entries(drafts.conflicts).map(([qid, server]) => {
      const number = session.questions.findIndex(q => q.id === qid) + 1;
      const local = drafts.works[qid];
      const showAnswer = (work: Work) => (Array.isArray(work.answer) ? work.answer.join('、') : work.answer) || '未填答';
      return <section className="panel" role="group" aria-label={`第 ${number} 題草稿衝突`} key={qid}>
        <h2>第 {number} 題：本機與伺服器草稿不同</h2>
        <p>本機內容已保留。請比較後選擇，再繼續同步與交卷。</p>
        <div className="actions">
          {[{label: '本機', work: local}, {label: '伺服器', work: server}].map(({label, work}) => {
            return <div key={label}><strong>{label}</strong>
              <p style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>答案：{showAnswer(work)}</p>
              <p style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>筆記：{work.note || '無'}</p>
              <p>自信：{{sure: '確定', unsure: '不確定', guess: '猜測'}[work.confidence] || '未設定'} · 作答時間：{work.elapsed} 秒</p>
            </div>;
          })}
        </div>
        <div className="actions">
          <button className="primary" disabled={busy || retry} onClick={() => drafts.resolve(qid, 'local')}>保留本機內容並同步</button>
          <button className="secondary" disabled={busy || retry} onClick={() => drafts.resolve(qid, 'server')}>使用伺服器草稿</button>
        </div>
      </section>;
    })}
    <div ref={swipeRef} className="session-swipe-area">
      {current && <QuestionWork key={current.id + token + view} q={current} sid={sid} token={token} api={api}
        work={attempt ? {...attempt, revision: 0} : shownWorks[current.id]} attempt={attempt} reviewing={reviewing}
        locked={completed || busy || retry || confirm} onWork={partial => drafts.change(current.id, partial)} onAttempt={onAttempt}
        onSkipBroken={() => void skipBrokenQuestion(current.id)}
        onMove={move} onReviewBusy={setReviewBusy} onReviewError={setReviewError} />}
    </div>
    <div className="question-bottom batch-toolbar">
      <button className="secondary" disabled={index === 0 || busy || retry || reviewBusy || reviewError} onClick={() => move(-1)}><ArrowLeft size={16} />上一題</button>
      <span>{reviewing ? '集中檢討' : '← → 切題 · 交卷前皆可修改'}</span>
      <button className="secondary" disabled={index >= length - 1 || busy || retry || reviewBusy || reviewError} onClick={() => move(1)}>下一題<ArrowRight size={16} /></button>
      {!reviewing && <button className="primary" disabled={!answered || busy || (!retry && Object.keys(drafts.conflicts).length > 0)} onClick={() => setConfirm(true)}>{retry ? '重試交卷' : '交卷'}</button>}
    </div>
    {confirm && <div className="batch-overlay"><section className="panel batch-dialog" role="dialog" aria-modal="true" aria-labelledby="batch-title" tabIndex={-1}>
      <h2 id="batch-title">{retry ? '確認交卷結果' : '確認交卷'}</h2>
      <p>已填答 {answered} 題，未填答 {missing.length} 題。交卷後答案將鎖定，{session.filters.subject === '機車筆試' ? '未答題會納入診斷缺口。' : '未答題不計錯。'}</p>
      {retry && <p>上次交卷尚未確認成功，請重試同一份答案。</p>}
      {!snapshotStored && pending.current && <p role="alert" className="error">本機無法保存交卷快照；快照只保留於本頁。請勿關閉或重新載入，確認交卷完成後再離開。</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <div className="actions">
        <button className="primary" disabled={busy} onClick={() => void handIn()}>{busy ? '交卷中…' : retry ? '重試交卷' : '確認交卷'}</button>
        <button className="secondary" disabled={busy || retry} onClick={() => setConfirm(false)}>返回作答</button>
        {!!missing.length && <button className="secondary" disabled={busy || retry} onClick={() => {setIndex(session.questions.indexOf(missing[0])); setConfirm(false);}}>前往第一題未答</button>}
      </div>
    </section></div>}
  </>;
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
        <div className="image-loading">題目附圖載入中…</div>
      )}
      {zoom && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="題目附圖放大"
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

function formatDifficulty(diff?: string): string {
  if (!diff) return "";
  const m = diff.match(/([1-6])\s*(?:\/\s*6|級)/);
  if (m) return `難度 ${m[1]}`;
  const stars = (diff.match(/★/g) || []).length;
  if (stars > 0) return `難度 ${stars}`;
  const d = diff.match(/[1-6]/);
  if (d) return `難度 ${d[0]}`;
  const cleaned = diff.replace(/[★☆]/g, "").trim();
  return cleaned ? `難度 ${cleaned}` : "";
}

function cleanDifficultyTooltip(diff?: string): string {
  if (!diff) return "";
  const cleaned = diff.replace(/[★☆]/g, "").replace(/^[（(]\s*/, "").replace(/\s*[）)]$/, "").trim();
  return cleaned ? `難度評級：${cleaned}` : formatDifficulty(diff);
}

type QuestionFeedbackItem = {
  id: string;
  user_id: string;
  session_id?: string | null;
  question_id: string;
  category: string;
  content: string;
  status: string;
  created: number;
};

const feedbackCategories: { id: string; label: string; desc: string }[] = [
  { id: "question_error", label: "題目出錯", desc: "題幹敘述有誤、漏字錯字或題意不明" },
  { id: "option_error", label: "選項有誤", desc: "選項內容錯誤、重複或選項缺漏" },
  { id: "answer_error", label: "答案錯誤", desc: "參考答案／標準答案不正確或有爭議" },
  { id: "explanation_error", label: "詳解有誤", desc: "解析說明有誤、步驟跳躍或矛盾" },
  { id: "rendering_error", label: "排版渲染", desc: "數學公式 KaTeX 錯誤、符號或圖片異常" },
  { id: "other", label: "其他問題", desc: "其他任何疑問或反饋" },
];

function FeedbackModal({
  q,
  sid,
  api,
  onClose,
}: {
  q: Question;
  sid?: string;
  api: Api;
  onClose: () => void;
}) {
  const [category, setCategory] = useState("question_error");
  const [content, setContent] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [history, setHistory] = useState<QuestionFeedbackItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(true);

  useEffect(() => {
    let alive = true;
    api("/questions/" + encodeURIComponent(q.id) + "/feedback")
      .then((data: QuestionFeedbackItem[]) => {
        if (alive) setHistory(data);
      })
      .catch(() => {})
      .finally(() => {
        if (alive) setLoadingHistory(false);
      });
    return () => {
      alive = false;
    };
  }, [q.id]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanContent = content.trim();
    if (!cleanContent) {
      setError("請填寫具體回饋內容");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const res: QuestionFeedbackItem = await api(
        "/questions/" + encodeURIComponent(q.id) + "/feedback",
        {
          method: "POST",
          body: JSON.stringify({
            category,
            content: cleanContent,
            session_id: sid || null,
          }),
        }
      );
      setSuccess(true);
      setHistory((prev) => [res, ...prev]);
      setContent("");
    } catch (err) {
      setError((err as Error).message || "送出失敗，請稍後再試");
    } finally {
      setSubmitting(false);
    }
  };

  const parsed = parseQuestion(q);
  const snippet = (parsed.stem || q.body || "").replace(/[\r\n]+/g, " ").trim();
  const truncatedSnippet = snippet.length > 90 ? snippet.slice(0, 90) + "…" : snippet;

  return (
    <div
      className="modal-backdrop feedback-backdrop"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="題目問題回饋"
    >
      <div
        className="modal feedback-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="feedback-modal-header">
          <div className="feedback-modal-title">
            <span className="feedback-title-icon-badge">
              <Flag size={18} />
            </span>
            <div>
              <h2>題目問題回饋</h2>
              <span className="feedback-question-meta">
                {q.subject} · {yearLabel(q.year, q.subject)} · 第 {q.number} 題
              </span>
            </div>
          </div>
          <button
            type="button"
            className="feedback-close-btn"
            onClick={onClose}
            aria-label="關閉回饋視窗"
          >
            <X size={18} />
          </button>
        </div>

        {truncatedSnippet && (
          <div className="feedback-stem-preview">
            <span className="preview-label">題目摘要：</span>
            <span className="preview-content">{truncatedSnippet}</span>
          </div>
        )}

        {success ? (
          <div className="feedback-success-card">
            <div className="feedback-success-icon">
              <CheckCircle2 size={36} />
            </div>
            <h3>感謝你的回饋！</h3>
            <p>你的回報已送達系統，我們會儘速核對並修正。</p>
            <div className="feedback-success-actions">
              <button
                type="button"
                className="primary"
                onClick={onClose}
                autoFocus
              >
                返回答題
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => setSuccess(false)}
              >
                再回報其他問題
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="feedback-form">
            <label className="feedback-field-label">問題類型</label>
            <div className="feedback-category-grid">
              {feedbackCategories.map((c) => (
                <button
                  type="button"
                  key={c.id}
                  className={
                    category === c.id
                      ? "feedback-cat-btn selected"
                      : "feedback-cat-btn"
                  }
                  onClick={() => setCategory(c.id)}
                >
                  <span className="cat-name">{c.label}</span>
                  <span className="cat-desc">{c.desc}</span>
                </button>
              ))}
            </div>

            <div className="feedback-field-row">
              <label className="feedback-field-label" htmlFor="feedback-text">
                詳細說明 <span className="req">*</span>
              </label>
              <span className="char-count">{content.length} / 5000</span>
            </div>
            <textarea
              id="feedback-text"
              className="feedback-textarea"
              rows={4}
              maxLength={5000}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder={`請描述具體問題，例如：\n• 題幹或公式第幾行有錯字／漏字\n• 選項內容有誤或缺少選項\n• 參考答案應為某選項，原因為何\n• 詳解觀念說明不清楚等…`}
              disabled={submitting}
              required
            />

            {error && (
              <div className="notice error feedback-error" role="alert">
                {error}
              </div>
            )}

            <div className="feedback-modal-actions">
              <button
                type="button"
                className="secondary"
                onClick={onClose}
                disabled={submitting}
              >
                取消
              </button>
              <button
                type="submit"
                className="primary"
                disabled={submitting || !content.trim()}
              >
                <Send size={15} />
                {submitting ? "送出中…" : "送出回饋"}
              </button>
            </div>
          </form>
        )}

        {history.length > 0 && (
          <div className="feedback-history-section">
            <div className="feedback-history-header">
              <h4>你先前對此題的回報（{history.length} 筆）</h4>
            </div>
            <div className="feedback-history-list">
              {history.map((item) => {
                const cat =
                  feedbackCategories.find((c) => c.id === item.category)?.label ||
                  item.category;
                return (
                  <div key={item.id} className="feedback-history-item">
                    <div className="history-item-top">
                      <span className="history-item-badge">{cat}</span>
                      <span className="history-item-time">
                        {new Date(item.created * 1000).toLocaleString("zh-TW", {
                          month: "numeric",
                          day: "numeric",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                    </div>
                    <div className="history-item-content">{item.content}</div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function QuestionWork({q, sid, token, api, work, attempt, reviewing, locked, onWork, onAttempt, onSkipBroken, onMove, onReviewBusy, onReviewError}: {
  q: Question; sid: string; token: string; api: Api; work: Work; attempt?: Attempt;
  reviewing: boolean; locked: boolean; onWork: (partial: Partial<Work>) => void;
  onAttempt: (a: Attempt) => void; onSkipBroken: () => void; onMove: (delta: number) => void;
  onReviewBusy: (busy: boolean) => void; onReviewError: (error: boolean) => void;
}) {
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const [located, setLocated] = useState(-1);
  const [supplementOpen, setSupplementOpen] = useState(q.subject === "機車筆試" || !!work?.note);
  const workElement = useRef<HTMLDivElement>(null);
  const currentWork = useRef(work);
  currentWork.current = work;
  const disabled = locked || !!attempt || reviewing;
  const parsed = parseQuestion(q);
  const change = onWork;
  const seconds = work?.elapsed || 0;
  const select = (value: string) => {
    const selected = Array.isArray(work.answer) ? work.answer : [];
    change({answer: parsed.interactionKind === 'single' ? [value] : selected.includes(value) ? selected.filter(v => v !== value) : [...selected, value]});
  };
  useEffect(() => {
    const panel = workElement.current?.querySelector<HTMLElement>('.question-panel');
    panel?.focus({preventScroll: true});
    panel?.scrollIntoView({block: 'start'});
  }, [q.id]);
  useEffect(() => {
    if (disabled) return;
    const timer = setInterval(() => {
      if (!document.hidden) onWork({elapsed: Math.min(86400, (currentWork.current?.elapsed || 0) + 1)});
    }, 1000);
    return () => clearInterval(timer);
  }, [disabled, q.id]);
  useEffect(() => {
    const handle = (event: KeyboardEvent) => {
      if (feedbackOpen || document.querySelector('[role="dialog"]') || event.isComposing || event.repeat || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest('textarea, select, [contenteditable]:not([contenteditable="false"]), button, a, summary, input:not([type="radio"]):not([type="checkbox"])')) return;
      if (['ArrowLeft', 'ArrowRight', 'Enter'].includes(event.key)) {
        event.preventDefault();
        onMove(event.key === 'ArrowLeft' ? -1 : 1);
        return;
      }
      if (disabled || !parsed.options.length) return;
      const key = event.key.toUpperCase();
      let next = /^[A-E]$/.test(key) ? key.charCodeAt(0) - 65 : /^[1-5]$/.test(key) ? Number(key) - 1 : -1;
      if (['ArrowDown', 'ArrowUp'].includes(event.key)) {
        const selected = Array.isArray(work.answer) ? work.answer : [];
        const current = located >= 0 ? located : parsed.options.findIndex(opt => selected.includes(opt.value));
        next = current < 0 ? (event.key === 'ArrowDown' ? 0 : parsed.options.length - 1)
          : Math.max(0, Math.min(parsed.options.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)));
      }
      if (event.key === ' ') {
        event.preventDefault();
        if (parsed.interactionKind === 'multiple' && located >= 0) select(parsed.options[located].value);
        return;
      }
      if (next < 0 || !parsed.options[next]) return;
      event.preventDefault();
      setLocated(next);
      if (parsed.interactionKind === 'single') select(parsed.options[next].value);
      workElement.current?.querySelectorAll<HTMLElement>('.option')[next]?.focus();
    };
    window.addEventListener('keydown', handle);
    return () => window.removeEventListener('keydown', handle);
  });
  const interactionLabels: Record<string, string> = {single: '單選題', multiple: '多選題', fill: '填答題', essay: '非選／申論題', written: '非選題'};
  return (
    <div className="work-grid" ref={workElement}>
      <section className="panel question-panel" tabIndex={-1}>
        <div className="question-tags">
          <span>{q.exam_track === "gsat" ? `${q.year} 學測` : q.exam_track === "cap" ? `${q.year} 會考` : q.exam_track === "apcs" ? `APCS ${q.year || ""}`.trim() : yearLabel(q.year, q.subject)}</span>
          {q.sub_subject && <span>{q.sub_subject}</span>}
          <span>{interactionLabels[q.question_type || ''] || q.question_type || interactionLabels[parsed.interactionKind] || labels[q.kind]}</span>
          {q.difficulty && (
            <span className="difficulty-tag" title={cleanDifficultyTooltip(q.difficulty)}>
              {formatDifficulty(q.difficulty)}
            </span>
          )}
          <span>第 {q.display_number || q.number} 題</span>
          <button
            type="button"
            className="question-feedback-trigger"
            onClick={() => setFeedbackOpen(true)}
            title="題目或答案有問題？提出回報"
            aria-label="問題回報"
          >
            <Flag size={13} />
            <span>問題回饋</span>
          </button>
        </div>
        <h2>{q.concept}</h2>
        <p className="question-provenance" aria-label="內容校對狀態">{q.review_status === 'verified' ? '題幹與答案已校對' : '題幹與答案待校對'}</p>
        {q.content_origin === "adapted" && <p className="question-provenance">改編題 · {q.source_summary}</p>}
        {q.content_origin !== "adapted" && q.source_summary && <p className="question-provenance">{q.source_summary}</p>}
        {parsed.passage && (
          <div className="passage-block" aria-label="題組閱讀文章">
            <div className="passage-header">題組文章閱讀</div>
            <div className="passage-body">{math(parsed.passage)}</div>
          </div>
        )}
        <div className="question-instruction">{math(parsed.displayStem || parsed.stem)}</div>

        {/* Display question images directly under stem */}
        {q.images && q.images.length > 0 && (
          <div className="question-images">
            {q.images.map((img, i) => (
              <SecureImage
                key={i}
                token={token}
                url={`/study/api/media/${q.id}/question/${i}`}
                alt={`第 ${q.display_number || q.number} 題題目附圖 ${i + 1}`}
              />
            ))}
          </div>
        )}

        {/* Unified answering area: directly below question prompt */}
        {(!reviewing || parsed.options.length > 0) && (
          <div className="question-interactive-answer">
            {!attempt && (
              <legend className="interaction-legend">
                {parsed.interactionKind === "multiple"
                  ? "可複選，全部選項相符才算答對"
                  : parsed.interactionKind === "single"
                    ? "選擇一個答案"
                    : parsed.interactionKind === "fill"
                      ? "請在下方填答框輸入答案"
                      : "先在紙上計算或思考，再輸入完整申論內容"}
              </legend>
            )}
            {!attempt && (parsed.interactionKind === "fill" || parsed.interactionKind === "essay") ? (
              <textarea
                aria-label="你的答案"
                rows={parsed.interactionKind === "fill" ? 2 : 4}
                value={typeof work.answer === "string" ? work.answer : ""}
                onChange={(e) => change({ answer: e.target.value })}
                disabled={disabled}
                placeholder={
                  parsed.interactionKind === "fill"
                    ? "輸入填答答案（例如數值、算式或簡短字詞）"
                    : "輸入答案；整組交卷後對照參考答案自評"
                }
              />
            ) : !reviewing && attempt && parsed.options.length === 0 ? <p>{formatAnswer(attempt.answer)}</p> : parsed.options.length > 0 ? (
              <><p className="interaction-legend">{parsed.interactionKind === 'single' ? 'A–E / 1–5 / ↑↓ 直接選定答案' : 'A–E / 1–5 / ↑↓ 定位 · 空白鍵勾選／取消'} · ← → 切題</p><div className="options" role={parsed.interactionKind === 'single' ? 'radiogroup' : 'group'} aria-label="答案選項">
                {parsed.options.map((opt, i) => {
                  const selected = Array.isArray(work.answer) && work.answer.includes(opt.value);
                  return <div key={opt.value} role={parsed.interactionKind === 'single' ? 'radio' : 'checkbox'} aria-checked={selected} aria-disabled={disabled}
                    aria-label={`${opt.label} ${opt.text || ''}`} tabIndex={disabled ? -1 : located < 0 ? (i === 0 ? 0 : -1) : located === i ? 0 : -1}
                    className={`option ${selected ? 'selected' : ''} ${located === i ? 'located' : ''} ${disabled ? 'disabled' : ''}`}
                    onFocus={() => setLocated(i)} onClick={() => {if (!disabled) {setLocated(i); select(opt.value);}}}>
                    {parsed.interactionKind === 'multiple' && <span className="multi-check" aria-hidden="true">{selected ? '✓' : ''}</span>}
                    <span className="option-badge">{opt.label}</span>
                    <div className="option-content">{opt.text && opt.text !== opt.label ? <span className="option-text">{math(opt.displayText || opt.text)}</span> : <span className="option-caption">選項 {opt.label}</span>}</div>
                  </div>;
                })}
              </div></>
            ) : null}
          </div>
        )}
      </section>
      <aside className="answer-panel panel">
        <div className="answer-heading">
          <h2>{reviewing ? "作答結果" : "補充紀錄"}</h2>
          <span>
            <Clock size={14} />
            {Math.floor((attempt?.elapsed ?? seconds) / 60)}:
            {String((attempt?.elapsed ?? seconds) % 60).padStart(2, "0")}
          </span>
        </div>
        {!reviewing ? (
          <>
            {attempt && (
              <p>{attempt.skipped_broken ? '此題已標記有誤並略過（不計入正確率與錯題）。' : '此題先前已提交，答案已鎖定；交卷後一起檢討。'}</p>
            )}
            <div className="question-quick-actions">
              <button
                type="button"
                disabled={disabled}
                aria-pressed={Boolean(work.uncertain)}
                className={`quick-action-btn ${work.uncertain ? 'is-active' : ''}`}
                onClick={() => change({uncertain: !work.uncertain})}
              >
                沒把握／猜的
              </button>
              <button
                type="button"
                disabled={disabled}
                className="quick-action-btn is-skip"
                onClick={onSkipBroken}
              >
                題目有誤・略過不計分
              </button>
            </div>
            <details open={supplementOpen} onToggle={e => setSupplementOpen(e.currentTarget.open)}><summary>筆記與把握度（選填）</summary>
            <fieldset disabled={disabled}>
              <label className="field-title">
                對這題有多大把握？ <small>選填</small>
              </label>
              <div className="confidence">
                {["sure", "unsure", "guess"].map((v) => (
                  <button
                    type="button"
                    key={v}
                    disabled={disabled}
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
                  disabled={disabled}
                  value={work.note}
                  onChange={(e) => change({ note: e.target.value })}
                  placeholder="記下思路，或卡住的地方…"
                  maxLength={5000}
                />
              </label>
            </fieldset>
            </details>
          </>
        ) : (
          attempt && <Result
            attempt={attempt}
            token={token}
            api={api}
            onChange={onAttempt}
            onBusy={onReviewBusy}
            onError={onReviewError}
            onOpenFeedback={() => setFeedbackOpen(true)}
          />
        )}
      </aside>
      {feedbackOpen && (
        <FeedbackModal
          q={q}
          sid={sid}
          api={api}
          onClose={() => setFeedbackOpen(false)}
        />
      )}
    </div>
  );
}
function Result({
  attempt: a,
  token,
  api,
  onChange,
  onOpenFeedback,
  onBusy,
  onError,
}: {
  attempt: Attempt;
  token: string;
  api: Api;
  onChange: (a: Attempt) => void;
  onOpenFeedback?: () => void;
  onBusy?: (busy: boolean) => void;
  onError?: (error: boolean) => void;
}) {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const retryChange = useRef<{result?: string; reason?: string}>({});
  async function change(result?: string, reason?: string) {
    retryChange.current = {result, reason};
    setBusy(true); onBusy?.(true);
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
      setError(""); onError?.(false);
    } catch (e) {
      setError((e as Error).message); onError?.(true);
    } finally {
      setBusy(false); onBusy?.(false);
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
        {a.source_reference&&<p><a href={"#term/"+a.source_reference.id}>查看完整原卷與來源答案 →</a></p>}
        {a.reference_images.map((_, i) => (
          <SecureImage
            key={i}
            token={token}
            url={`/study/api/media/${a.question_id}/answer/${i}`}
            alt="此小題參考答案圖"
          />
        ))}
        {(a.explanation || (a.question as any)?.explanation) ? (
          <div className="explanation-box">
            <label>詳解說明</label>
            <div className="explanation-text">{math(a.explanation || (a.question as any)?.explanation)}</div>
          </div>
        ) : (
          <small>依原卷簡答核對；本題未另附完整詳解。</small>
        )}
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
          {error} <button disabled={busy} onClick={() => change(retryChange.current.result, retryChange.current.reason)}>重試儲存</button><button disabled={busy} onClick={() => {setError(""); onError?.(false);}}>稍後自評</button>
        </p>
      )}
      {onOpenFeedback && (
        <button
          type="button"
          className="feedback-result-trigger"
          onClick={onOpenFeedback}
        >
          <Flag size={14} />
          <span>題目、答案或解析有問題？提出回報</span>
        </button>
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
