import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  Headphones,
  Layers,
  RotateCcw,
  Search,
  Sparkles,
  Star,
  Volume2,
  XCircle,
} from "lucide-react";
import "./vocab.css";

type Api = (path: string, init?: RequestInit) => Promise<any>;

type VocabGroup = {
  topic_group: string;
  theme: string;
  group_order: number;
  word_count: number;
  seen_count: number;
  mastered_count: number;
  wrong_count: number;
  mastery_pct: number;
};

type VocabSessionSummary = {
  id: string;
  title: string;
  note: string;
  topic_group: string;
  question_mode: "en_to_zh" | "zh_to_en" | "listening" | "mixed";
  total_questions: number;
  answered_count: number;
  correct_count: number;
  accuracy: number | null;
  completed: boolean;
  scheduled_date: string;
  source: string;
  assigned_by: string;
  created_at: number;
  submitted_at: number;
};

type VocabOverview = {
  total_words: number;
  seen_words: number;
  mastered_words: number;
  wrong_book_count: number;
  starred_count: number;
  due_count: number;
  mastery_pct: number;
  themes: string[];
  groups: VocabGroup[];
  assigned_sessions: VocabSessionSummary[];
};

type VocabWord = {
  id: number;
  word: string;
  pos: string;
  pos_zh: string;
  meaning_zh: string;
  example_en: string;
  example_zh: string;
  topic_group: string;
  group_order: number;
  mastery_level: number;
  seen_count: number;
  correct_count: number;
  wrong_count: number;
  streak: number;
  is_starred: boolean;
  last_result: string;
};

type VocabQuizOption = {
  label: string;
  text: string;
};

type VocabQuizQuestion = {
  index: number;
  word_id: number;
  word?: string;
  pos: string;
  pos_zh: string;
  meaning_zh?: string;
  topic_group: string;
  question_mode: "en_to_zh" | "zh_to_en" | "listening";
  prompt: string;
  audio_word: string;
  options: VocabQuizOption[];
  correct_label?: string;
  correct_text?: string;
  user_answer?: string;
  is_correct?: boolean;
};

type VocabSessionDetail = VocabSessionSummary & {
  questions: VocabQuizQuestion[];
};

type TabKey = "groups" | "flashcards" | "quiz" | "wrong";
type QuizMode = "en_to_zh" | "zh_to_en" | "listening" | "mixed";

const MODE_LABELS: Record<QuizMode, string> = {
  en_to_zh: "看英選中",
  zh_to_en: "看中選英",
  listening: "聽音選字",
  mixed: "綜合混考",
};

function speakEnglish(text: string, rate = 0.95): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    return false;
  }
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = "en-US";
    utter.rate = rate;
    const voices = window.speechSynthesis.getVoices();
    const enVoice =
      voices.find((v) => v.lang === "en-US" && !v.localService) ||
      voices.find((v) => v.lang.startsWith("en-US")) ||
      voices.find((v) => v.lang.startsWith("en"));
    if (enVoice) utter.voice = enVoice;
    window.speechSynthesis.speak(utter);
    return true;
  } catch {
    return false;
  }
}

export function Vocab({
  api,
  initialSessionId,
  onNavigate,
}: {
  api: Api;
  initialSessionId?: string;
  onNavigate: (path: string) => void;
}) {
  const [overview, setOverview] = useState<VocabOverview | null>(null);
  const [tab, setTab] = useState<TabKey>("groups");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [ttsNotice, setTtsNotice] = useState("");

  // Theme & search filter for groups
  const [selectedTheme, setSelectedTheme] = useState("全部");
  const [groupSearch, setGroupSearch] = useState("");

  // Flashcards state
  const [deckTitle, setDeckTitle] = useState("");
  const [deckGroup, setDeckGroup] = useState("");
  const [deckFilter, setDeckFilter] = useState<"all" | "wrong" | "starred">("all");
  const [deckWords, setDeckWords] = useState<VocabWord[]>([]);
  const [cardIndex, setCardIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [slowSpeech, setSlowSpeech] = useState(false);
  const [showDeckList, setShowDeckList] = useState(false);

  // Wrong book / Starred list
  const [bookSubTab, setBookSubTab] = useState<"wrong" | "starred">("wrong");
  const [bookWords, setBookWords] = useState<VocabWord[]>([]);
  const [bookSearch, setBookSearch] = useState("");

  // Quiz launcher state
  const [quizMode, setQuizMode] = useState<QuizMode>("en_to_zh");
  const [quizScope, setQuizScope] = useState<"random" | "group" | "wrong_first" | "wrong_only">("random");
  const [quizGroup, setQuizGroup] = useState("");
  const [quizCount, setQuizCount] = useState(10);
  const [recentSessions, setRecentSessions] = useState<VocabSessionSummary[]>([]);

  // Active quiz session state
  const [activeSession, setActiveSession] = useState<VocabSessionDetail | null>(null);
  const [quizIndex, setQuizIndex] = useState(0);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, string>>({});
  const quizStartRef = useRef<number>(Date.now());

  const playWord = useCallback(
    (word: string, forceSlow?: boolean) => {
      const ok = speakEnglish(word, (forceSlow ?? slowSpeech) ? 0.72 : 0.95);
      if (!ok) {
        setTtsNotice("此瀏覽器不支援語音朗讀（Web Speech API），請改用 Chrome / Edge / Safari。");
      } else {
        setTtsNotice("");
      }
    },
    [slowSpeech],
  );

  const loadOverview = useCallback(async () => {
    try {
      setError("");
      const data: VocabOverview = await api("/vocab/overview");
      setOverview(data);
      if (!quizGroup && data.groups.length > 0) {
        setQuizGroup(data.groups[0].topic_group);
      }
    } catch (e) {
      setError((e as Error).message);
    }
  }, [api, quizGroup]);

  const loadRecentSessions = useCallback(async () => {
    try {
      const rows: VocabSessionSummary[] = await api("/vocab/sessions?limit=15");
      if (Array.isArray(rows)) setRecentSessions(rows);
    } catch {
      // ignore non-critical list errors
    }
  }, [api]);

  const openSession = useCallback(
    async (sid: string) => {
      setBusy(true);
      setError("");
      try {
        const s: VocabSessionDetail = await api(`/vocab/sessions/${sid}`);
        setActiveSession(s);
        setQuizIndex(0);
        const restored: Record<string, string> = {};
        for (const q of s.questions) {
          if (q.user_answer) restored[String(q.word_id)] = q.user_answer;
        }
        setQuizAnswers(restored);
        quizStartRef.current = Date.now();
        setTab("quiz");
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [api],
  );

  useEffect(() => {
    void loadOverview();
    void loadRecentSessions();
  }, [loadOverview, loadRecentSessions]);

  useEffect(() => {
    if (initialSessionId) {
      void openSession(initialSessionId);
    } else {
      setActiveSession(null);
    }
  }, [initialSessionId, openSession]);

  // Auto-speak in listening quiz mode when moving to a new unanswered question
  useEffect(() => {
    if (!activeSession || activeSession.completed) return;
    const current = activeSession.questions[quizIndex];
    if (current && current.question_mode === "listening") {
      playWord(current.audio_word);
    }
  }, [activeSession, quizIndex, playWord]);

  const openFlashcards = async (opts: { topicGroup?: string; filter?: "all" | "wrong" | "starred"; title?: string }) => {
    setBusy(true);
    setError("");
    try {
      const params = new URLSearchParams();
      params.set("limit", "200");
      if (opts.topicGroup) params.set("topic_group", opts.topicGroup);
      if (opts.filter && opts.filter !== "all") params.set("filter", opts.filter);
      const res = await api(`/vocab/words?${params.toString()}`);
      setDeckWords(res.items || []);
      setDeckGroup(opts.topicGroup || "");
      setDeckFilter(opts.filter || "all");
      setDeckTitle(
        opts.title ||
          (opts.topicGroup
            ? opts.topicGroup
            : opts.filter === "wrong"
              ? "錯字本複習"
              : opts.filter === "starred"
                ? "星號收藏單字"
                : "全部單字"),
      );
      setCardIndex(0);
      setFlipped(false);
      setTab("flashcards");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const loadBookWords = useCallback(
    async (kind: "wrong" | "starred", queryText = "") => {
      setBusy(true);
      setError("");
      try {
        const params = new URLSearchParams();
        params.set("filter", kind);
        params.set("limit", "200");
        if (queryText.trim()) params.set("q", queryText.trim());
        const res = await api(`/vocab/words?${params.toString()}`);
        setBookWords(res.items || []);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [api],
  );

  useEffect(() => {
    if (tab === "wrong") {
      void loadBookWords(bookSubTab, bookSearch);
    }
  }, [tab, bookSubTab, bookSearch, loadBookWords]);

  const rateFlashcard = async (result: "correct" | "wrong" | "unsure") => {
    const current = deckWords[cardIndex];
    if (!current) return;
    setBusy(true);
    try {
      const updated = await api("/vocab/review", {
        method: "POST",
        body: JSON.stringify({
          word_id: current.id,
          result,
          question_mode: "flashcard",
        }),
      });
      setDeckWords((prev) =>
        prev.map((w) =>
          w.id === current.id
            ? {
                ...w,
                mastery_level: updated.mastery_level,
                seen_count: updated.seen_count,
                correct_count: updated.correct_count,
                wrong_count: updated.wrong_count,
                streak: updated.streak,
                last_result: updated.last_result,
              }
            : w,
        ),
      );
      setFlipped(false);
      if (cardIndex < deckWords.length - 1) {
        setCardIndex((i) => i + 1);
      }
      void loadOverview();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const toggleStar = async (wordId: number) => {
    try {
      const res = await api(`/vocab/words/${wordId}/star`, {
        method: "PATCH",
        body: JSON.stringify({}),
      });
      setDeckWords((prev) => prev.map((w) => (w.id === wordId ? { ...w, is_starred: res.is_starred } : w)));
      setBookWords((prev) => prev.map((w) => (w.id === wordId ? { ...w, is_starred: res.is_starred } : w)));
      void loadOverview();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const startQuiz = async (opts?: {
    mode?: QuizMode;
    topicGroup?: string;
    wrongOnly?: boolean;
    wrongFirst?: boolean;
    count?: number;
    wordIds?: number[];
    title?: string;
  }) => {
    setBusy(true);
    setError("");
    try {
      const mode = opts?.mode || quizMode;
      const body: Record<string, any> = {
        question_mode: mode,
        count: opts?.count || quizCount,
      };
      if (opts?.title) body.title = opts.title;
      if (opts?.wordIds?.length) {
        body.word_ids = opts.wordIds;
      } else if (opts?.wrongOnly ?? quizScope === "wrong_only") {
        body.wrong_only = true;
      } else if (opts?.wrongFirst ?? quizScope === "wrong_first") {
        body.wrong_first = true;
      } else if (opts?.topicGroup || (quizScope === "group" && quizGroup)) {
        body.topic_group = opts?.topicGroup || quizGroup;
      }
      const created: VocabSessionDetail = await api("/vocab/sessions", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setActiveSession(created);
      setQuizIndex(0);
      setQuizAnswers({});
      quizStartRef.current = Date.now();
      setTab("quiz");
      onNavigate(`vocab/session/${created.id}`);
      void loadRecentSessions();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const submitActiveQuiz = async () => {
    if (!activeSession || activeSession.completed) return;
    setBusy(true);
    setError("");
    try {
      const elapsedMs = Math.max(0, Date.now() - quizStartRef.current);
      const graded: VocabSessionDetail = await api(`/vocab/sessions/${activeSession.id}/submit`, {
        method: "POST",
        body: JSON.stringify({
          answers: quizAnswers,
          elapsed_ms: elapsedMs,
        }),
      });
      setActiveSession(graded);
      void loadOverview();
      void loadRecentSessions();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const filteredGroups = useMemo(() => {
    if (!overview) return [];
    const q = groupSearch.trim().toLowerCase();
    return overview.groups.filter((g) => {
      if (selectedTheme !== "全部" && g.theme !== selectedTheme) return false;
      if (q && !g.topic_group.toLowerCase().includes(q) && !g.theme.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [overview, selectedTheme, groupSearch]);

  const currentCard = deckWords[cardIndex];
  const currentQuizQ = activeSession?.questions[quizIndex];
  const answeredQuizCount = activeSession
    ? activeSession.questions.filter((q) => Boolean(quizAnswers[String(q.word_id)])).length
    : 0;

  return (
    <div className="vocab-page">
      <section className="vocab-hero">
        <div className="vocab-hero-top">
          <div>
            <span className="eyebrow">MOE JUNIOR HIGH 1200 VOCABULARY</span>
            <h1>國中基礎 1200 單字</h1>
            <p>主題分組單字卡、瀏覽器英聽發音、看英選中／看中選英／聽音選字測驗與自動錯字本。</p>
          </div>
          <div className="vocab-hero-actions">
            <button
              type="button"
              className="primary"
              disabled={busy}
              onClick={() => void startQuiz({ mode: "en_to_zh", count: 10 })}
            >
              <Sparkles size={16} /> 隨機 10 題測驗
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy || !overview?.wrong_book_count}
              onClick={() => void startQuiz({ mode: "mixed", wrongOnly: true, count: 15, title: "錯字本重點重練" })}
            >
              <RotateCcw size={16} /> 錯字重練 ({overview?.wrong_book_count ?? 0})
            </button>
          </div>
        </div>

        {overview && (
          <div className="vocab-stats-grid">
            <div className="vocab-stat-card">
              <span>總熟練進度</span>
              <strong>
                {overview.mastered_words} <small>/ {overview.total_words}</small>
              </strong>
              <div className="vocab-progress-bar">
                <div style={{ width: `${overview.mastery_pct}%` }} />
              </div>
              <small>已熟練 {overview.mastery_pct}%</small>
            </div>
            <div className="vocab-stat-card">
              <span>已背過單字</span>
              <strong>{overview.seen_words}</strong>
              <small>尚有 {Math.max(0, overview.total_words - overview.seen_words)} 字未接觸</small>
            </div>
            <div className="vocab-stat-card is-warn">
              <span>錯字本</span>
              <strong>{overview.wrong_book_count}</strong>
              <small>答錯自動收錄，熟練後自動移出</small>
            </div>
            <div className="vocab-stat-card">
              <span>星號收藏</span>
              <strong>{overview.starred_count}</strong>
              <small>可於收藏清單集中複習</small>
            </div>
          </div>
        )}
      </section>

      {error && (
        <div className="notice error" role="alert">
          {error} <button onClick={() => void loadOverview()}>重新載入</button>
        </div>
      )}
      {ttsNotice && <div className="notice">{ttsNotice}</div>}

      {overview && overview.assigned_sessions.length > 0 && !activeSession && (
        <section className="vocab-assigned-box" aria-label="指派單字測驗">
          <div className="vocab-section-head">
            <h2>指派單字測驗</h2>
            <small>老師或 AI 幫你安排的專屬單字卷</small>
          </div>
          <div className="vocab-assigned-grid">
            {overview.assigned_sessions.map((s) => (
              <button
                key={s.id}
                type="button"
                className={`vocab-assigned-card ${s.completed ? "is-done" : ""}`}
                onClick={() => onNavigate(`vocab/session/${s.id}`)}
              >
                <div className="vocab-assigned-meta">
                  <span className="vocab-mode-pill">{MODE_LABELS[s.question_mode] || s.question_mode}</span>
                  {s.scheduled_date && <span>{s.scheduled_date}</span>}
                  <span>{s.completed ? `已完成 · ${s.accuracy ?? 0}%` : "待作答"}</span>
                </div>
                <h3>{s.title}</h3>
                {s.note && <p>{s.note}</p>}
                <div className="vocab-assigned-foot">
                  <span>共 {s.total_questions} 題</span>
                  <span>
                    {s.completed ? "查看報告" : "開始作答"} <ArrowRight size={14} />
                  </span>
                </div>
              </button>
            ))}
          </div>
        </section>
      )}

      <div className="vocab-tabs" role="tablist" aria-label="單字模式切換">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "groups"}
          className={tab === "groups" ? "active" : ""}
          onClick={() => {
            setActiveSession(null);
            if (initialSessionId) onNavigate("vocab");
            setTab("groups");
          }}
        >
          <Layers size={16} /> 主題分組
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "flashcards"}
          className={tab === "flashcards" ? "active" : ""}
          onClick={() => {
            setActiveSession(null);
            if (initialSessionId) onNavigate("vocab");
            if (deckWords.length === 0 && overview?.groups.length) {
              void openFlashcards({ topicGroup: overview.groups[0].topic_group });
            } else {
              setTab("flashcards");
            }
          }}
        >
          <BookOpen size={16} /> 單字卡背誦
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "quiz"}
          className={tab === "quiz" ? "active" : ""}
          onClick={() => setTab("quiz")}
        >
          <Headphones size={16} /> 單字測驗
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "wrong"}
          className={tab === "wrong" ? "active" : ""}
          onClick={() => {
            setActiveSession(null);
            if (initialSessionId) onNavigate("vocab");
            setTab("wrong");
          }}
        >
          <RotateCcw size={16} /> 錯字本與收藏
          {(overview?.wrong_book_count || 0) > 0 && (
            <span className="vocab-tab-badge">{overview?.wrong_book_count}</span>
          )}
        </button>
      </div>

      {/* TAB 1: GROUPS */}
      {tab === "groups" && overview && (
        <section className="vocab-groups-section">
          <div className="vocab-filter-bar">
            <div className="vocab-search-wrap">
              <Search size={16} />
              <input
                type="search"
                placeholder="搜尋分組名稱或主題…"
                value={groupSearch}
                onChange={(e) => setGroupSearch(e.target.value)}
              />
            </div>
            <div className="vocab-theme-pills">
              {["全部", ...overview.themes].map((t) => (
                <button
                  key={t}
                  type="button"
                  className={selectedTheme === t ? "active" : ""}
                  onClick={() => setSelectedTheme(t)}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="vocab-group-grid">
            {filteredGroups.map((g) => (
              <article key={g.topic_group} className="vocab-group-card">
                <div className="vocab-group-head">
                  <span className="vocab-group-theme">{g.theme}</span>
                  <span className="vocab-group-count">{g.word_count} 字</span>
                </div>
                <h3>{g.topic_group}</h3>
                <div className="vocab-progress-bar">
                  <div style={{ width: `${g.mastery_pct}%` }} />
                </div>
                <div className="vocab-group-meta">
                  <span>熟練 {g.mastered_count}/{g.word_count}（{g.mastery_pct}%）</span>
                  {g.wrong_count > 0 && <span className="is-wrong">錯字 {g.wrong_count}</span>}
                </div>
                <div className="vocab-group-actions">
                  <button
                    type="button"
                    className="secondary"
                    disabled={busy}
                    onClick={() => void openFlashcards({ topicGroup: g.topic_group })}
                  >
                    單字卡
                  </button>
                  <button
                    type="button"
                    className="primary"
                    disabled={busy}
                    onClick={() =>
                      void startQuiz({
                        topicGroup: g.topic_group,
                        mode: "en_to_zh",
                        count: Math.min(15, g.word_count),
                      })
                    }
                  >
                    測驗
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {/* TAB 2: FLASHCARDS */}
      {tab === "flashcards" && (
        <section className="vocab-flashcard-section">
          <div className="vocab-deck-bar">
            <div>
              <h2>{deckTitle || "單字卡背誦"}</h2>
              <small>
                {deckWords.length > 0 ? `第 ${cardIndex + 1} / ${deckWords.length} 字` : "目前沒有單字"}
              </small>
            </div>
            <div className="vocab-deck-controls">
              <label className="vocab-slow-toggle">
                <input
                  type="checkbox"
                  checked={slowSpeech}
                  onChange={(e) => setSlowSpeech(e.target.checked)}
                />
                慢速發音
              </label>
              <button
                type="button"
                className="secondary"
                onClick={() => setShowDeckList((v) => !v)}
              >
                {showDeckList ? "隱藏字表" : "展開字表"}
              </button>
              {deckGroup && (
                <button
                  type="button"
                  className="primary"
                  disabled={busy}
                  onClick={() => void startQuiz({ topicGroup: deckGroup, mode: "en_to_zh", count: Math.min(15, deckWords.length || 10) })}
                >
                  直接測驗本組
                </button>
              )}
            </div>
          </div>

          {currentCard ? (
            <div className="vocab-card-stage">
              <div
                className={`vocab-flashcard ${flipped ? "is-flipped" : ""}`}
                role="button"
                tabIndex={0}
                onClick={() => setFlipped((f) => !f)}
                onKeyDown={(e) => {
                  if (e.key === " " || e.key === "Enter") {
                    e.preventDefault();
                    setFlipped((f) => !f);
                  }
                }}
              >
                <div className="vocab-card-top">
                  <span className="vocab-pos-badge">
                    {currentCard.pos || currentCard.pos_zh || "word"}
                  </span>
                  <div className="vocab-card-top-right">
                    <span className="vocab-mastery-tag">熟練度 Lv.{currentCard.mastery_level}</span>
                    <button
                      type="button"
                      className={`vocab-icon-btn ${currentCard.is_starred ? "is-starred" : ""}`}
                      aria-label={currentCard.is_starred ? "取消星號收藏" : "加入星號收藏"}
                      onClick={(e) => {
                        e.stopPropagation();
                        void toggleStar(currentCard.id);
                      }}
                    >
                      <Star size={18} fill={currentCard.is_starred ? "currentColor" : "none"} />
                    </button>
                  </div>
                </div>

                <div className="vocab-card-word">{currentCard.word}</div>

                <div className="vocab-card-audio">
                  <button
                    type="button"
                    className="vocab-speak-btn"
                    onClick={(e) => {
                      e.stopPropagation();
                      playWord(currentCard.word);
                    }}
                  >
                    <Volume2 size={18} /> 朗讀發音
                  </button>
                </div>

                {flipped ? (
                  <div className="vocab-card-meaning">
                    <div className="vocab-meaning-zh">{currentCard.meaning_zh}</div>
                    {currentCard.pos_zh && <small className="vocab-pos-zh">詞性：{currentCard.pos_zh}</small>}
                    {currentCard.example_en && (
                      <div className="vocab-example">
                        <p>{currentCard.example_en}</p>
                        {currentCard.example_zh && <small>{currentCard.example_zh}</small>}
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="vocab-flip-hint">點一下卡片顯示中文解釋</p>
                )}
              </div>

              <div className="vocab-rate-row">
                <button
                  type="button"
                  className="vocab-rate-btn is-wrong"
                  disabled={busy}
                  onClick={() => void rateFlashcard("wrong")}
                >
                  不熟・收錄錯字本
                </button>
                <button
                  type="button"
                  className="vocab-rate-btn is-unsure"
                  disabled={busy}
                  onClick={() => void rateFlashcard("unsure")}
                >
                  有點印象
                </button>
                <button
                  type="button"
                  className="vocab-rate-btn is-good"
                  disabled={busy}
                  onClick={() => void rateFlashcard("correct")}
                >
                  <Check size={16} /> 記住了
                </button>
              </div>

              <div className="vocab-card-nav">
                <button
                  type="button"
                  className="secondary"
                  disabled={cardIndex <= 0}
                  onClick={() => {
                    setFlipped(false);
                    setCardIndex((i) => Math.max(0, i - 1));
                  }}
                >
                  <ArrowLeft size={16} /> 上一字
                </button>
                <span>
                  {cardIndex + 1} / {deckWords.length}
                </span>
                <button
                  type="button"
                  className="secondary"
                  disabled={cardIndex >= deckWords.length - 1}
                  onClick={() => {
                    setFlipped(false);
                    setCardIndex((i) => Math.min(deckWords.length - 1, i + 1));
                  }}
                >
                  下一字 <ArrowRight size={16} />
                </button>
              </div>
            </div>
          ) : (
            <div className="empty">
              <h2>目前這組沒有單字</h2>
              <p>回主題分組選擇其他單元開始背誦。</p>
              <button type="button" className="primary" onClick={() => setTab("groups")}>
                瀏覽主題分組
              </button>
            </div>
          )}

          {showDeckList && deckWords.length > 0 && (
            <div className="vocab-word-table">
              {deckWords.map((w, idx) => (
                <div
                  key={w.id}
                  className={`vocab-word-row ${idx === cardIndex ? "is-current" : ""}`}
                >
                  <button
                    type="button"
                    className="vocab-icon-btn"
                    aria-label={`朗讀 ${w.word}`}
                    onClick={() => playWord(w.word)}
                  >
                    <Volume2 size={16} />
                  </button>
                  <button
                    type="button"
                    className="vocab-word-main"
                    onClick={() => {
                      setCardIndex(idx);
                      setFlipped(false);
                    }}
                  >
                    <strong>{w.word}</strong>
                    <span className="vocab-pos-mini">{w.pos}</span>
                    <span className="vocab-meaning-mini">{w.meaning_zh}</span>
                  </button>
                  <button
                    type="button"
                    className={`vocab-icon-btn ${w.is_starred ? "is-starred" : ""}`}
                    aria-label="切換星號"
                    onClick={() => void toggleStar(w.id)}
                  >
                    <Star size={16} fill={w.is_starred ? "currentColor" : "none"} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* TAB 3: QUIZ */}
      {tab === "quiz" && (
        <section className="vocab-quiz-section">
          {!activeSession ? (
            <div className="vocab-quiz-launcher">
              <div className="panel">
                <h2>建立單字測驗</h2>
                <div className="vocab-form-grid">
                  <div className="vocab-field">
                    <label>測驗模式</label>
                    <div className="vocab-mode-grid">
                      {(["en_to_zh", "zh_to_en", "listening", "mixed"] as QuizMode[]).map((m) => (
                        <button
                          key={m}
                          type="button"
                          className={quizMode === m ? "active" : ""}
                          onClick={() => setQuizMode(m)}
                        >
                          {MODE_LABELS[m]}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="vocab-field">
                    <label>出題範圍</label>
                    <div className="vocab-mode-grid">
                      <button
                        type="button"
                        className={quizScope === "random" ? "active" : ""}
                        onClick={() => setQuizScope("random")}
                      >
                        全範圍隨機
                      </button>
                      <button
                        type="button"
                        className={quizScope === "group" ? "active" : ""}
                        onClick={() => setQuizScope("group")}
                      >
                        指定主題分組
                      </button>
                      <button
                        type="button"
                        className={quizScope === "wrong_first" ? "active" : ""}
                        onClick={() => setQuizScope("wrong_first")}
                      >
                        錯字優先＋隨機
                      </button>
                      <button
                        type="button"
                        className={quizScope === "wrong_only" ? "active" : ""}
                        onClick={() => setQuizScope("wrong_only")}
                      >
                        只考錯字本
                      </button>
                    </div>
                  </div>

                  {quizScope === "group" && overview && (
                    <div className="vocab-field">
                      <label htmlFor="vocab-quiz-group">選擇分組</label>
                      <select
                        id="vocab-quiz-group"
                        value={quizGroup}
                        onChange={(e) => setQuizGroup(e.target.value)}
                      >
                        {overview.groups.map((g) => (
                          <option key={g.topic_group} value={g.topic_group}>
                            {g.topic_group}（{g.word_count} 字）
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div className="vocab-field">
                    <label>題數</label>
                    <div className="vocab-count-row">
                      {[10, 15, 20, 30].map((n) => (
                        <button
                          key={n}
                          type="button"
                          className={quizCount === n ? "active" : ""}
                          onClick={() => setQuizCount(n)}
                        >
                          {n} 題
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="vocab-launch-actions">
                  <button
                    type="button"
                    className="primary"
                    disabled={busy}
                    onClick={() => void startQuiz()}
                  >
                    開始單字測驗 <ArrowRight size={16} />
                  </button>
                </div>
              </div>

              {recentSessions.length > 0 && (
                <div className="panel">
                  <h3>最近單字測驗紀錄</h3>
                  <div className="vocab-session-list">
                    {recentSessions.map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        className="vocab-session-row"
                        onClick={() => onNavigate(`vocab/session/${s.id}`)}
                      >
                        <div>
                          <strong>{s.title}</strong>
                          <small>
                            {MODE_LABELS[s.question_mode] || s.question_mode} · 共 {s.total_questions} 題
                            {s.scheduled_date ? ` · ${s.scheduled_date}` : ""}
                          </small>
                        </div>
                        <span className={`vocab-session-status ${s.completed ? "is-done" : ""}`}>
                          {s.completed ? `正確率 ${s.accuracy ?? 0}%` : "繼續作答"}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : activeSession.completed ? (
            /* GRADED QUIZ REPORT */
            <div className="vocab-report">
              <div className="panel vocab-report-summary">
                <div className="vocab-report-head">
                  <div>
                    <span className="vocab-mode-pill">
                      {MODE_LABELS[activeSession.question_mode] || activeSession.question_mode}
                    </span>
                    <h2>{activeSession.title}</h2>
                    {activeSession.note && <p>{activeSession.note}</p>}
                  </div>
                  <div className="vocab-score-circle">
                    <strong>{activeSession.accuracy ?? 0}%</strong>
                    <small>
                      答對 {activeSession.correct_count} / {activeSession.total_questions}
                    </small>
                  </div>
                </div>
                <div className="vocab-report-actions">
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => {
                      setActiveSession(null);
                      onNavigate("vocab");
                    }}
                  >
                    返回單字測驗
                  </button>
                  {activeSession.questions.some((q) => !q.is_correct) && (
                    <button
                      type="button"
                      className="primary"
                      disabled={busy}
                      onClick={() => {
                        const wrongIds = activeSession.questions
                          .filter((q) => !q.is_correct)
                          .map((q) => q.word_id);
                        void startQuiz({
                          wordIds: wrongIds,
                          mode: activeSession.question_mode,
                          title: `重練錯字（${wrongIds.length} 題）`,
                        });
                      }}
                    >
                      <RotateCcw size={16} /> 立即重練這份錯字
                    </button>
                  )}
                </div>
              </div>

              <div className="vocab-report-list">
                {activeSession.questions.map((q, idx) => (
                  <article
                    key={q.word_id + "-" + idx}
                    className={`vocab-report-item ${q.is_correct ? "is-ok" : "is-bad"}`}
                  >
                    <div className="vocab-report-item-head">
                      <span className="vocab-q-num">第 {idx + 1} 題 · {MODE_LABELS[q.question_mode]}</span>
                      <span className={q.is_correct ? "is-ok-badge" : "is-bad-badge"}>
                        {q.is_correct ? (
                          <>
                            <CheckCircle2 size={14} /> 答對
                          </>
                        ) : (
                          <>
                            <XCircle size={14} /> 答錯（已收錄錯字本）
                          </>
                        )}
                      </span>
                    </div>
                    <div className="vocab-report-word-line">
                      <button
                        type="button"
                        className="vocab-icon-btn"
                        aria-label={`朗讀 ${q.word || q.audio_word}`}
                        onClick={() => playWord(q.word || q.audio_word)}
                      >
                        <Volume2 size={16} />
                      </button>
                      <strong>{q.word}</strong>
                      <span className="vocab-pos-mini">{q.pos}</span>
                      <span>{q.meaning_zh}</span>
                    </div>
                    <div className="vocab-report-ans">
                      <span>你的答案：{q.user_answer || "未作答"}</span>
                      <span>
                        正確答案：{q.correct_label}（{q.correct_text}）
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            </div>
          ) : (
            /* ACTIVE QUIZ RUNNER */
            currentQuizQ && (
              <div className="vocab-runner panel">
                <div className="vocab-runner-head">
                  <div>
                    <span className="vocab-mode-pill">{MODE_LABELS[currentQuizQ.question_mode]}</span>
                    <h2>{activeSession.title}</h2>
                  </div>
                  <div className="vocab-runner-progress">
                    第 {quizIndex + 1} / {activeSession.total_questions} 題（已答 {answeredQuizCount}）
                  </div>
                </div>

                <div className="vocab-progress-bar">
                  <div
                    style={{
                      width: `${Math.round(((quizIndex + 1) / Math.max(1, activeSession.total_questions)) * 100)}%`,
                    }}
                  />
                </div>

                <div className="vocab-question-box">
                  {currentQuizQ.question_mode === "listening" ? (
                    <div className="vocab-listening-prompt">
                      <p>請聽發音，選出正確的英文單字</p>
                      <div className="vocab-listening-btns">
                        <button
                          type="button"
                          className="vocab-speak-btn is-large"
                          onClick={() => playWord(currentQuizQ.audio_word, false)}
                        >
                          <Volume2 size={22} /> 播放發音
                        </button>
                        <button
                          type="button"
                          className="secondary"
                          onClick={() => playWord(currentQuizQ.audio_word, true)}
                        >
                          慢速重播 (0.7x)
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="vocab-text-prompt">
                      {currentQuizQ.pos && <span className="vocab-pos-badge">{currentQuizQ.pos}</span>}
                      <div className="vocab-prompt-main">{currentQuizQ.prompt}</div>
                      {currentQuizQ.question_mode === "en_to_zh" && (
                        <button
                          type="button"
                          className="vocab-speak-btn"
                          onClick={() => playWord(currentQuizQ.audio_word)}
                        >
                          <Volume2 size={16} /> 聽發音
                        </button>
                      )}
                    </div>
                  )}

                  <div className="vocab-options-grid">
                    {currentQuizQ.options.map((opt) => {
                      const chosen = quizAnswers[String(currentQuizQ.word_id)] === opt.label;
                      return (
                        <button
                          key={opt.label}
                          type="button"
                          className={`vocab-option-btn ${chosen ? "is-selected" : ""}`}
                          onClick={() => {
                            setQuizAnswers((prev) => ({
                              ...prev,
                              [String(currentQuizQ.word_id)]: opt.label,
                            }));
                          }}
                        >
                          <span className="vocab-opt-label">{opt.label}</span>
                          <span className="vocab-opt-text">{opt.text}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="vocab-runner-footer">
                  <button
                    type="button"
                    className="secondary"
                    disabled={quizIndex <= 0}
                    onClick={() => setQuizIndex((i) => Math.max(0, i - 1))}
                  >
                    <ArrowLeft size={16} /> 上一題
                  </button>
                  {quizIndex < activeSession.total_questions - 1 ? (
                    <button
                      type="button"
                      className="primary"
                      onClick={() => setQuizIndex((i) => Math.min(activeSession.total_questions - 1, i + 1))}
                    >
                      下一題 <ArrowRight size={16} />
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="primary"
                      disabled={busy || answeredQuizCount === 0}
                      onClick={() => void submitActiveQuiz()}
                    >
                      {busy ? "批改中…" : `交卷看結果（已答 ${answeredQuizCount}/${activeSession.total_questions}）`}
                    </button>
                  )}
                </div>
              </div>
            )
          )}
        </section>
      )}

      {/* TAB 4: WRONG BOOK & STARRED */}
      {tab === "wrong" && (
        <section className="vocab-book-section">
          <div className="vocab-book-bar">
            <div className="vocab-book-switch">
              <button
                type="button"
                className={bookSubTab === "wrong" ? "active" : ""}
                onClick={() => setBookSubTab("wrong")}
              >
                錯字本 ({overview?.wrong_book_count ?? 0})
              </button>
              <button
                type="button"
                className={bookSubTab === "starred" ? "active" : ""}
                onClick={() => setBookSubTab("starred")}
              >
                星號收藏 ({overview?.starred_count ?? 0})
              </button>
            </div>
            <div className="vocab-book-actions">
              {bookWords.length > 0 && (
                <>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() =>
                      void openFlashcards({
                        filter: bookSubTab,
                        title: bookSubTab === "wrong" ? "錯字本單字卡" : "星號收藏單字卡",
                      })
                    }
                  >
                    單字卡複習
                  </button>
                  {bookSubTab === "wrong" && (
                    <button
                      type="button"
                      className="primary"
                      onClick={() =>
                        void startQuiz({
                          wrongOnly: true,
                          mode: "mixed",
                          count: Math.min(20, bookWords.length),
                          title: "錯字本綜合重練",
                        })
                      }
                    >
                      錯字測驗
                    </button>
                  )}
                </>
              )}
            </div>
          </div>

          <div className="vocab-search-wrap" style={{ marginBottom: 14 }}>
            <Search size={16} />
            <input
              type="search"
              placeholder="搜尋英文或中文意思…"
              value={bookSearch}
              onChange={(e) => setBookSearch(e.target.value)}
            />
          </div>

          {bookWords.length === 0 ? (
            <div className="empty">
              <h2>{bookSubTab === "wrong" ? "目前沒有錯字！" : "還沒有星號收藏"}</h2>
              <p>
                {bookSubTab === "wrong"
                  ? "在單字卡點選「不熟」或測驗答錯的單字，會自動收錄到這裡。"
                  : "在單字卡點擊星號，就能把重要單字收進來。"}
              </p>
            </div>
          ) : (
            <div className="vocab-word-table">
              {bookWords.map((w) => (
                <div key={w.id} className="vocab-word-row">
                  <button
                    type="button"
                    className="vocab-icon-btn"
                    aria-label={`朗讀 ${w.word}`}
                    onClick={() => playWord(w.word)}
                  >
                    <Volume2 size={16} />
                  </button>
                  <div className="vocab-word-main">
                    <strong>{w.word}</strong>
                    <span className="vocab-pos-mini">{w.pos}</span>
                    <span className="vocab-meaning-mini">{w.meaning_zh}</span>
                    <small className="vocab-word-sub">
                      {w.topic_group} · 錯 {w.wrong_count} 次 · 熟練 Lv.{w.mastery_level}
                    </small>
                  </div>
                  <button
                    type="button"
                    className={`vocab-icon-btn ${w.is_starred ? "is-starred" : ""}`}
                    aria-label="切換星號"
                    onClick={() => void toggleStar(w.id)}
                  >
                    <Star size={16} fill={w.is_starred ? "currentColor" : "none"} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
