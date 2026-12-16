import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  BookMarked,
  BookOpen,
  Code2,
  Flag,
  MapPin,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";

export type CategoryTab = "apcs" | "exam" | "ctf" | "gsat" | "motorcycle";

export type PickerCatalogSubject = {
  name: string;
  ready: number;
  pending: number;
};

type Props = {
  open: boolean;
  onClose: () => void;
  subjects: PickerCatalogSubject[];
  showGsat: boolean;
  initialTab?: CategoryTab;
  onSelect: (hashRoute: string) => void;
};

type SearchEntry = {
  id: string;
  group: string;
  label: string;
  hint: string;
  route: string;
  keywords: string;
};

const APCS_CODING_LEVELS = [
  { level: "初級", desc: "基礎語法、模擬與輸入輸出" },
  { level: "中級", desc: "陣列、矩陣、字串與資料整理" },
  { level: "中高級", desc: "排序搜尋、遞迴、貪心與動態規劃" },
  { level: "高級", desc: "圖論、進階資料結構與最佳化" },
];

const APCS_CONCEPT_LINKS = [
  { label: "全部觀念題（理論）", route: "apcs?kind=concept", hint: "歷屆與範例程式識讀" },
  { label: "2025 Python 範例", route: "apcs?kind=concept&exam=2025-%E7%AF%84%E4%BE%8B-Python", hint: "官方 Python 觀念範例" },
  { label: "2025 C 語言範例", route: "apcs?kind=concept&exam=2025-%E7%AF%84%E4%BE%8B-C", hint: "官方 C 觀念範例" },
  { label: "條件與迴圈", route: "apcs?kind=concept&topic=%E6%A2%9D%E4%BB%B6%E8%88%87%E8%BF%B4%E5%9C%88", hint: "觀念主題" },
  { label: "陣列與字串", route: "apcs?kind=concept&topic=%E9%99%A3%E5%88%97%E8%88%87%E5%AD%97%E4%B8%B2", hint: "觀念主題" },
  { label: "遞迴與函式", route: "apcs?kind=concept&topic=%E9%81%9E%E8%BF%B4%E8%88%87%E5%87%BD%E5%BC%8F", hint: "觀念主題" },
  { label: "24 題原創選擇練習", route: "practice/APCS", hint: "Study 原創觀念練習" },
];

const EXAM_DOMAINS: { title: string; subjects: string[] }[] = [
  { title: "共同主科", subjects: ["國語文", "英語文", "數學 A", "數學 B"] },
  { title: "自然科學", subjects: ["物理", "化學", "地科"] },
  { title: "社會科學", subjects: ["歷史", "地理", "公民"] },
];

const CTF_SERIES_LIST = [
  { id: "crypto", title: "密碼學", en: "Crypto", desc: "編碼、RSA、對稱加密與協定" },
  { id: "web", title: "Web 安全", en: "Web", desc: "請求分析、授權與網站漏洞" },
  { id: "rev", title: "逆向工程", en: "Rev", desc: "靜態分析與二進位行為還原" },
  { id: "pwn", title: "二進位利用", en: "Pwn", desc: "記憶體、Stack 與漏洞利用" },
  { id: "forensics", title: "數位鑑識", en: "Forensics", desc: "檔案結構、封包與證據整理" },
  { id: "misc", title: "綜合解題", en: "Misc", desc: "跨領域邏輯與工具整合" },
  { id: "osint", title: "公開情報", en: "OSINT", desc: "線索交叉比對與定位" },
];

const CTF_DIFFICULTIES = [
  { value: "", label: "全部難度" },
  { value: "1", label: "入門" },
  { value: "2", label: "基礎" },
  { value: "3", label: "中階" },
  { value: "4", label: "進階" },
  { value: "5", label: "挑戰" },
];

const GSAT_SUBJECTS = ["國綜", "國寫", "英文", "數學 A", "數學 B", "社會", "自然"];

export function CategoryPicker({
  open,
  onClose,
  subjects,
  showGsat,
  initialTab = "apcs",
  onSelect,
}: Props) {
  const [tab, setTab] = useState<CategoryTab>(initialTab);
  const [query, setQuery] = useState("");
  const [ctfDifficulty, setCtfDifficulty] = useState("");

  useEffect(() => {
    if (!open) return;
    setTab(initialTab === "gsat" && !showGsat ? "apcs" : initialTab);
    setQuery("");
  }, [open, initialTab, showGsat]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const subjectMap = useMemo(() => {
    const map = new Map<string, PickerCatalogSubject>();
    for (const s of subjects) {
      if (s.name !== "APCS") map.set(s.name, s);
    }
    return map;
  }, [subjects]);

  const allSearchEntries = useMemo<SearchEntry[]>(() => {
    const list: SearchEntry[] = [
      {
        id: "apcs-all",
        group: "APCS",
        label: "APCS 全部歷屆題庫",
        hint: "觀念與實作完整篩選",
        route: "apcs",
        keywords: "apcs 程式 全部 歷屆",
      },
      ...APCS_CONCEPT_LINKS.map((item, idx) => ({
        id: `apcs-concept-${idx}`,
        group: "APCS › 觀念（理論）",
        label: item.label,
        hint: item.hint,
        route: item.route,
        keywords: `apcs 觀念 理論 ${item.label} ${item.hint}`,
      })),
      {
        id: "apcs-coding-all",
        group: "APCS › 實作",
        label: "全部實作題",
        hint: "Python 實作與線上評測",
        route: "apcs?kind=coding",
        keywords: "apcs 實作 coding python 全部",
      },
      ...APCS_CODING_LEVELS.map((lv) => ({
        id: `apcs-coding-${lv.level}`,
        group: "APCS › 實作",
        label: `實作 · ${lv.level}`,
        hint: lv.desc,
        route: `apcs?kind=coding&level=${encodeURIComponent(lv.level)}`,
        keywords: `apcs 實作 coding ${lv.level} ${lv.desc}`,
      })),
      {
        id: "apcs-coding-judge",
        group: "APCS › 實作",
        label: "可線上 Python 評測題",
        hint: "含本站沙盒測資判分",
        route: "apcs?kind=coding&judge=ready",
        keywords: "apcs 實作 線上評測 judge python",
      },
    ];

    for (const domain of EXAM_DOMAINS) {
      for (const name of domain.subjects) {
        const info = subjectMap.get(name);
        list.push({
          id: `exam-${name}`,
          group: `段考 › ${domain.title}`,
          label: name,
          hint: info ? `${info.ready} 題可練習` : "段考分科練習",
          route: `practice/${encodeURIComponent(name)}`,
          keywords: `段考 ${domain.title} ${name}`,
        });
      }
    }
    list.push({
      id: "exam-term-papers",
      group: "段考 › 歷屆原卷",
      label: "全部段考原卷與逐題索引",
      hint: "完整 PDF 原卷與逐題檢視",
      route: "term",
      keywords: "段考 原卷 pdf 歷屆 逐題",
    });

    list.push({
      id: "ctf-path",
      group: "CTF › 概念主線（理論引導）",
      label: "CTF 九階段學習主線",
      hint: "40 題循序觀察 → 推理 → 驗證",
      route: "ctf",
      keywords: "ctf 主線 理論 概念 引導 九階段",
    });
    for (const s of CTF_SERIES_LIST) {
      list.push({
        id: `ctf-${s.id}`,
        group: "CTF › 實作挑戰",
        label: `${s.title} (${s.en})`,
        hint: s.desc,
        route: `ctf?view=series&series=${s.id}`,
        keywords: `ctf 實作 挑戰 ${s.title} ${s.en} ${s.desc}`,
      });
    }

    if (showGsat) {
      list.push({
        id: "gsat-all",
        group: "學測電子化刷題",
        label: "全部學測歷屆考卷（整卷／抽題）",
        hint: "111–115 學年度 35 份電子化互動刷題",
        route: "gsat",
        keywords: "學測 gsat 整卷 電子化 歷屆 全部",
      });
      for (const subj of GSAT_SUBJECTS) {
        list.push({
          id: `gsat-${subj}`,
          group: "學測電子化刷題",
          label: `學測 · ${subj}`,
          hint: "按原卷順序整卷作答或條件篩選",
          route: `gsat?subject=${encodeURIComponent(subj)}`,
          keywords: `學測 gsat ${subj}`,
        });
      }
    }

    list.push({
      id: "motorcycle-all",
      group: "機車筆試",
      label: "機車筆試診斷與弱點補強",
      hint: "50 題診斷 + 弱點補強",
      route: "motorcycle",
      keywords: "機車 筆試 駕照 交通 法規",
    });

    return list;
  }, [subjectMap, showGsat]);

  const searchMatches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    return allSearchEntries.filter((entry) =>
      `${entry.group} ${entry.label} ${entry.hint} ${entry.keywords}`
        .toLowerCase()
        .includes(q),
    );
  }, [allSearchEntries, query]);

  if (!open) return null;

  const pick = (route: string) => {
    onClose();
    onSelect(route);
  };

  const tabs: { id: CategoryTab; label: string; icon: typeof Code2 }[] = [
    { id: "apcs", label: "APCS", icon: Code2 },
    { id: "exam", label: "段考科目", icon: BookOpen },
    { id: "ctf", label: "CTF 資安", icon: Flag },
    ...(showGsat ? [{ id: "gsat" as const, label: "學測刷題", icon: BookMarked }] : []),
    { id: "motorcycle", label: "機車筆試", icon: MapPin },
  ];

  return (
    <div
      className="category-picker-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="category-picker-modal"
        role="dialog"
        aria-modal="true"
        aria-label="詳細類別篩選"
      >
        <div className="category-picker-header">
          <div>
            <div className="eyebrow">CATEGORY FILTER</div>
            <h2>選擇題目分組與詳細類別</h2>
          </div>
          <button
            type="button"
            className="category-picker-close"
            onClick={onClose}
            aria-label="關閉詳細類別篩選"
          >
            <X size={20} />
          </button>
        </div>

        <div className="category-picker-search">
          <Search size={16} />
          <input
            type="search"
            aria-label="搜尋類別、科目或難度"
            placeholder="快速搜尋（例如：中級、高級、觀念、物理、密碼學…）"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {query && (
            <button type="button" onClick={() => setQuery("")} aria-label="清除搜尋">
              清除
            </button>
          )}
        </div>

        {query.trim() ? (
          <div className="category-picker-body">
            <p className="category-picker-meta">找到 {searchMatches.length} 個符合的類別</p>
            {searchMatches.length === 0 ? (
              <p className="category-picker-empty">沒有符合「{query}」的類別，試試其他關鍵字或改用分頁瀏覽。</p>
            ) : (
              <div className="category-picker-search-list">
                {searchMatches.map((entry) => (
                  <button
                    key={entry.id}
                    type="button"
                    className="category-leaf-btn"
                    onClick={() => pick(entry.route)}
                  >
                    <div>
                      <span className="category-leaf-crumb">{entry.group}</span>
                      <strong>{entry.label}</strong>
                      <small>{entry.hint}</small>
                    </div>
                    <ArrowRight size={16} />
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : (
          <>
            <div className="category-picker-tabs" role="tablist" aria-label="主分類">
              {tabs.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  className={tab === id ? "active" : ""}
                  onClick={() => setTab(id)}
                >
                  <Icon size={16} />
                  {label}
                </button>
              ))}
            </div>

            <div className="category-picker-body">
              {tab === "apcs" && (
                <div className="category-tree">
                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>實作題（依難度級別）</h3>
                        <p>點選級別直接篩選對應難度的 APCS 實作題</p>
                      </div>
                      <button
                        type="button"
                        className="category-branch-all"
                        onClick={() => pick("apcs?kind=coding")}
                      >
                        全部實作題 <ArrowRight size={14} />
                      </button>
                    </div>
                    <div className="category-level-grid">
                      {APCS_CODING_LEVELS.map((lv) => (
                        <button
                          key={lv.level}
                          type="button"
                          className="category-leaf-btn"
                          onClick={() => pick(`apcs?kind=coding&level=${encodeURIComponent(lv.level)}`)}
                        >
                          <div>
                            <strong>實作 · {lv.level}</strong>
                            <small>{lv.desc}</small>
                          </div>
                          <ArrowRight size={16} />
                        </button>
                      ))}
                    </div>
                    <div className="category-chip-row">
                      <button
                        type="button"
                        className="category-chip"
                        onClick={() => pick("apcs?kind=coding&judge=ready")}
                      >
                        <SlidersHorizontal size={13} /> 僅看可線上 Python 評測題
                      </button>
                      <button
                        type="button"
                        className="category-chip"
                        onClick={() => pick("apcs")}
                      >
                        進入完整 APCS 題庫
                      </button>
                    </div>
                  </div>

                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>觀念題（理論／程式識讀）</h3>
                        <p>歷屆觀念題、官方 Python／C 範例與原創練習</p>
                      </div>
                      <button
                        type="button"
                        className="category-branch-all"
                        onClick={() => pick("apcs?kind=concept")}
                      >
                        全部觀念題 <ArrowRight size={14} />
                      </button>
                    </div>
                    <div className="category-chip-row">
                      {APCS_CONCEPT_LINKS.slice(1).map((item) => (
                        <button
                          key={item.label}
                          type="button"
                          className="category-chip"
                          onClick={() => pick(item.route)}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {tab === "exam" && (
                <div className="category-tree">
                  {EXAM_DOMAINS.map((domain) => (
                    <div className="category-branch" key={domain.title}>
                      <div className="category-branch-head">
                        <h3>{domain.title}</h3>
                      </div>
                      <div className="category-level-grid">
                        {domain.subjects.map((name) => {
                          const info = subjectMap.get(name);
                          return (
                            <button
                              key={name}
                              type="button"
                              className="category-leaf-btn"
                              onClick={() => pick(`practice/${encodeURIComponent(name)}`)}
                            >
                              <div>
                                <strong>{name}</strong>
                                <small>{info ? `${info.ready} 題可練習` : "前往練習"}</small>
                              </div>
                              <ArrowRight size={16} />
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                  <div className="category-branch">
                    <div className="category-chip-row">
                      <button
                        type="button"
                        className="category-chip"
                        onClick={() => pick("term")}
                      >
                        閱讀全部段考歷屆原卷與逐題索引 →
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {tab === "ctf" && (
                <div className="category-tree">
                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>概念主線（理論引導）</h3>
                        <p>依九階段循序練習觀察、推理與旗標驗證</p>
                      </div>
                    </div>
                    <div className="category-chip-row">
                      <button type="button" className="category-chip active" onClick={() => pick("ctf")}>
                        進入 CTF 九階段學習主線（40 題）
                      </button>
                      <button type="button" className="category-chip" onClick={() => pick("ctf?view=series")}>
                        瀏覽全部 CTF 系列題庫
                      </button>
                    </div>
                  </div>

                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>實作挑戰（先選難度，再選領域）</h3>
                        <p>依難度分級直接切入對應資安領域</p>
                      </div>
                    </div>
                    <div className="category-chip-row" aria-label="CTF 難度預選">
                      {CTF_DIFFICULTIES.map((d) => (
                        <button
                          key={d.value || "all"}
                          type="button"
                          className={ctfDifficulty === d.value ? "category-chip active" : "category-chip"}
                          onClick={() => setCtfDifficulty(d.value)}
                        >
                          {d.label}
                        </button>
                      ))}
                    </div>
                    <div className="category-level-grid">
                      {CTF_SERIES_LIST.map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          className="category-leaf-btn"
                          onClick={() =>
                            pick(
                              `ctf?view=series&series=${s.id}${
                                ctfDifficulty ? `&difficulty=${ctfDifficulty}` : ""
                              }`,
                            )
                          }
                        >
                          <div>
                            <strong>
                              {s.title} · {s.en}
                            </strong>
                            <small>{s.desc}</small>
                          </div>
                          <ArrowRight size={16} />
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {tab === "gsat" && showGsat && (
                <div className="category-tree">
                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>學測電子化刷題（111–115 學年度）</h3>
                        <p>直接依原考卷順序整卷作答，或依子科／單元／題型篩選刷題</p>
                      </div>
                      <button
                        type="button"
                        className="category-branch-all"
                        onClick={() => pick("gsat")}
                      >
                        全部學測考卷 <ArrowRight size={14} />
                      </button>
                    </div>
                    <div className="category-chip-row">
                      {GSAT_SUBJECTS.map((subj) => (
                        <button
                          key={subj}
                          type="button"
                          className="category-chip"
                          onClick={() => pick(`gsat?subject=${encodeURIComponent(subj)}`)}
                        >
                          {subj}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {tab === "motorcycle" && (
                <div className="category-tree">
                  <div className="category-branch">
                    <div className="category-branch-head">
                      <div>
                        <h3>機車筆試</h3>
                        <p>先診斷 50 題找出弱點，再依弱點安排補強與追加練習</p>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="category-leaf-btn"
                      onClick={() => pick("motorcycle")}
                    >
                      <div>
                        <strong>開始機車筆試診斷與補強</strong>
                        <small>公路局機車題庫 · 50 題診斷與弱點補強</small>
                      </div>
                      <ArrowRight size={16} />
                    </button>
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
