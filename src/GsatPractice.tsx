import React, { useEffect, useMemo, useState } from "react";
import { ArrowRight, BookMarked, FileText, Layers, SlidersHorizontal } from "lucide-react";

type Api = (path: string, init?: RequestInit) => Promise<any>;

export type ExamPaper = {
  id: string;
  track: "term" | "gsat" | "apcs" | "cap";
  title: string;
  subject: string;
  year: number;
  semester: number;
  exam_no: number;
  variant: string;
  language: string;
  ready_count: number;
  question_count: number;
  kind_counts?: Record<string, number>;
  sub_subjects?: string[];
};

type GsatSubjectInfo = {
  name: string;
  ready: number;
  pending: number;
  paper_count: number;
  years: number[];
  sub_subjects: string[];
  tags: { id: string; category: string; name: string; ready: number }[];
  interaction_kinds: string[];
  concepts: string[];
};

const KIND_LABELS: Record<string, string> = {
  single: "單選",
  multiple: "多選",
  fill: "選填",
  essay: "非選",
};

export function formatKindSummary(counts?: Record<string, number>): string {
  if (!counts) return "";
  return (["single", "multiple", "fill", "essay"] as const)
    .filter((k) => (counts[k] || 0) > 0)
    .map((k) => `${KIND_LABELS[k]} ${counts[k]}`)
    .join(" · ");
}

export function TermPaperPicker({
  api,
  initialSubject,
  onStartPaper,
}: {
  api: Api;
  initialSubject: string;
  onStartPaper: (paper: ExamPaper) => Promise<void>;
}) {
  const [papers, setPapers] = useState<ExamPaper[]>([]);
  const [subjects, setSubjects] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [subject, setSubject] = useState(initialSubject === "APCS" ? "" : initialSubject);
  const [year, setYear] = useState("");
  const [semester, setSemester] = useState("");
  const [examNo, setExamNo] = useState("");
  const [startingId, setStartingId] = useState("");

  useEffect(() => {
    if (initialSubject && initialSubject !== "APCS") {
      setSubject(initialSubject);
    }
  }, [initialSubject]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    api("/papers?track=term")
      .then((res) => {
        if (!alive) return;
        setPapers(res.papers || []);
        setSubjects(res.subjects || []);
        setError("");
      })
      .catch((e) => alive && setError((e as Error).message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, []);

  const scopedBySubject = useMemo(
    () => papers.filter((p) => !subject || p.subject === subject),
    [papers, subject],
  );
  const availableYears = useMemo(
    () => [...new Set(scopedBySubject.map((p) => p.year).filter(Boolean))].sort((a, b) => b - a),
    [scopedBySubject],
  );
  const availableSemesters = useMemo(
    () => [...new Set(scopedBySubject.map((p) => p.semester).filter(Boolean))].sort((a, b) => a - b),
    [scopedBySubject],
  );
  const availableExams = useMemo(
    () => [...new Set(scopedBySubject.map((p) => p.exam_no).filter(Boolean))].sort((a, b) => a - b),
    [scopedBySubject],
  );

  const filtered = useMemo(
    () =>
      scopedBySubject.filter(
        (p) =>
          (!year || p.year === Number(year)) &&
          (!semester || p.semester === Number(semester)) &&
          (!examNo || p.exam_no === Number(examNo)),
      ),
    [scopedBySubject, year, semester, examNo],
  );

  async function launch(paper: ExamPaper) {
    setStartingId(paper.id);
    setError("");
    try {
      await onStartPaper(paper);
    } catch (e) {
      setError((e as Error).message);
      setStartingId("");
    }
  }

  return (
    <div className="paper-picker">
      <div className="form-grid paper-picker-filters">
        <label>
          科目
          <select
            aria-label="整卷科目"
            value={subject}
            onChange={(e) => {
              setSubject(e.target.value);
              setYear("");
              setSemester("");
              setExamNo("");
            }}
          >
            <option value="">全部段考科目</option>
            {subjects.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label>
          試卷年度
          <select aria-label="整卷年度" value={year} onChange={(e) => setYear(e.target.value)}>
            <option value="">全部年度</option>
            {availableYears.map((y) => (
              <option key={y} value={y}>
                {y} 學年度
              </option>
            ))}
          </select>
        </label>
        <label>
          學期
          <select aria-label="整卷學期" value={semester} onChange={(e) => setSemester(e.target.value)}>
            <option value="">全部學期</option>
            {availableSemesters.map((s) => (
              <option key={s} value={s}>
                {s === 1 ? "上學期" : "下學期"}
              </option>
            ))}
          </select>
        </label>
        <label>
          段考次別
          <select aria-label="整卷段考次別" value={examNo} onChange={(e) => setExamNo(e.target.value)}>
            <option value="">全部次別</option>
            {availableExams.map((n) => (
              <option key={n} value={n}>
                第 {n} 次段考
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <div role="alert" className="notice error">
          {error}
        </div>
      )}

      {loading ? (
        <p role="status" className="muted">
          正在載入可整卷作答的段考考卷…
        </p>
      ) : filtered.length === 0 ? (
        <div className="empty-paper-state">
          <p>目前篩選條件下沒有已就緒的段考考卷，請放寬年度或次別條件。</p>
        </div>
      ) : (
        <>
          <p className="muted paper-picker-count">
            共 {filtered.length} 份考卷可按原考卷題號順序整份作答（僅收錄已通過品質檢核之就緒題目）。
          </p>
          <div className="paper-card-grid">
            {filtered.map((paper) => (
              <div className="paper-exam-card" key={paper.id}>
                <div className="paper-exam-meta">
                  <span className="paper-track-pill">{paper.subject}</span>
                  <span>
                    {paper.year} 學年度 · {paper.semester === 1 ? "上學期" : paper.semester === 2 ? "下學期" : ""}
                    {paper.exam_no ? `第 ${paper.exam_no} 次` : ""}
                  </span>
                </div>
                <h3>{paper.title}</h3>
                <p className="paper-exam-breakdown">
                  <strong>{paper.ready_count} 題</strong>
                  {paper.ready_count < paper.question_count && (
                    <span className="muted">（原卷索引 {paper.question_count} 題）</span>
                  )}
                  {formatKindSummary(paper.kind_counts) && (
                    <span className="paper-kinds"> · {formatKindSummary(paper.kind_counts)}</span>
                  )}
                </p>
                <button
                  type="button"
                  className="primary paper-start-btn"
                  disabled={Boolean(startingId)}
                  onClick={() => void launch(paper)}
                >
                  {startingId === paper.id ? "載入整份考卷中…" : "按原卷順序寫整卷"}
                  <ArrowRight size={16} />
                </button>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export function GsatPractice({
  api,
  initialQuery,
  onNavigate,
  track = "gsat",
}: {
  api: Api;
  initialQuery?: string;
  onNavigate: (hashRoute: string) => void;
  track?: "gsat" | "cap";
}) {
  const isCap = track === "cap";
  const parsed = new URLSearchParams(initialQuery || "");
  const initialSubject = (() => {
    const raw = parsed.get("subject") || "";
    if (raw === "數學A") return "數學 A";
    if (raw === "數學B") return "數學 B";
    return raw;
  })();

  const [tab, setTab] = useState<"paper" | "custom">("paper");
  const [papers, setPapers] = useState<ExamPaper[]>([]);
  const [subjects, setSubjects] = useState<GsatSubjectInfo[]>([]);
  const [years, setYears] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // Whole-paper filters
  const [paperSubject, setPaperSubject] = useState(initialSubject);
  const [paperYear, setPaperYear] = useState("");
  const [startingId, setStartingId] = useState("");

  // Custom filtered practice state
  const [customSubject, setCustomSubject] = useState(initialSubject || (isCap ? "國文" : "數學 A"));
  const [subSubject, setSubSubject] = useState("");
  const [tagId, setTagId] = useState("");
  const [interactionKind, setInteractionKind] = useState("");
  const [customYear, setCustomYear] = useState("");
  const [count, setCount] = useState<5 | 10 | 20 | 30>(10);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (initialSubject) {
      setPaperSubject(initialSubject);
      setCustomSubject(initialSubject);
    }
  }, [initialSubject]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([api(`/papers?track=${track}`), api(`/catalog?track=${track}`)])
      .then(([pRes, cRes]) => {
        if (!alive) return;
        setPapers(pRes.papers || []);
        setSubjects(cRes.subjects || []);
        setYears((pRes.years || []).length ? pRes.years : (cRes.years || []).slice().reverse());
        setError("");
      })
      .catch((e) => alive && setError((e as Error).message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [track]);

  const filteredPapers = useMemo(
    () =>
      papers.filter(
        (p) => (!paperSubject || p.subject === paperSubject) && (!paperYear || p.year === Number(paperYear)),
      ),
    [papers, paperSubject, paperYear],
  );

  const activeSubjectInfo = useMemo(
    () => subjects.find((s) => s.name === customSubject) || subjects[0],
    [subjects, customSubject],
  );

  async function startPaper(paper: ExamPaper) {
    setStartingId(paper.id);
    setError("");
    try {
      const s = await api("/sessions", {
        method: "POST",
        body: JSON.stringify({
          track,
          mode: "paper",
          paper_id: paper.id,
        }),
      });
      onNavigate("session/" + s.id);
    } catch (e) {
      setError((e as Error).message);
      setStartingId("");
    }
  }

  async function startCustom(mode: "practice" | "review" | "recommended") {
    setBusy(true);
    setError("");
    try {
      const s = await api("/sessions", {
        method: "POST",
        body: JSON.stringify({
          track,
          subject: customSubject,
          sub_subject: subSubject,
          tag_id: tagId,
          interaction_kind: interactionKind,
          year: Number(customYear) || 0,
          count,
          mode,
        }),
      });
      onNavigate("session/" + s.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const totalReady = subjects.reduce((sum, s) => sum + s.ready, 0);

  return (
    <section className="gsat-practice">
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            {isCap ? "CAP · JUNIOR HIGH EXAM PRACTICE" : "GSAT · ELECTRONIC EXAM PRACTICE"}
          </div>
          <h1>{isCap ? "會考歷屆刷題" : "學測電子化刷題"}</h1>
          <p>
            {isCap
              ? `104–115 年共 ${papers.length} 份官方會考歷屆試卷（${totalReady} 題，含數學非選、排除英聽音檔），純文字電子化互動答題。`
              : `111–115 學年度共 ${papers.length} 份官方歷屆試卷（${totalReady} 題），全面電子化互動答題，無原版整頁圖片。`}
          </p>
        </div>
        {!isCap && (
          <a className="section-filter-btn" href="#gsat-archive">
            <BookMarked size={15} />
            備查原卷 PDF
          </a>
        )}
      </div>

      <div className="practice-mode-tabs" role="tablist" aria-label={isCap ? "會考刷題方式" : "學測刷題方式"}>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "paper"}
          className={tab === "paper" ? "mode-tab active" : "mode-tab"}
          onClick={() => setTab("paper")}
        >
          <FileText size={16} />
          整份考卷（原考卷順序）
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "custom"}
          className={tab === "custom" ? "mode-tab active" : "mode-tab"}
          onClick={() => setTab("custom")}
        >
          <SlidersHorizontal size={16} />
          條件篩選抽題（子科／單元／題型）
        </button>
      </div>

      {error && (
        <div role="alert" className="notice error">
          {error}
        </div>
      )}

      {loading ? (
        <p role="status" className="muted">
          正在載入學測電子化題庫…
        </p>
      ) : tab === "paper" ? (
        <section className="panel practice-panel">
          <h2>選擇學年度與科目，按原考卷順序作答</h2>
          <p className="muted">
            完整保留大考中心原卷題號順序（單選 → 多選 → 選填 → 混合／非選），可自由跳題、草稿自動同步、整卷交卷自動判分。
          </p>

          <div className="gsat-pill-row" role="group" aria-label="篩選學年度">
            <span className="gsat-pill-label">學年度</span>
            <button
              type="button"
              className={!paperYear ? "gsat-pill active" : "gsat-pill"}
              onClick={() => setPaperYear("")}
            >
              全部年度
            </button>
            {years.map((y) => (
              <button
                key={y}
                type="button"
                className={paperYear === String(y) ? "gsat-pill active" : "gsat-pill"}
                onClick={() => setPaperYear(paperYear === String(y) ? "" : String(y))}
              >
                {y} 學測
              </button>
            ))}
          </div>

          <div className="gsat-pill-row" role="group" aria-label={isCap ? "篩選會考科目" : "篩選學測科目"}>
            <span className="gsat-pill-label">科目</span>
            <button
              type="button"
              className={!paperSubject ? "gsat-pill active" : "gsat-pill"}
              onClick={() => setPaperSubject("")}
            >
              全部 7 科
            </button>
            {subjects.map((s) => (
              <button
                key={s.name}
                type="button"
                className={paperSubject === s.name ? "gsat-pill active" : "gsat-pill"}
                onClick={() => setPaperSubject(paperSubject === s.name ? "" : s.name)}
              >
                {s.name}
                <span>{s.paper_count} 卷</span>
              </button>
            ))}
          </div>

          {filteredPapers.length === 0 ? (
            <div className="empty-paper-state">
              <p>沒有符合條件的學測考卷。</p>
            </div>
          ) : (
            <div className="paper-card-grid">
              {filteredPapers.map((paper) => (
                <div className="paper-exam-card" key={paper.id}>
                  <div className="paper-exam-meta">
                    <span className="paper-track-pill">{paper.subject}</span>
                    <span>{paper.year} 學年度</span>
                  </div>
                  <h3>{paper.title}</h3>
                  <p className="paper-exam-breakdown">
                    <strong>{paper.ready_count} 題</strong>
                    {formatKindSummary(paper.kind_counts) && (
                      <span className="paper-kinds"> · {formatKindSummary(paper.kind_counts)}</span>
                    )}
                  </p>
                  {paper.sub_subjects && paper.sub_subjects.length > 0 && (
                    <div className="paper-subtags">
                      <Layers size={13} />
                      <span>{paper.sub_subjects.join(" · ")}</span>
                    </div>
                  )}
                  <button
                    type="button"
                    className="primary paper-start-btn"
                    disabled={Boolean(startingId)}
                    onClick={() => void startPaper(paper)}
                  >
                    {startingId === paper.id ? "載入整份考卷中…" : "按原卷順序寫整卷"}
                    <ArrowRight size={16} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : (
        <section className="panel practice-panel">
          <h2>依子科、課綱單元與題型組合刷題</h2>
          <div className="form-grid">
            <label>
              學測科目
              <select
                aria-label="學測科目"
                value={customSubject}
                onChange={(e) => {
                  setCustomSubject(e.target.value);
                  setSubSubject("");
                  setTagId("");
                  setInteractionKind("");
                }}
              >
                {subjects.map((s) => (
                  <option key={s.name} value={s.name}>
                    {s.name} · {s.ready} 題
                  </option>
                ))}
              </select>
            </label>

            {activeSubjectInfo && activeSubjectInfo.sub_subjects.length > 0 && (
              <label>
                細分子科
                <select
                  aria-label="細分子科"
                  value={subSubject}
                  onChange={(e) => setSubSubject(e.target.value)}
                >
                  <option value="">全部子科</option>
                  {activeSubjectInfo.sub_subjects.map((ss) => (
                    <option key={ss} value={ss}>
                      {ss}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {activeSubjectInfo && activeSubjectInfo.tags.filter((t) => t.category === "unit").length > 0 && (
              <label>
                課綱單元／主題
                <select
                  aria-label="課綱單元"
                  value={tagId}
                  onChange={(e) => setTagId(e.target.value)}
                >
                  <option value="">全部單元</option>
                  {activeSubjectInfo.tags
                    .filter((t) => t.category === "unit")
                    .map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}（{t.ready} 題）
                      </option>
                    ))}
                </select>
              </label>
            )}

            <label>
              題型篩選
              <select
                aria-label="題型篩選"
                value={interactionKind}
                onChange={(e) => setInteractionKind(e.target.value)}
              >
                <option value="">全部題型</option>
                {(activeSubjectInfo?.interaction_kinds || []).map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABELS[k] || k}題
                  </option>
                ))}
              </select>
            </label>

            <label>
              學測年度
              <select
                aria-label="學測年度"
                value={customYear}
                onChange={(e) => setCustomYear(e.target.value)}
              >
                <option value="">111–115 全部年度</option>
                {(activeSubjectInfo?.years || []).slice().reverse().map((y) => (
                  <option key={y} value={y}>
                    {y} 學年度
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label>這次練習幾題？</label>
          <div className="count-options">
            {([5, 10, 20, 30] as const).map((n) => (
              <button
                type="button"
                key={n}
                className={n === count ? "selected" : ""}
                onClick={() => setCount(n)}
              >
                {n} 題
              </button>
            ))}
          </div>

          <div className="actions">
            <button
              type="button"
              className="primary"
              disabled={busy}
              onClick={() => void startCustom("practice")}
            >
              {busy ? "準備題目中…" : "開始學測刷題"}
              <ArrowRight size={17} />
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => void startCustom("recommended")}
            >
              依弱項推薦
            </button>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => void startCustom("review")}
            >
              錯題複習
            </button>
          </div>
        </section>
      )}
    </section>
  );
}
