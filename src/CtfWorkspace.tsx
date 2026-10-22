import React, { useEffect, useRef, useState } from "react";
import type { Item } from "./Library";
import { useLibraryDraft } from "./libraryDraft";
import { LearningTools } from "./CtfLearningTools";
import "./ctf.css";
type Api = (path: string, init?: RequestInit) => Promise<any>;
export const learningLabels: Record<string, string> = {
  unsolved: "○ 尚未開始",
  in_progress: "◐ 練習中",
  solved: "✓ 已解出",
  assisted: "△ 已使用提示",
  revealed: "! 已看解答",
  mastered: "★ 已精熟",
};
export function CtfWorkspace({
  item,
  api,
  token,
  close,
  onUpdate,
  onPractice,
  registerLeave,
}: {
  item: Item;
  api: Api;
  token: string;
  close: () => void;
  onUpdate: () => Promise<void>;
  onPractice?: (item: Item) => void;
  registerLeave?: (guard: () => boolean) => void;
}) {
  const draft = useLibraryDraft(token, item.id, {
    note: item.progress?.note || "",
    minutes: item.progress?.minutes || 0,
    status: item.progress?.status || "working",
  });
  const [flag, setFlag] = useState(""),
    [flagMessage, setFlagMessage] = useState(""),
    [savedMessage, setSavedMessage] = useState(""),
    [downloadError, setDownloadError] = useState(""),
    [solution, setSolution] = useState(""),
    [solutionError, setSolutionError] = useState(""),
    [refreshError, setRefreshError] = useState(""),
    [notesOpen, setNotesOpen] = useState(draft.dirty),
    [busy, setBusy] = useState<Record<string, boolean>>({}),
    [solved, setSolved] = useState(false);
  const locks = useRef(new Set<string>()),
    flagInput = useRef<HTMLInputElement>(null);
  const canLeave = () =>
    !draft.storageError ||
    !draft.dirty ||
    window.confirm("本機草稿未能儲存，確定離開？");
  useEffect(() => {
    registerLeave?.(canLeave);
    return () => registerLeave?.(() => true);
  }, [draft.storageError, draft.dirty]);
  useEffect(() => {
    if (draft.storageError) setNotesOpen(true);
  }, [draft.storageError]);
  async function refresh() {
    try {
      await onUpdate();
      setRefreshError("");
    } catch {
      setRefreshError("操作已完成，但進度更新失敗。請重試更新。");
    }
  }
  async function run(
    key: string,
    action: () => Promise<void>,
    error: (s: string) => void,
  ) {
    if (locks.current.has(key)) return;
    locks.current.add(key);
    setBusy((v) => ({ ...v, [key]: true }));
    error("");
    try {
      await action();
    } catch (e) {
      error((e as Error).message);
    } finally {
      locks.current.delete(key);
      setBusy((v) => ({ ...v, [key]: false }));
    }
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!flag.trim() || !item.can_grade || item.readiness === "blocked") return;
    await run(
      "flag",
      async () => {
        const r = await api(`/library/${item.id}/flag`, {
          method: "POST",
          body: JSON.stringify({ flag }),
        });
        setFlagMessage(
          r.correct ? "旗標正確，已記錄解出！" : "旗標不正確，請再檢查",
        );
        if (r.correct) {
          setSolved(true);
          draft.update({ status: "done" });
        }
        await refresh();
      },
      setFlagMessage,
    );
  }
  async function download(index: number, name: string) {
    await run(
      "file-" + index,
      async () => {
        const r = await fetch(`/study/api/library/${item.id}/files/${index}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!r.ok) throw new Error("下載失敗，請重試。");
        const url = URL.createObjectURL(await r.blob());
        const a = document.createElement("a");
        a.href = url;
        a.download = name;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 10000);
      },
      setDownloadError,
    );
  }
  function reveal() {
    if (solution) return;
    void run(
      "solution",
      async () => {
        const r = await api(`/library/${item.id}/solution`, { method: "POST" });
        setSolution(r.solution);
        await refresh();
      },
      setSolutionError,
    );
  }
  return (
    <div className="ctf-workspace">
      <header className="ctf-heading">
        <div>
          <button onClick={() => canLeave() && close()}>← 返回清單</button>
          <h2>{item.title}</h2>
          <div className="ctf-tags">
            <span>{learningLabels[item.learning?.status || "unsolved"]}</span>
            {(solved || item.learning?.completed) && (
              <span>已通過旗標驗證</span>
            )}
            {item.difficulty && (
              <span title={item.difficulty.explanation}>
                {item.difficulty.label}
              </span>
            )}
            <span>{item.readiness_label}</span>
          </div>
        </div>
        <button
          onClick={() => {
            flagInput.current?.scrollIntoView({ block: "center" });
            flagInput.current?.focus({ preventScroll: true });
          }}
        >
          前往提交 Flag ↓
        </button>
      </header>
      {refreshError && (
        <p role="alert">
          {refreshError}{" "}
          <button
            disabled={busy.refresh}
            onClick={() => run("refresh", refresh, setRefreshError)}
          >
            重試更新
          </button>
        </p>
      )}
      <div className="ctf-grid">
        <section className="library-panel ctf-question" aria-label="題目與附件">
          <h3>題目</h3>
          {item.learning_objective && (
            <p className="ctf-objective">{item.learning_objective}</p>
          )}
          {item.material_note && <p>{item.material_note}</p>}
          {Boolean(item.blockers?.length) && (
            <div role="note">
              <strong>目前無法完整作答</strong>
              <ul>
                {item.blockers!.map((b) => (
                  <li key={b}>{b}</li>
                ))}
              </ul>
            </div>
          )}
          <pre className="library-text">{item.description}</pre>
          <h3>題目附件</h3>
          <div className="library-files">
            {item.assets.length ? (
              item.assets.map((a) => (
                <button
                  key={a.index}
                  disabled={busy["file-" + a.index]}
                  onClick={() => download(a.index, a.name)}
                >
                  下載 {a.name}
                  {a.visibility === "owner" ? " （私人）" : ""}
                </button>
              ))
            ) : (
              <p>這題沒有附件。</p>
            )}
          </div>
          {downloadError && <p role="alert">{downloadError}</p>}
          <details>
            <summary>來源與驗證資訊</summary>
            {item.source_url && (
              <a href={item.source_url} target="_blank" rel="noreferrer">
                原始來源 ↗
              </a>
            )}
            <p>{item.rights}</p>
            <p>{item.verification}</p>
          </details>
        </section>
        <section className="library-panel ctf-answer" aria-label="提交旗標">
          <h3>提交 Flag</h3>
          <form onSubmit={submit}>
            <label htmlFor="ctf-flag">Flag</label>
            <input
              id="ctf-flag"
              ref={flagInput}
              value={flag}
              onChange={(e) => setFlag(e.target.value)}
              placeholder={item.expected_flag_format || "flag{…}"}
              autoComplete="off"
              spellCheck={false}
              autoCapitalize="none"
              aria-describedby="ctf-flag-result"
            />
            <button
              className="primary"
              disabled={
                busy.flag ||
                !flag.trim() ||
                !item.can_grade ||
                item.readiness === "blocked"
              }
            >
              {busy.flag ? "驗證中…" : "驗證旗標"}
            </button>
            <p id="ctf-flag-result" role="status">
              {flagMessage}
            </p>
          </form>
          {!item.can_grade && <p>上游沒有可靠參考旗標，這題採筆記自評。</p>}
          {item.readiness === "blocked" && (
            <p>題目尚未就緒，暫時無法驗證旗標。</p>
          )}
        </section>
        <div className="ctf-tools">
          {item.learning_objective && (
            <LearningTools
              item={item}
              api={api}
              reload={refresh}
              onPractice={
                onPractice
                  ? (i) => {
                      if (canLeave()) onPractice(i);
                    }
                  : undefined
              }
            />
          )}{" "}
          {item.sandbox_guide && (
            <details className="library-panel">
              <summary>隔離環境使用方式</summary>
              <pre className="library-text">{item.sandbox_guide}</pre>
            </details>
          )}
          <details
            className="library-panel"
            onToggle={(e) => {
              if (e.currentTarget.open) reveal();
            }}
          >
            <summary>揭露解答（會記錄為已看解答）</summary>
            {solutionError ? (
              <p role="alert">
                {solutionError}{" "}
                <button disabled={busy.solution} onClick={reveal}>
                  重試讀取解答
                </button>
              </p>
            ) : (
              <pre className="library-text">{solution || "讀取中…"}</pre>
            )}
          </details>
        </div>
        <details
          className="library-panel ctf-notes"
          open={notesOpen}
          onToggle={(e) => setNotesOpen(e.currentTarget.open)}
        >
          <summary>練習筆記 · {draft.dirty ? "未保存" : "已保存"}</summary>
          {draft.restored && <p role="status">已還原未保存的練習草稿。</p>}
          {draft.storageError && <p role="alert">{draft.storageError}</p>}
          <label htmlFor="ctf-note">練習筆記</label>
          <textarea
            id="ctf-note"
            rows={8}
            maxLength={20000}
            value={draft.state.note}
            onChange={(e) => draft.update({ note: e.target.value })}
          />
          <div className="library-filters">
            <label>
              花費分鐘{" "}
              <input
                type="number"
                min={0}
                max={100000}
                step={1}
                value={draft.state.minutes}
                onChange={(e) =>
                  draft.update({ minutes: Number(e.target.value) })
                }
              />
            </label>
            <select
              aria-label="練習狀態"
              value={draft.state.status}
              onChange={(e) => draft.update({ status: e.target.value })}
            >
              <option value="working">練習中</option>
              <option value="done">自評完成</option>
              <option value="new">尚未開始</option>
            </select>
            <button
              className="primary"
              disabled={
                busy.save ||
                !Number.isInteger(draft.state.minutes) ||
                draft.state.minutes < 0 ||
                draft.state.minutes > 100000
              }
              onClick={() =>
                run(
                  "save",
                  async () => {
                    const snapshot = { ...draft.state };
                    await api(`/library/${item.id}/progress`, {
                      method: "PUT",
                      body: JSON.stringify(snapshot),
                    });
                    draft.markSaved(snapshot);
                    setSavedMessage("筆記已儲存");
                    await refresh();
                  },
                  setSavedMessage,
                )
              }
            >
              {busy.save ? "保存中…" : "保存進度"}
            </button>
          </div>
          <p role="status">{savedMessage}</p>
        </details>
      </div>
      {item.learning_card && (
        <section className="library-panel" aria-label="學習卡">
          <h3>學習卡</h3>
          {Object.entries(item.learning_card).map(([title, body]) => (
            <p key={title}>
              <strong>{title}</strong>
              <br />
              {body}
            </p>
          ))}
        </section>
      )}
    </div>
  );
}
