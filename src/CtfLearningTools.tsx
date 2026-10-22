import React, { useEffect, useRef, useState } from "react";
import type { Item } from "./Library";
type Api = (path: string, init?: RequestInit) => Promise<any>;
export function LearningTools({
  item,
  api,
  reload,
  onPractice,
}: {
  item: Item;
  api: Api;
  reload: () => Promise<void>;
  onPractice?: (i: Item) => void;
}) {
  const actionLock = useRef(false);
  const [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(""),
    [hints, setHints] = useState<Record<number, string>>({}),
    [runtime, setRuntime] = useState<any>(null),
    [events, setEvents] = useState<any[]>([]);
  async function action(fn: () => Promise<void>) {
    if (actionLock.current) return;
    actionLock.current = true;
    setBusy(true);
    setNotice("");
    try {
      await fn();
      await reload();
    } catch (e) {
      setNotice((e as Error).message);
    } finally {
      actionLock.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    if (item.mode === "service")
      api(`/ctf/${item.id}/runtime`)
        .then(setRuntime)
        .catch((e) => setNotice(e.message));
    if (item.learning?.hint_level)
      api(`/ctf/${item.id}/hints`)
        .then((r) => setHints(r.hints))
        .catch((e) => setNotice(e.message));
  }, [item.id]);
  return (
    <section className="library-panel" aria-label="練習工具">
      <h3>練習環境</h3>
      <details>
        <summary>先備練習與旗標格式</summary>
        <p>
          先備練習：{item.prerequisites?.join(", ") || "無"} · Flag：
          {item.expected_flag_format}
        </p>
      </details>
      <div className="library-filters">
        <button
          className="primary"
          disabled={busy || item.readiness !== "ready"}
          onClick={() =>
            action(async () => {
              setRuntime(
                await api(`/ctf/${item.id}/start`, { method: "POST" }),
              );
              setNotice(
                item.mode === "offline"
                  ? "附件可在題目區下載；已記錄開始練習。"
                  : "沙盒已啟動。",
              );
            })
          }
        >
          {busy ? "處理中…" : "開始練習"}
        </button>
        {item.mode === "service" && (
          <>
            <button
              disabled={busy}
              onClick={() =>
                action(async () =>
                  setRuntime(
                    await api(`/ctf/${item.id}/reset`, { method: "POST" }),
                  ),
                )
              }
            >
              重設沙盒
            </button>
            <button
              disabled={busy}
              onClick={() =>
                action(async () =>
                  setRuntime(
                    await api(`/ctf/${item.id}/stop`, { method: "POST" }),
                  ),
                )
              }
            >
              停止沙盒
            </button>
            <button
              disabled={busy}
              onClick={() =>
                action(async () =>
                  setRuntime(await api(`/ctf/${item.id}/runtime`)),
                )
              }
            >
              檢查狀態
            </button>
          </>
        )}
      </div>
      {runtime?.running && (
        <div>
          <p>
            環境狀態：{runtime.healthy ? "正常" : "無法連線"} ·{" "}
            <a
              href={runtime.url.startsWith("http") ? runtime.url : undefined}
              target="_blank"
              rel="noreferrer"
            >
              {runtime.url}
            </a>
          </p>
          <p>{runtime.connection_note}</p>
          <pre>
            ssh -N -L {runtime.port}:127.0.0.1:{runtime.port} &lt;你的 SSH
            主機別名&gt;
          </pre>
          {Object.entries(runtime.ports || {})
            .filter(([name]) => name !== "challenge")
            .map(([name, port]) => (
              <p key={name}>
                {name}: http://127.0.0.1:{String(port)}（遠端亦需轉發此埠）
              </p>
            ))}
        </div>
      )}
      <details>
        <summary>提示與協助紀錄</summary>
        <p>
          協助紀錄：
          {item.learning?.help_used === "solution viewed"
            ? "已看解答"
            : item.learning?.hint_level
              ? `提示 ${item.learning.hint_level}`
              : "未使用提示"}
        </p>
        <div className="library-filters">
          {[1, 2, 3].map((n) => (
            <button
              key={n}
              disabled={busy || Boolean(hints[n])}
              onClick={() =>
                action(async () => {
                  const r = await api(`/ctf/${item.id}/hints/${n}`, {
                    method: "POST",
                  });
                  setHints((h) => ({ ...h, [n]: r.hint }));
                })
              }
            >
              提示 {n}
            </button>
          ))}
        </div>
        {Object.entries(hints).map(([n, h]) => (
          <p key={n}>
            <strong>提示 {n}</strong> {h}
          </p>
        ))}
      </details>
      {onPractice && item.learning?.status === "revealed" && (
        <button
          disabled={busy}
          onClick={() =>
            action(async () =>
              onPractice(
                await api(`/ctf/${item.id}/reinforcement`, { method: "POST" }),
              ),
            )
          }
        >
          開始同概念補強題 →
        </button>
      )}
      <details>
        <summary>學習紀錄</summary>
        <button
          disabled={busy}
          onClick={() =>
            action(async () => {
              const r = await api(`/ctf/${item.id}/records`);
              setEvents(r.events);
            })
          }
        >
          查看學習紀錄
        </button>
        {events.length > 0 && (
          <ol>
            {events.map((e) => (
              <li key={e.id}>
                {e.event} · {new Date(e.created * 1000).toLocaleString()}
              </li>
            ))}
          </ol>
        )}
      </details>
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
