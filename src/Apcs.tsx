import React, {useEffect, useMemo, useRef, useState} from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import {ChevronDown, ChevronUp, RotateCcw, Search, SlidersHorizontal, X} from 'lucide-react';
import {IdeCodeBlock, PlainCodeBlock} from './MathText';
import './apcs.css';

type Api = (path:string, init?:RequestInit)=>Promise<any>;
type Problem = {id:string;version:string;title:string;kind:'coding'|'concept';level?:string;exam:string;number?:number;topic:string;language:string;body:string;options?:string[];choices?:{label:string;value:string;text:string}[];samples?:{input:string;output:string}[];assets?:{index:number;name:string}[];judge_ready:boolean;judge_label:string;content_status:string;sources:{url:string;label:string}[];progress?:{attempts:number;solved:number};draft?:{code:string;revision:number};history?:Submission[]};
type Submission = {id:string;state:string;mode:string;created:number;code?:string;result:{verdict?:string;passed?:number;total?:number;scope?:string;correct?:string;explanation?:string;samples?:{verdict:string;stdout:string;stderr:string;expected:string}[]}};
type GroupMode = 'auto' | 'level' | 'language' | 'exam' | 'topic' | 'flat';

const verdicts:Record<string,string>={AC:'通過',WA:'答案錯誤',RE:'執行錯誤',TLE:'超過時間限制',MLE:'超過記憶體限制',OLE:'輸出超過限制',IE:'評測系統錯誤，請重試'};
const markdownPlugins=[remarkGfm,remarkMath];
const CODING_LEVELS = ['初級', '中級', '中高級', '高級'] as const;
const LANGUAGE_ORDER: Record<string, number> = {'Python': 1, 'C': 2, 'C++': 3};
const LEVEL_ORDER: Record<string, number> = {'初級': 1, '中級': 2, '中高級': 3, '高級': 4, '觀念': 5, '未分級': 6};
const LEVEL_CLASS: Record<string, string> = {'初級': 'level-b', '中級': 'level-m', '中高級': 'level-mh', '高級': 'level-h', '觀念': 'level-c'};
const PREVIEW_LIMIT = 6;

function inferLevel(p: Problem): string {
  if (p.level) return p.level;
  if (p.kind === 'concept') return '觀念';
  for (const lv of ['中高級', '初級', '中級', '高級']) {
    if (p.title.includes(lv)) return lv;
  }
  if (p.exam.endsWith('-b')) return '初級';
  if (p.exam.endsWith('-mh')) return '中高級';
  if (p.exam.endsWith('-m')) return '中級';
  if (p.exam.endsWith('-h')) return '高級';
  return ({1: '初級', 2: '中級', 3: '中高級', 4: '高級'} as Record<number, string>)[p.number || 0] || '未分級';
}

function Markdown({text, plainCode = false}:{text:string; plainCode?:boolean}) {
  return (
    <ReactMarkdown
      remarkPlugins={markdownPlugins}
      rehypePlugins={[rehypeKatex]}
      skipHtml
      components={{
        a:({children,href})=><a href={href} target="_blank" rel="noreferrer">{children}</a>,
        img:()=>null,
        pre:({children})=>{
          if (plainCode) return <>{children}</>;
          return <pre>{children}</pre>;
        },
        code:({className,children,...props})=>{
          const m=/language-([\w+-]+)/.exec(className||'');
          if(m) {
            const codeText = String(children).replace(/\n$/,'');
            if (plainCode) return <PlainCodeBlock language={m[1]} code={codeText}/>;
            return <IdeCodeBlock language={m[1]} code={codeText}/>;
          }
          return <code className={className} {...props}>{children}</code>;
        }
      }}
    >
      {text}
    </ReactMarkdown>
  );
}

function Asset({pid,index,name,token}:{pid:string;index:number;name:string;token:string}) {
  const [url,setUrl]=useState(''); const [error,setError]=useState('');
  useEffect(()=>{let live=true;let object='';const controller=new AbortController();
    fetch(`/study/api/apcs/problems/${pid}/assets/${index}`,{headers:{Authorization:`Bearer ${token}`},signal:controller.signal})
      .then(r=>{if(!r.ok)throw Error('附圖載入失敗');return r.blob()}).then(blob=>{if(live){object=URL.createObjectURL(blob);setUrl(object)}})
      .catch(e=>{if(live)setError(e.message)});
    return ()=>{live=false;controller.abort();if(object)URL.revokeObjectURL(object)};
  },[pid,index,token]);
  return <figure>{url?<a href={url} target="_blank" rel="noreferrer" title="開啟原尺寸"><img src={url} alt={name}/></a>:<p>{error||'載入附圖…'}</p>}<figcaption>{name} · 點圖放大</figcaption></figure>;
}
function Result({s}:{s:Submission}) {
  const r=s.result;
  return <section className="apcs-result" aria-live="polite"><strong>{s.state==='queued'?'排隊中':s.state==='running'?'評測中':s.mode==='sample'&&r.verdict==='AC'?'範例通過（不計整題完成）':verdicts[r.verdict||'']||'等待結果'}</strong>
    {r.total!==undefined&&<p>通過 {r.passed} / {r.total} 組 · {s.mode==='sample'?'公開範例':'本站測資'}</p>}
    {r.correct&&<p>正解：{r.correct}</p>}{r.explanation&&<Markdown text={r.explanation}/>}
    {r.samples?.map((sample,i)=><details key={i} open={sample.verdict!=='AC'}><summary>範例 {i+1}：{verdicts[sample.verdict]}</summary><p>你的輸出</p><pre>{sample.stdout||'（空白）'}</pre><p>預期輸出</p><pre>{sample.expected}</pre>{sample.stderr&&<><p>執行訊息</p><pre>{sample.stderr}</pre></>}</details>)}
  </section>;
}

export function Apcs({api,uid,token,initialId,initialQuery}:{api:Api;uid:string;token:string;initialId?:string;initialQuery?:string}) {
  const apiRef=useRef(api);apiRef.current=api;
  const [items,setItems]=useState<Problem[]>([]);const [inventory,setInventory]=useState<any>({});const [error,setError]=useState('');
  const [conceptPapers,setConceptPapers]=useState<{id:string;variant:string;title:string;ready_count:number}[]>([]);
  const [startingPaper,setStartingPaper]=useState('');
  const [kind,setKind]=useState<'all'|'concept'|'coding'>('all');
  const [language,setLanguage]=useState('');
  const [level,setLevel]=useState('');
  const [exam,setExam]=useState('');
  const [topic,setTopic]=useState('');
  const [judge,setJudge]=useState('');
  const [progress,setProgress]=useState('');
  const [search,setSearch]=useState('');
  const [groupMode,setGroupMode]=useState<GroupMode>('auto');
  const [filterOpen,setFilterOpen]=useState(false);
  const [expandedGroups,setExpandedGroups]=useState<Record<string,boolean>>({});
  const [loaded,setLoaded]=useState(false);

  const lastQuery = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (!initialQuery) {
      lastQuery.current = '';
      return;
    }
    if (lastQuery.current === initialQuery) return;
    lastQuery.current = initialQuery;
    const params = new URLSearchParams(initialQuery);
    const qKind = params.get('kind');
    const qLang = params.get('language') || params.get('lang') || '';
    const qLevel = params.get('level') || '';
    const qExam = params.get('exam') || '';
    const qTopic = params.get('topic') || '';
    const qJudge = params.get('judge') || '';
    const qProgress = params.get('progress') || '';
    const qSearch = params.get('q') || '';
    if (qLevel) {
      setKind('coding');
      setLevel(qLevel);
      setLanguage('');
    } else if (qKind === 'concept' || qKind === 'coding' || qKind === 'all') {
      setKind(qKind);
      setLevel('');
      setLanguage(qLang);
    } else if (qLang) {
      setKind('concept');
      setLevel('');
      setLanguage(qLang);
    }
    setExam(qExam);
    setTopic(qTopic);
    setJudge(qJudge);
    setProgress(qProgress);
    setSearch(qSearch);
    if (qExam || qTopic || qJudge || qProgress) {
      setFilterOpen(true);
    }
  }, [initialQuery]);

  const refresh=()=>Promise.all([
    apiRef.current('/apcs/problems'),
    apiRef.current('/papers?track=apcs').catch(()=>({papers:[]})),
  ]).then(([r,p])=>{setItems(r.problems);setInventory(r.inventory);setConceptPapers(p.papers||[]);setLoaded(true)}).catch(e=>setError(e.message));
  useEffect(()=>{void refresh()},[uid,initialId]);

  const startConceptPaper = async (paperId: string) => {
    setStartingPaper(paperId);
    setError('');
    try {
      const s = await apiRef.current('/sessions', {
        method: 'POST',
        body: JSON.stringify({ track: 'apcs', mode: 'paper', paper_id: paperId }),
      });
      location.hash = 'session/' + s.id;
    } catch (e: any) {
      setError(e.message);
      setStartingPaper('');
    }
  };

  const normalized = useMemo(() => items.map(p => ({...p, level: inferLevel(p)})), [items]);
  const conceptItems = useMemo(() => normalized.filter(p => p.kind === 'concept'), [normalized]);
  const codingItems = useMemo(() => normalized.filter(p => p.kind === 'coding'), [normalized]);

  const kindScoped = useMemo(() => (
    kind === 'all' ? normalized : normalized.filter(p => p.kind === kind)
  ), [normalized, kind]);

  const availableLanguages = useMemo(() => (
    [...new Set(kindScoped.map(p => p.language).filter(Boolean))].sort((a, b) => (LANGUAGE_ORDER[a] || 99) - (LANGUAGE_ORDER[b] || 99) || a.localeCompare(b))
  ), [kindScoped]);
  const availableExams = useMemo(() => (
    [...new Set(kindScoped.filter(p => !language || (p.language || '其他') === language).map(p => p.exam))].sort().reverse()
  ), [kindScoped, language]);
  const availableTopics = useMemo(() => [...new Set(kindScoped.map(p => p.topic))].sort(), [kindScoped]);

  const codingLevelCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const p of codingItems) {
      const lv = p.level || '未分級';
      counts[lv] = (counts[lv] || 0) + 1;
    }
    return counts;
  }, [codingItems]);

  const conceptLanguageCards = useMemo(() => {
    const byLang = new Map<string, Problem[]>();
    for (const p of conceptItems) {
      const langKey = p.language || '其他';
      const arr = byLang.get(langKey);
      if (arr) arr.push(p);
      else byLang.set(langKey, [p]);
    }
    return [...byLang.entries()]
      .sort((a, b) => (LANGUAGE_ORDER[a[0]] || 99) - (LANGUAGE_ORDER[b[0]] || 99) || a[0].localeCompare(b[0]))
      .map(([langKey, list]) => {
        const exams = [...new Set(list.map(p => p.exam))].sort().reverse();
        const solved = list.filter(p => p.progress?.solved).length;
        return {
          lang: langKey,
          title: langKey === 'Python' ? 'Python 觀念題' : langKey === 'C' ? 'C 語言觀念題' : `${langKey} 觀念題`,
          eyebrow: langKey === 'Python' ? 'PYTHON 3 · 程式識讀' : langKey === 'C' ? 'C LANGUAGE · 程式識讀' : `${langKey.toUpperCase()} · 程式識讀`,
          description:
            langKey === 'Python'
              ? '2025 官方範例與歷屆等價改寫 Python 3 理論題，純文字清晰呈現。'
              : langKey === 'C'
                ? '2016–2017 歷屆與 2025 範例 C 語言理論題。'
                : `${langKey} 程式識讀理論題。`,
          total: list.length,
          solved,
          exams,
        };
      });
  }, [conceptItems]);

  const conceptExamShortcuts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const p of conceptItems) {
      if (language && (p.language || '其他') !== language) continue;
      counts[p.exam] = (counts[p.exam] || 0) + 1;
    }
    return Object.entries(counts).sort((a, b) => b[0].localeCompare(a[0]));
  }, [conceptItems, language]);

  const filtered = useMemo(() => normalized.filter(p =>
    (kind === 'all' || p.kind === kind) &&
    (!language || (p.language || '其他') === language) &&
    (!level || p.level === level) &&
    (!exam || p.exam === exam) &&
    (!topic || p.topic === topic) &&
    (!judge || (judge === 'ready' ? p.judge_ready : !p.judge_ready)) &&
    (!progress || (progress === 'solved' ? p.progress?.solved : !p.progress?.solved)) &&
    (!search || `${p.title} ${p.topic} ${p.exam} ${p.language || ''} ${p.level || ''}`.toLowerCase().includes(search.toLowerCase()))
  ), [normalized, kind, language, level, exam, topic, judge, progress, search]);

  const effectiveGroupMode: Exclude<GroupMode, 'auto'> = useMemo(() => {
    if (groupMode !== 'auto') return groupMode;
    if (kind === 'concept') return language ? 'exam' : 'language';
    return 'level';
  }, [groupMode, kind, language]);

  const grouped = useMemo(() => {
    if (effectiveGroupMode === 'flat') {
      return [{key: 'all', title: '符合條件的題目', items: filtered}];
    }
    const buckets = new Map<string, Problem[]>();
    for (const p of filtered) {
      const key =
        effectiveGroupMode === 'level'
          ? (p.kind === 'concept' ? '觀念（理論）' : `實作 · ${p.level || '未分級'}`)
          : effectiveGroupMode === 'language'
            ? (p.language || '其他')
            : effectiveGroupMode === 'exam'
              ? p.exam
              : p.topic;
      const arr = buckets.get(key);
      if (arr) arr.push(p);
      else buckets.set(key, [p]);
    }
    const entries = [...buckets.entries()].map(([key, list]) => ({
      key,
      title: effectiveGroupMode === 'language' ? `${key} 觀念題` : key,
      items: list,
    }));
    if (effectiveGroupMode === 'level') {
      entries.sort((a, b) => {
        const aLv = a.key.replace(/^實作 · /, '').replace(/^觀念（理論）$/, '觀念');
        const bLv = b.key.replace(/^實作 · /, '').replace(/^觀念（理論）$/, '觀念');
        return (LEVEL_ORDER[aLv] || 99) - (LEVEL_ORDER[bLv] || 99);
      });
    } else if (effectiveGroupMode === 'language') {
      entries.sort((a, b) => (LANGUAGE_ORDER[a.key] || 99) - (LANGUAGE_ORDER[b.key] || 99) || a.key.localeCompare(b.key));
    } else if (effectiveGroupMode === 'exam') {
      entries.sort((a, b) => b.key.localeCompare(a.key));
    } else {
      entries.sort((a, b) => b.items.length - a.items.length || a.key.localeCompare(b.key));
    }
    return entries;
  }, [filtered, effectiveGroupMode]);

  if (initialId) return <Workspace key={uid+'/'+initialId} pid={initialId} api={api} uid={uid} token={token}/>;

  const activeAdvancedCount = [language, exam, topic, judge, progress, groupMode !== 'auto' ? groupMode : ''].filter(Boolean).length;
  const hasAnyFilter = kind !== 'all' || Boolean(language || level || exam || topic || judge || progress || search || groupMode !== 'auto');

  const selectKind = (next: 'all' | 'concept' | 'coding') => {
    setKind(next);
    if (next !== 'coding') setLevel('');
    setLanguage('');
    setExam('');
    setTopic('');
    setExpandedGroups({});
  };

  const selectConceptLanguage = (lang: string) => {
    setKind('concept');
    setLevel('');
    setLanguage(lang);
    setExam('');
    setExpandedGroups({});
  };

  const selectCodingLevel = (lv: string) => {
    setKind('coding');
    setLevel(lv);
    setExpandedGroups({});
  };

  const resetAll = () => {
    setKind('all');
    setLanguage('');
    setLevel('');
    setExam('');
    setTopic('');
    setJudge('');
    setProgress('');
    setSearch('');
    setGroupMode('auto');
    setExpandedGroups({});
  };

  const activeTags: {key: string; label: string; clear: () => void}[] = [];
  if (kind !== 'all') activeTags.push({key: 'kind', label: `題型：${kind === 'concept' ? '觀念（理論）' : '實作'}`, clear: () => selectKind('all')});
  if (language) activeTags.push({key: 'language', label: `語言：${language}`, clear: () => { setLanguage(''); setExam(''); }});
  if (level) activeTags.push({key: 'level', label: `難度：${level}`, clear: () => setLevel('')});
  if (exam) activeTags.push({key: 'exam', label: `場次：${exam}`, clear: () => setExam('')});
  if (topic) activeTags.push({key: 'topic', label: `主題：${topic}`, clear: () => setTopic('')});
  if (judge) activeTags.push({key: 'judge', label: judge === 'ready' ? '可線上評測' : '僅範例試跑', clear: () => setJudge('')});
  if (progress) activeTags.push({key: 'progress', label: progress === 'solved' ? '已完成' : '尚未完成', clear: () => setProgress('')});
  if (search) activeTags.push({key: 'search', label: `關鍵字：${search}`, clear: () => setSearch('')});

  const showConceptLangHub =
    kind === 'concept' &&
    !language &&
    !exam &&
    !topic &&
    !progress &&
    !search &&
    groupMode === 'auto';

  const showAllConceptAsLangCards =
    kind === 'all' &&
    !language &&
    !level &&
    !exam &&
    !topic &&
    !judge &&
    !progress &&
    !search &&
    groupMode === 'auto';

  const renderLanguageCards = () => (
    <div className="apcs-lang-grid" role="region" aria-label="選擇觀念題程式語言">
      {conceptLanguageCards.map(card => (
        <button
          key={card.lang}
          type="button"
          className="apcs-lang-card"
          onClick={() => selectConceptLanguage(card.lang)}
        >
          <span className="apcs-lang-eyebrow">{card.eyebrow}</span>
          <h3>{card.title}</h3>
          <p>{card.description}</p>
          <div className="apcs-lang-exams">
            {card.exams.map(ex => (
              <span key={ex} className="apcs-lang-exam-chip">{ex}</span>
            ))}
          </div>
          <div className="apcs-lang-footer">
            <span>{card.total} 題 · 已完成 {card.solved} 題</span>
            <span className="apcs-lang-enter">進入題庫 →</span>
          </div>
        </button>
      ))}
    </div>
  );

  return <section className="apcs">
    <div className="apcs-heading">
      <div>
        <p className="eyebrow">APCS · PYTHON</p>
        <h1>程式，一題一題練。</h1>
        <p>依觀念（理論）與實作級別（初級／中級／中高級／高級）分組篩選，專注練最需要的題型。</p>
      </div>
      <a className="button" href="#practice/APCS">24 題原創練習 →</a>
    </div>
    {error&&<p role="alert">{error}</p>}
    <div className="apcs-stats">
      <button type="button" className={kind === 'concept' ? 'apcs-stat-btn active' : 'apcs-stat-btn'} onClick={() => selectKind(kind === 'concept' ? 'all' : 'concept')}>
        <strong>{conceptItems.length}</strong>觀念（理論）
      </button>
      <button type="button" className={kind === 'coding' && !level ? 'apcs-stat-btn active' : 'apcs-stat-btn'} onClick={() => selectKind(kind === 'coding' && !level ? 'all' : 'coding')}>
        <strong>{codingItems.length}</strong>實作題
      </button>
      <button type="button" className={judge === 'ready' ? 'apcs-stat-btn active' : 'apcs-stat-btn'} onClick={() => { setKind('coding'); setJudge(judge === 'ready' ? '' : 'ready'); }}>
        <strong>{codingItems.filter(p => p.judge_ready).length}</strong>可線上評測
      </button>
      <button type="button" className={progress === 'solved' ? 'apcs-stat-btn active' : 'apcs-stat-btn'} onClick={() => setProgress(progress === 'solved' ? '' : 'solved')}>
        <strong>{normalized.filter(p => p.progress?.solved).length}</strong>已完成
      </button>
    </div>

    <div className="apcs-toolbar">
      <div className="apcs-primary-tabs" role="tablist" aria-label="APCS 主要分組">
        <button type="button" role="tab" aria-selected={kind === 'all'} className={kind === 'all' ? 'apcs-pill active' : 'apcs-pill'} onClick={() => selectKind('all')}>
          全部 <span>{normalized.length}</span>
        </button>
        <button type="button" role="tab" aria-selected={kind === 'concept'} className={kind === 'concept' ? 'apcs-pill active' : 'apcs-pill'} onClick={() => selectKind('concept')}>
          觀念（理論） <span>{conceptItems.length}</span>
        </button>
        <button type="button" role="tab" aria-selected={kind === 'coding'} className={kind === 'coding' ? 'apcs-pill active' : 'apcs-pill'} onClick={() => selectKind('coding')}>
          實作 <span>{codingItems.length}</span>
        </button>
      </div>

      <div className="apcs-toolbar-actions">
        <label className="apcs-search-box">
          <Search size={15} />
          <input aria-label="搜尋題目" value={search} onChange={e=>setSearch(e.target.value)} placeholder="搜尋題名、主題或級別"/>
        </label>
        <button
          type="button"
          className={filterOpen || activeAdvancedCount > 0 ? 'apcs-filter-trigger active' : 'apcs-filter-trigger'}
          aria-expanded={filterOpen}
          onClick={() => setFilterOpen(v => !v)}
        >
          <SlidersHorizontal size={15} />
          詳細篩選
          {activeAdvancedCount > 0 && <span className="apcs-filter-badge">{activeAdvancedCount}</span>}
          {filterOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
      </div>
    </div>

    {kind === 'coding' && (
      <div className="apcs-subbar" role="group" aria-label="實作難度分組">
        <span className="apcs-subbar-label">實作分級</span>
        <button type="button" className={!level ? 'apcs-subpill active' : 'apcs-subpill'} onClick={() => setLevel('')}>
          全部實作 <span>{codingItems.length}</span>
        </button>
        {CODING_LEVELS.map(lv => (
          <button
            key={lv}
            type="button"
            className={level === lv ? 'apcs-subpill active' : 'apcs-subpill'}
            onClick={() => setLevel(level === lv ? '' : lv)}
          >
            {lv} <span>{codingLevelCounts[lv] || 0}</span>
          </button>
        ))}
        <button
          type="button"
          className={judge === 'ready' ? 'apcs-subpill accent active' : 'apcs-subpill accent'}
          onClick={() => setJudge(judge === 'ready' ? '' : 'ready')}
        >
          僅看可線上評測
        </button>
      </div>
    )}

    {kind === 'concept' && language && (
      <div className="apcs-subbar" role="group" aria-label="觀念題語言切換">
        <button type="button" className="apcs-back-btn" onClick={() => selectConceptLanguage('')}>
          ← 選擇語言
        </button>
        <span className="apcs-subbar-label">目前語言</span>
        {conceptLanguageCards.map(card => (
          <button
            key={card.lang}
            type="button"
            className={language === card.lang ? 'apcs-subpill active' : 'apcs-subpill'}
            onClick={() => selectConceptLanguage(card.lang)}
          >
            {card.lang} <span>{card.total}</span>
          </button>
        ))}
        {conceptExamShortcuts.length === 1 && (() => {
          const onlyExam = conceptExamShortcuts[0][0];
          const matchedPaper = conceptPapers.find(cp => cp.variant === onlyExam);
          return matchedPaper ? (
            <button
              type="button"
              className="apcs-subpill accent active"
              disabled={Boolean(startingPaper)}
              onClick={() => void startConceptPaper(matchedPaper.id)}
            >
              {startingPaper === matchedPaper.id ? '開啟整卷中…' : `整份 ${onlyExam} 互動刷題（${matchedPaper.ready_count} 題）→`}
            </button>
          ) : null;
        })()}
      </div>
    )}

    {kind === 'concept' && language && conceptExamShortcuts.length > 1 && (
      <div className="apcs-subbar" role="group" aria-label="觀念題場次分組">
        <span className="apcs-subbar-label">{language} 場次</span>
        <button type="button" className={!exam ? 'apcs-subpill active' : 'apcs-subpill'} onClick={() => setExam('')}>
          全部 {language} <span>{conceptExamShortcuts.reduce((acc, [, c]) => acc + c, 0)}</span>
        </button>
        {conceptExamShortcuts.map(([ex, cnt]) => (
          <button
            key={ex}
            type="button"
            className={exam === ex ? 'apcs-subpill active' : 'apcs-subpill'}
            onClick={() => setExam(exam === ex ? '' : ex)}
          >
            {ex} <span>{cnt}</span>
          </button>
        ))}
        {exam && (() => {
          const matchedPaper = conceptPapers.find(cp => cp.variant === exam);
          return matchedPaper ? (
            <button
              type="button"
              className="apcs-subpill accent active"
              disabled={Boolean(startingPaper)}
              onClick={() => void startConceptPaper(matchedPaper.id)}
            >
              {startingPaper === matchedPaper.id ? '開啟整卷中…' : `整份 ${exam} 互動刷題（${matchedPaper.ready_count} 題）→`}
            </button>
          ) : null;
        })()}
      </div>
    )}

    {filterOpen && (
      <section className="apcs-advanced-panel" aria-label="APCS 詳細篩選條件">
        <div className="apcs-filters">
          <label>題型
            <select aria-label="題型" value={kind} onChange={e=>selectKind(e.target.value as 'all'|'concept'|'coding')}>
              <option value="all">全部題型</option>
              <option value="concept">觀念題（理論）</option>
              <option value="coding">實作題</option>
            </select>
          </label>
          <label>語言
            <select aria-label="語言" value={language} onChange={e=>{ setLanguage(e.target.value); setExam(''); }}>
              <option value="">全部語言</option>
              {availableLanguages.map(x=><option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label>實作難度
            <select
              aria-label="實作難度"
              value={level}
              onChange={e => {
                const v = e.target.value;
                if (v) selectCodingLevel(v);
                else setLevel('');
              }}
            >
              <option value="">全部級別</option>
              {CODING_LEVELS.map(lv => (
                <option key={lv} value={lv}>{lv}（{codingLevelCounts[lv] || 0} 題）</option>
              ))}
            </select>
          </label>
          <label>場次
            <select aria-label="場次" value={exam} onChange={e=>setExam(e.target.value)}>
              <option value="">全部場次</option>
              {availableExams.map(x=><option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label>主題
            <select aria-label="主題" value={topic} onChange={e=>setTopic(e.target.value)}>
              <option value="">全部主題</option>
              {availableTopics.map(x=><option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label>評測狀態
            <select aria-label="評測狀態" value={judge} onChange={e=>setJudge(e.target.value)}>
              <option value="">全部狀態</option>
              <option value="ready">可線上評測</option>
              <option value="sample">僅範例試跑</option>
            </select>
          </label>
          <label>進度
            <select aria-label="進度" value={progress} onChange={e=>setProgress(e.target.value)}>
              <option value="">全部進度</option>
              <option value="solved">已完成</option>
              <option value="unsolved">尚未完成</option>
            </select>
          </label>
          <label>分組方式
            <select aria-label="分組方式" value={groupMode} onChange={e=>setGroupMode(e.target.value as GroupMode)}>
              <option value="auto">自動分組（推薦）</option>
              <option value="language">依語言（Python / C）分組</option>
              <option value="level">依難度／理論實作分組</option>
              <option value="exam">依場次分組</option>
              <option value="topic">依主題分組</option>
              <option value="flat">不折疊平鋪列表</option>
            </select>
          </label>
        </div>
        <div className="apcs-advanced-footer">
          <span className="muted">可同時組合題型、實作級別、主題、場次與進度篩選。</span>
          {hasAnyFilter && (
            <button type="button" className="apcs-reset-btn" onClick={resetAll}>
              <RotateCcw size={14} /> 重設全部條件
            </button>
          )}
        </div>
      </section>
    )}

    {activeTags.length > 0 && (
      <div className="apcs-active-tags" aria-label="已套用的篩選條件">
        {activeTags.map(tag => (
          <button key={tag.key} type="button" className="apcs-active-chip" onClick={tag.clear}>
            {tag.label} <X size={13} />
          </button>
        ))}
        <button type="button" className="apcs-clear-all" onClick={resetAll}>清除全部</button>
      </div>
    )}

    {showConceptLangHub ? (
      <section className="apcs-lang-hub">
        <div className="apcs-group-header">
          <div className="apcs-group-title">
            <h2>選擇觀念（理論）題語言</h2>
            <span className="apcs-group-count">先選擇程式語言，點進去即可瀏覽各場次與開始作答</span>
          </div>
        </div>
        {loaded && conceptLanguageCards.length > 0 ? renderLanguageCards() : null}
      </section>
    ) : (
      <>
        <p className="muted">共 {filtered.length} 題符合條件 · 實作使用 Python 3。自建測資的判分不等同官方級分。</p>
        {loaded&&!items.length&&<p>此帳號目前沒有可存取的歷屆題目，仍可使用原創練習。</p>}
        {loaded&&items.length>0&&filtered.length===0&&(
          <div className="apcs-empty">
            <p>目前篩選條件沒有符合的題目。</p>
            <button type="button" onClick={resetAll}>清除篩選，查看全部 APCS 題目</button>
          </div>
        )}

        <div className="apcs-groups">
          {grouped.map(group => {
            const isAllConceptLangBucket = showAllConceptAsLangCards && group.key === '觀念（理論）';
            const shouldTruncate = grouped.length > 1 && group.items.length > PREVIEW_LIMIT && !expandedGroups[group.key];
            const visibleItems = shouldTruncate ? group.items.slice(0, PREVIEW_LIMIT) : group.items;
            const solvedCount = group.items.filter(p => p.progress?.solved).length;
            const rawLevel = group.key.replace(/^實作 · /, '');
            const canFocusLevel = effectiveGroupMode === 'level' && grouped.length > 1;
            return (
              <section className="apcs-group-section" key={group.key}>
                {effectiveGroupMode !== 'flat' && (
                  <div className="apcs-group-header">
                    <div className="apcs-group-title">
                      <h2>{group.title}</h2>
                      <span className="apcs-group-count">{group.items.length} 題 · 已完成 {solvedCount} 題</span>
                    </div>
                    <div className="apcs-group-actions">
                      {effectiveGroupMode === 'exam' && (() => {
                        const matchedPaper = conceptPapers.find(cp => cp.variant === group.key);
                        return matchedPaper ? (
                          <button
                            type="button"
                            className="apcs-group-toggle"
                            disabled={Boolean(startingPaper)}
                            onClick={() => void startConceptPaper(matchedPaper.id)}
                          >
                            {startingPaper === matchedPaper.id ? '載入中…' : `整卷順序刷題（${matchedPaper.ready_count} 題）→`}
                          </button>
                        ) : null;
                      })()}
                      {effectiveGroupMode === 'language' && grouped.length > 1 && (
                        <button
                          type="button"
                          className="apcs-group-link"
                          onClick={() => selectConceptLanguage(group.key)}
                        >
                          只看 {group.key} →
                        </button>
                      )}
                      {canFocusLevel && (
                        <button
                          type="button"
                          className="apcs-group-link"
                          onClick={() => {
                            if (group.key === '觀念（理論）') selectKind('concept');
                            else selectCodingLevel(rawLevel);
                          }}
                        >
                          {group.key === '觀念（理論）' ? '進入語言分類 →' : '只看此分組 →'}
                        </button>
                      )}
                      {!isAllConceptLangBucket && grouped.length > 1 && group.items.length > PREVIEW_LIMIT && (
                        <button
                          type="button"
                          className="apcs-group-toggle"
                          onClick={() => setExpandedGroups(prev => ({...prev, [group.key]: !prev[group.key]}))}
                        >
                          {expandedGroups[group.key] ? '收合' : `展開全部 ${group.items.length} 題`}
                        </button>
                      )}
                    </div>
                  </div>
                )}
                {isAllConceptLangBucket ? (
                  renderLanguageCards()
                ) : (
                  <div className="apcs-list">
                    {visibleItems.map(p => (
                      <a href={'#apcs/'+p.id} className="apcs-card" key={p.id}>
                        <div className="apcs-card-top">
                          <span className="apcs-badge">{p.kind==='concept'?'觀念':'實作'}</span>
                          {p.kind === 'coding' && p.level && (
                            <span className={`apcs-level-badge ${LEVEL_CLASS[p.level] || ''}`}>{p.level}</span>
                          )}
                          <span className="muted">{p.exam}{p.language ? ` · ${p.language}` : ''}</span>
                        </div>
                        <h3>{p.title}</h3>
                        <p>{p.topic}</p>
                        <div className="apcs-card-bottom">
                          <span>{p.judge_label}</span>
                          <span>{p.progress?.solved?'✓ 已完成':p.progress?.attempts?'練習中':'開始練習 →'}</span>
                        </div>
                      </a>
                    ))}
                  </div>
                )}
              </section>
            );
          })}
        </div>
      </>
    )}

    {inventory.notes&&<details className="apcs-inventory"><summary>收錄範圍與待補項目</summary>{inventory.notes.map((n:string)=><p key={n}>{n}</p>)}<p>核對日期：{inventory.as_of}</p>{inventory.missing?.map((m:any,i:number)=><p key={i}>{m.id}：{m.reason}</p>)}</details>}
  </section>;
}

function Workspace({pid,api,uid,token}:{pid:string;api:Api;uid:string;token:string}) {
  const apiRef=useRef(api);apiRef.current=api;
  const [p,setP]=useState<Problem|null>(null);const [code,setCode]=useState('');const [answer,setAnswer]=useState('');const [error,setError]=useState('');const [saveStatus,setSaveStatus]=useState('');
  const [busy,setBusy]=useState(false);const [current,setCurrent]=useState<Submission|null>(null);const [history,setHistory]=useState<Submission[]>([]);const [solution,setSolution]=useState<any>(null);
  const revision=useRef(0);const codeRef=useRef('');const dirty=useRef(false);const saving=useRef(false);const conflict=useRef(false);const live=useRef(true);
  const localKey=`study-apcs:${uid}:${pid}`;
  const request=useRef<{payload:string;id:string}|null>(null);
  const remember=(text:string)=>{try{localStorage.setItem(localKey,JSON.stringify({code:text,revision:revision.current}))}catch{setSaveStatus('瀏覽器無法保存草稿，請手動儲存或複製程式')}};
  useEffect(()=>{live.current=true;apiRef.current('/apcs/problems/'+pid).then(r=>{if(!live.current)return;setP(r);setHistory(r.history);revision.current=r.draft.revision;
    let text=r.draft.code;try{const local=JSON.parse(localStorage.getItem(localKey)||'null');if(local){text=local.code;dirty.current=text!==r.draft.code;if(dirty.current&&local.revision!==r.draft.revision){conflict.current=true;setError('伺服器草稿已變更。本機稿已保留，請先比較或複製內容；按「儲存本機稿」才會覆寫伺服器稿。')}}}catch{}
    codeRef.current=text;setCode(text);setSaveStatus(dirty.current?'本機草稿已恢復':'草稿已同步');
    const pending=r.history.find((s:Submission)=>s.state==='queued'||s.state==='running');if(pending)setCurrent(pending);
  }).catch(e=>setError(e.message));return()=>{live.current=false}},[pid,uid]);
  const save=async(manual=false)=>{
    if(!p||saving.current||!dirty.current||(conflict.current&&!manual))return;
    saving.current=true;const text=codeRef.current;setSaveStatus('儲存中…');
    try{const r=await apiRef.current(`/apcs/problems/${pid}/draft`,{method:'PUT',body:JSON.stringify({code:text,revision:revision.current})});revision.current=r.revision;conflict.current=false;
      if(codeRef.current===text){dirty.current=false;localStorage.removeItem(localKey)}else remember(codeRef.current);
      if(live.current)setSaveStatus(dirty.current?'尚有修改待儲存':'草稿已同步');
    }catch(e:any){if(e.status===409){conflict.current=true;const fresh=await apiRef.current('/apcs/problems/'+pid).catch(()=>null);if(fresh)revision.current=fresh.draft.revision}if(live.current){setError(e.message);setSaveStatus('已保留本機草稿；同步失敗')}}finally{saving.current=false}
  };
  const saveRef=useRef(save);saveRef.current=save;
  useEffect(()=>{const timer=window.setInterval(()=>void saveRef.current(),1200);const before=(e:BeforeUnloadEvent)=>{if(dirty.current){e.preventDefault();e.returnValue=''}};window.addEventListener('beforeunload',before);return()=>{clearInterval(timer);window.removeEventListener('beforeunload',before)}},[]);
  useEffect(()=>{if(!current||current.state==='done')return;let cancelled=false;const timer=setInterval(()=>{
    apiRef.current('/apcs/submissions/'+current.id).then(r=>{if(cancelled)return;setCurrent(r);if(r.state==='done'){setHistory(h=>[r,...h.filter(x=>x.id!==r.id)]);clearInterval(timer)}}).catch(e=>{if(!cancelled)setError(e.message)});
  },1000);return()=>{cancelled=true;clearInterval(timer)}},[current?.id,current?.state]);
  const change=(text:string)=>{setCode(text);codeRef.current=text;dirty.current=true;remember(text);setSaveStatus('本機已保存，等待同步')};
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 65536) {
      setError('檔案過大：上傳的程式碼不可超過 64 KB。');
      return;
    }
    try {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      if (bytes.includes(0)) {
        setError('檔案包含無效的二進位內容（NUL byte），請上傳純文字 Python 檔。');
        return;
      }
      const decoder = new TextDecoder('utf-8', { fatal: true });
      const text = decoder.decode(bytes);
      setError('');
      change(text);
      setSaveStatus(`已載入 ${file.name}，等待同步`);
    } catch {
      setError('檔案編碼不是有效的 UTF-8，請轉換為 UTF-8 後重新上傳。');
    }
  };
  const submit=async(mode:string)=>{
    if(!p)return;setBusy(true);setError('');const payload={version:p.version,mode,code:mode==='concept'?'':codeRef.current,answer:mode==='concept'?answer:''};const serialized=JSON.stringify(payload);
    if(request.current?.payload!==serialized)request.current={payload:serialized,id:crypto.randomUUID()};
    try{await save();const r=await apiRef.current(`/apcs/problems/${pid}/submissions`,{method:'POST',body:JSON.stringify({...payload,request_id:request.current.id})});setCurrent(r);setHistory(h=>[r,...h.filter(x=>x.id!==r.id)]);request.current=null}catch(e:any){setError(e.message)}finally{setBusy(false)}
  };
  if(!p)return <section className="apcs"><a href="#apcs">← 題庫</a><p role={error?'alert':'status'}>{error||'載入題目…'}</p></section>;
  const lv = inferLevel(p);
  const backHref = p.kind === 'concept' ? `#apcs?kind=concept&language=${encodeURIComponent(p.language || '其他')}` : '#apcs';
  return <section className="apcs"><a href={backHref} onClick={()=>{void save()}}>← {p.kind === 'concept' ? `返回 ${p.language || '其他'} 觀念題` : 'APCS 題庫'}</a><div className="apcs-heading"><div><p className="eyebrow">{p.kind === 'concept' ? '觀念（理論）' : `實作 · ${lv}`} · {p.exam} · {p.language}</p><h1>{p.title}</h1><p>{p.topic} · {p.judge_label}</p></div></div>
    {error&&<p role="alert" className="notice error">{error}</p>}
    <div className="apcs-workspace"><article className="apcs-statement"><Markdown text={p.body} plainCode={p.kind==='concept'}/>{p.kind==='coding'&&p.assets?.map(a=><Asset key={a.index} pid={pid} {...a} token={token}/>)}<details><summary>題目來源與核對狀態</summary><p>{p.content_status}</p>{p.sources.map(s=><p key={s.url}><a href={s.url} target="_blank" rel="noreferrer">{s.label}</a></p>)}</details></article>
    <aside className="apcs-editor">{p.kind==='coding'?<><div className="apcs-editor-title"><h2>Python 3</h2><span role="status">{saveStatus}</span></div><label htmlFor="apcs-code">你的程式</label><textarea id="apcs-code" spellCheck={false} value={code} onChange={e=>change(e.target.value)} onKeyDown={e=>{if(e.key==='Tab'){e.preventDefault();const t=e.currentTarget;const start=t.selectionStart;const end=t.selectionEnd;change(code.slice(0,start)+'    '+code.slice(end));requestAnimationFrame(()=>{t.selectionStart=t.selectionEnd=start+4})}}}/><input ref={uploadInputRef} type="file" accept=".py,.txt" hidden onChange={e=>void handleFileUpload(e)}/><div className="apcs-actions"><button type="button" onClick={()=>uploadInputRef.current?.click()}>上傳 .py 檔案</button><button onClick={()=>void save(true)}>儲存本機稿</button><button disabled={busy||!code.trim()||!p.samples?.length} onClick={()=>void submit('sample')}>範例試跑</button><button className="primary" disabled={busy||!code.trim()||!p.judge_ready} onClick={()=>void submit('judge')}>提交評測</button></div><p className="muted">{p.judge_ready?'以 Study 測資判分，不換算官方級分。':'測資尚待核對，目前提供範例試跑；通過範例不計整題完成。'}</p></>:<><h2>第 {p.title.match(/第 (\d+) 題/)?.[1] || p.number || ''} 題作答</h2><fieldset><legend>選擇答案</legend>{(p.choices?.length ? p.choices : (p.options||[]).map(o=>({label:o,value:o,text:''}))).map(ch=><label className={`apcs-option ${answer===ch.value?'selected':''}`} key={ch.value}><input type="radio" name="answer" checked={answer===ch.value} onChange={()=>setAnswer(ch.value)}/><span className="apcs-opt-badge">{ch.label}</span>{ch.text && ch.text!==ch.label ? <span className="apcs-opt-text">{ch.text}</span> : null}</label>)}</fieldset><button className="primary" disabled={!answer||busy} onClick={()=>void submit('concept')}>交卷並檢討</button></>}
      {current&&<Result s={current}/>}
      <details className="apcs-history"><summary>提交紀錄（{history.length}）</summary>{history.map(s=><button key={s.id} onClick={()=>apiRef.current('/apcs/submissions/'+s.id).then(setCurrent).catch(e=>setError(e.message))}>{new Date(s.created*1000).toLocaleString()} · {s.mode==='sample'?'範例':s.mode==='concept'?'觀念':'評測'} · {s.state==='done'?verdicts[s.result.verdict||'']:s.state==='running'?'評測中':'排隊中'}</button>)}</details>
      {current?.code&&<details><summary>查看這次提交的程式</summary><IdeCodeBlock code={current.code} language="python" filename="submission.py"/></details>}
      <button onClick={()=>apiRef.current(`/apcs/problems/${pid}/solution`).then(setSolution).catch(e=>setError(e.message))}>顯示參考解答</button>{solution&&<section className="apcs-solution"><h3>參考解答</h3>{solution.correct&&<p>正解：{solution.correct}</p>}<Markdown text={solution.solution||'本站尚未整理解析。'} plainCode={p.kind==='concept'}/>{solution.url&&<a href={solution.url} target="_blank" rel="noreferrer">查看來源解析 ↗</a>}</section>}
    </aside></div></section>;
}
