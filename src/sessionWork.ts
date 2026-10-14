import {useEffect, useRef, useState} from 'react';

export type SessionWork = {answer: string | string[]; note: string; confidence: string; elapsed: number; revision: number};
type Api = (path: string, init?: RequestInit) => Promise<any>;
type Source = {id: string; questions: {id: string; kind: string}[]; drafts: Record<string, SessionWork>; attempts: {question_id: string}[]};
export const hasAnswer = (work?: {answer: string | string[]}) => !!work && (Array.isArray(work.answer) ? work.answer.length > 0 : !!work.answer.trim());

// One owner per session: switching question components cannot race their saves.
export function useSessionWork(uid: string, sid: string, api: Api) {
  const works = useRef<Record<string, SessionWork>>({});
  const queues = useRef<Record<string, Promise<void>>>({});
  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  const deadlines = useRef<Record<string, number>>({});
  const stopped = useRef(false);
  const alive = useRef(true);
  const [version, redraw] = useState(0);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const key = (qid: string) => `study_draft:${uid}:${sid}:${qid}`;
  const report = (qid: string, message: string) => { if (alive.current) setErrors(e => ({...e, [qid]: message})); };
  const persist = (qid: string) => {
    try { localStorage.setItem(key(qid), JSON.stringify(works.current[qid])); }
    catch { report('storage', '本機儲存空間不足，請保持頁面開啟並完成交卷。'); }
  };
  const save = (qid: string) => {
    const snapshot = {...works.current[qid]};
    queues.current[qid] = (queues.current[qid] || Promise.resolve()).then(async () => {
      try {
        const result = await api(`/sessions/${sid}/drafts/${qid}`, {method: 'PUT', body: JSON.stringify({...snapshot, revision: works.current[qid].revision})});
        works.current[qid].revision = result.revision;
        persist(qid);
        report(qid, '');
      } catch (error) { report(qid, `答案尚未同步：${(error as Error).message}`); }
    });
    return queues.current[qid];
  };
  const initialize = (source: Source) => {
    works.current = {};
    for (const q of source.questions) {
      if (source.attempts.some(a => a.question_id === q.id)) continue;
      const server = source.drafts[q.id];
      let local: SessionWork | undefined;
      try { local = JSON.parse(localStorage.getItem(key(q.id)) || 'null') || undefined; } catch {}
      if (local && (!Array.isArray(local.answer) && typeof local.answer !== 'string')) local = undefined;
      works.current[q.id] = (local && (!server || local.revision >= server.revision) ? local : server) || {answer: q.kind === 'written' ? '' : [], note: '', confidence: '', elapsed: 0, revision: 0};
    }
    redraw(v => v + 1);
  };
  const change = (qid: string, partial: Partial<SessionWork>) => {
    if (stopped.current) return;
    works.current[qid] = {...works.current[qid], ...partial};
    persist(qid);
    redraw(v => v + 1);
    // Promote a timer-only save when an answer changes; never postpone a
    // pending save for later edits or elapsed ticks.
    const delay = Object.keys(partial).length === 1 && 'elapsed' in partial ? 15000 : 650;
    const deadline = Date.now() + delay;
    if (!timers.current[qid] || deadline < deadlines.current[qid]) {
      clearTimeout(timers.current[qid]);
      deadlines.current[qid] = deadline;
      timers.current[qid] = setTimeout(() => {
        delete timers.current[qid];
        delete deadlines.current[qid];
        void save(qid);
      }, delay);
    }
  };
  const freeze = async () => {
    stopped.current = true;
    for (const [qid, timer] of Object.entries(timers.current)) {
      clearTimeout(timer);
      delete timers.current[qid];
      void save(qid);
    }
    await Promise.all(Object.values(queues.current));
    return structuredClone(works.current);
  };
  const clear = (source: Source) => {
    stopped.current = true;
    for (const timer of Object.values(timers.current)) clearTimeout(timer);
    for (const q of source.questions) { try { localStorage.removeItem(key(q.id)); } catch {} }
  };
  useEffect(() => {
    alive.current = true;
    const online = () => { if (!stopped.current) for (const qid of Object.keys(works.current)) void save(qid); };
    window.addEventListener('online', online);
    return () => {
      alive.current = false;
      window.removeEventListener('online', online);
      for (const [qid, timer] of Object.entries(timers.current)) {
        clearTimeout(timer);
        if (!stopped.current) void save(qid);
      }
    };
  }, []);
  return {works: works.current, version, initialize, change, freeze, clear, errors: Object.values(errors).filter(Boolean), resume: () => {stopped.current = false;}};
}
