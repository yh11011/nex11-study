import React, { useEffect, useMemo, useRef, useState } from "react";
import Markdown from "react-markdown";
import "./notes.css";
type Api = (p: string, i?: RequestInit) => Promise<any>;
type Link = {
  target: string;
  name: string | null;
  id: string | null;
  status: string;
  anchor: string;
};
type Note = {
  name: string;
  title?: string;
  content: string;
  sha: string | null;
  id?: string | null;
  categories?: string[];
  tags?: string[];
  links?: Link[];
  backlinks?: { name: string; title: string }[];
  updated?: string;
  error?: string;
  match?: boolean;
};
type Mention = { name: string; title: string; sha: string; text: string; before: string; after: string; start: number; end: number };
type RevealMention = Mention & { request: number; target: Note };
type Index = {
  head: string;
  files: Note[];
  warning?: string;
  stale?: boolean;
  indexing?: boolean;
};
const trash = (n: Note) => n.name.startsWith("Study-Trash/");
const label = (n: Note) =>
  n.title || n.name.replace(/\.md$/, "").split("/").pop() || n.name;
const identity = (n: Note) => (n.id && !n.error ? n.id : n.name);
const enc = encodeURIComponent;
function body(text: string) {
  return text.replace(/^---\r?\n[\s\S]*?\r?\n(?:---|\.\.\.)(?:\r?\n|$)/, "");
}
function slug(text: string) {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s_-]/gu, "")
    .trim()
    .replace(/\s+/g, "-");
}
function anchorJump(anchor: string) {
  requestAnimationFrame(() =>
    document
      .getElementById(slug(anchor))
      ?.scrollIntoView({ behavior: "smooth" }),
  );
}
function decode(value: string) {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}
function findTarget(target: string, source: Note, files: Note[]) {
  const raw = decode(target).split("|")[0].split("#")[0];
  if (raw.startsWith("id:")) {
    const matches = files.filter((f) => f.id === raw.slice(3));
    return matches.length === 1 ? matches[0] : undefined;
  }
  if (!raw) return source;
  const clean = raw.replace(/\.md$/, "");
  const parts = source.name.split("/").slice(0, -1).concat(clean.split("/"));
  const normalized: string[] = [];
  parts.forEach((p) => {
    if (p === "..") normalized.pop();
    else if (p && p !== ".") normalized.push(p);
  });
  const exact =
    files.find((f) => f.name.replace(/\.md$/, "") === normalized.join("/")) ||
    files.find((f) => f.name.replace(/\.md$/, "") === clean.replace(/^\//, ""));
  if (exact) return exact;
  const matches = files.filter(
    (f) => f.name.split("/").pop()?.replace(/\.md$/, "") === clean,
  );
  return matches.length === 1 ? matches[0] : undefined;
}
function wikiMarkdown(text: string) {
  let fence: { char: string; length: number } | null = null;
  return body(text)
    .split(/(?<=\n)/)
    .map((line) => {
      const marker = line.trimEnd().match(/^ {0,3}(`{3,}|~{3,})(.*)$/);
      if (fence) {
        if (
          marker &&
          marker[1][0] === fence.char &&
          marker[1].length >= fence.length &&
          !marker[2].trim()
        )
          fence = null;
        return line;
      }
      if (marker) {
        fence = { char: marker[1][0], length: marker[1].length };
        return line;
      }
      return line
        .split(/(`+[^\n]*?`+)/g)
        .map((part, i) =>
          i % 2
            ? part
            : part.replace(
                /(!?)\[\[([^\]\n]+)\]\]/g,
                (_m, image, target: string) => {
                  const [dest, title] = target.split("|");
                  return image
                    ? `[附件：${title || dest}](#attachment)`
                    : `[${(title || dest).replace(/[\[\]]/g, "")}](#vault:${enc(dest)})`;
                },
              ),
        )
        .join("");
    })
    .join("");
}

function Reader({
  note,
  files,
  open,
  text,
}: {
  note: Note;
  files: Note[];
  open: (n: Note) => void;
  text?: string;
}) {
  function heading(props: any) {
    const { children, node, ...rest } = props;
    const plain = (n: any): string =>
      n.value || n.children?.map(plain).join("") || "";
    const title = plain(node);
    return React.createElement(
      "h" + node.tagName.slice(1),
      { ...rest, id: slug(title) },
      children,
    );
  }
  return (
    <div className="vault-markdown">
      <Markdown
        skipHtml
        components={{
          h1: heading,
          h2: heading,
          h3: heading,
          h4: heading,
          h5: heading,
          h6: heading,
          img: ({ alt }) => <span className="vault-muted">[附件：{alt}]</span>,
          a: ({ href, children }) => {
            const target = href?.startsWith("#vault:")
              ? decode(href.slice(7))
              : href || "";
            const dest = findTarget(target, note, files);
            const internal =
              href?.startsWith("#vault:") ||
              (!/^(?:[a-z]+:|\/\/)/i.test(target) &&
                /\.md(?:#|$)|^#/.test(target));
            if (internal && dest)
              return (
                <a
                  href={"#vault:" + enc(target)}
                  onClick={(e) => {
                    e.preventDefault();
                    open(dest);
                    anchorJump(target.split("#")[1] || "");
                  }}
                >
                  {children}
                </a>
              );
            if (internal)
              return (
                <span className="vault-unresolved" title="連結尚未解析">
                  {children}
                </span>
              );
            if (!/^https?:\/\//i.test(target))
              return (
                <span className="vault-muted">{children}（附件連結）</span>
              );
            return (
              <a href={target} target="_blank" rel="noreferrer">
                {children}
              </a>
            );
          },
        }}
      >
        {wikiMarkdown(text ?? note.content)}
      </Markdown>
    </div>
  );
}

export function Notes({
  api,
  uid,
  editor = false,
}: {
  api: Api;
  uid: string;
  editor?: boolean;
}) {
  const [index, setIndex] = useState<Index>({ head: "", files: [] }),
    [selected, setSelected] = useState<string>(""),
    [tabs, setTabs] = useState<Note[]>([]),
    [query, setQuery] = useState(""),
    [folder, setFolder] = useState(""),
    [tag, setTag] = useState(""),
    [category, setCategory] = useState(""),
    [view, setView] = useState(editor ? "files" : "dashboard"),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [preview, setPreview] = useState<any>(null),
    [message, setMessage] = useState(""),
    [categoryText, setCategoryText] = useState(""),
    [newName, setNewName] = useState(""),
    [destination, setDestination] = useState(""),
    [operation, setOperation] = useState(""),
    [panel, setPanel] = useState("note"),
    [migrationBusy, setMigrationBusy] = useState(false),
    [shown, setShown] = useState(50),
    [previewPage, setPreviewPage] = useState(0);
  const files = index.files.filter((n) => !trash(n));
  const allFolders = [
    ...new Set(
      files
        .map((n) => n.name.split("/").slice(0, -1).join("/"))
        .filter(Boolean),
    ),
  ].sort();
  const allTags = [...new Set(files.flatMap((n) => n.tags || []))].sort();
  const allCategories = [
    ...new Set(files.flatMap((n) => n.categories || [])),
  ].sort();
  const selectedNote =
    tabs.find((n) => identity(n) === selected) ||
    files.find((n) => identity(n) === selected);
  const [switcher, setSwitcher] = useState(false);
  const [switchQuery, setSwitchQuery] = useState("");
  const [switchIndex, setSwitchIndex] = useState(0);
  const switchResults = files.filter(n => !trash(n) && !n.error &&
    (label(n) + " " + n.name).toLocaleLowerCase().includes(switchQuery.toLocaleLowerCase())).slice(0, 30);
  const related = useMemo(() => {
    if (!selectedNote) return [];
    const current = files.find(n => n.name === selectedNote.name) || selectedNote;
    const linked = new Set([current.name, ...(current.links || []).flatMap(l => l.name ? [l.name] : []),
      ...(current.backlinks || []).map(l => l.name)]);
    const neighbors = new Set((current.links || []).flatMap(l => l.name ? [l.name] : []));
    return files.filter(n => !trash(n) && !n.error && !linked.has(n.name)).map(n => {
      const reasons = [
        ...(n.tags || []).filter(t => current.tags?.includes(t)).map(t => "標籤 #" + t),
        ...(n.categories || []).filter(c => current.categories?.includes(c)).map(c => "分類「" + c + "」"),
        ...Array.from(new Set((n.links || []).flatMap(l => l.name && neighbors.has(l.name) ? [l.name] : [])))
          .map(name => "共同連結「" + label(files.find(f => f.name === name) || { name } as Note) + "」"),
      ];
      return { note: n, reasons };
    }).filter(r => r.reasons.length).sort((a, b) => b.reasons.length - a.reasons.length || a.note.name.localeCompare(b.note.name)).slice(0, 10);
  }, [files, selectedNote]);
  const [mentions, setMentions] = useState<{ mentions: Mention[]; total: number; stale?: boolean } | null>(null);
  const [mentionError, setMentionError] = useState("");
  const [revealMention, setRevealMention] = useState<RevealMention | null>(null);
  useEffect(() => {
    let active = true;
    setMentions(null); setMentionError("");
    if (selectedNote && selectedNote.sha !== null) {
      api("/notes/mentions?path=" + enc(selectedNote.name)).then(result => {
        if (active) setMentions(result);
      }).catch(e => { if (active) setMentionError((e as Error).message); });
    }
    return () => { active = false; };
  }, [selectedNote?.name, selectedNote?.sha, index.head]);
  const switchTrigger = useRef<HTMLButtonElement>(null);
  const switchOrigin = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (switcher) document.getElementById(`note-switch-${switchIndex}`)?.scrollIntoView({ block: "nearest" });
  }, [switcher, switchIndex]);
  function closeSwitcher() {
    setSwitcher(false);
    requestAnimationFrame(() => (switchOrigin.current || switchTrigger.current)?.focus());
  }
  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "o") {
        e.preventDefault();
        switchOrigin.current = document.activeElement as HTMLElement;
        setSwitchQuery(""); setSwitchIndex(0); setSwitcher(true);
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  async function load(refresh = false) {
    try {
      let data: Index = await api(
        "/notes/index?q=" + enc(query) + (refresh ? "&refresh=true" : ""),
      );
      if (refresh) {
        while (data.indexing) {
          await new Promise((resolve) => setTimeout(resolve, 500));
          data = await api("/notes/index?q=" + enc(query));
        }
      }
      setIndex(data);
      setLoading(!!data.indexing && !data.files.length);
      setError("");
      return data;
    } catch (e) {
      setError((e as Error).message);
      setLoading(false);
    }
  }
  useEffect(() => {
    load();
  }, [uid]);
  useEffect(() => {
    const timer = setTimeout(() => load(), 250);
    const poll = setInterval(() => load(), 15000);
    return () => {
      clearTimeout(timer);
      clearInterval(poll);
    };
  }, [uid, query]);
  useEffect(() => {
    const n = files.find((n) => identity(n) === selected);
    if (n && !editor) setCategoryText((n.categories || []).join(", "));
  }, [selected, index.head]);
  useEffect(() => {
    if (!index.files.length || selected) return;
    const p = new URLSearchParams(location.search).get("note");
    const n = files.find((n) => identity(n) === p || n.name === p);
    if (n) open(n);
  }, [index.head]);
  async function open(note: Note) {
    try {
      const n =
        note.sha === null ? note : await api("/notes/" + enc(note.name));
      setTabs((old) =>
        old.some((t) => identity(t) === identity(n)) ? old : old.concat(n),
      );
      setSelected(identity(n));
      setCategoryText((n.categories || []).join(", "));
      setPanel("note");
      setView("files");
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  async function migrationResult(job: string) {
    setMigrationBusy(true);
    localStorage.setItem("study-migration-job:" + uid, job);
    try {
      for (;;) {
        const status = await api("/notes/migration/status?job=" + enc(job));
        if (status.state === "failed") throw new Error(status.error);
        if (status.state === "done") {
          const r = status.result;
          setMessage(
            `已更新 ${r.changed} 篇；原版本 ${r.before || ""}；新版本 ${r.commit}`,
          );
          localStorage.removeItem("study-migration-job:" + uid);
          setPreview(null);
          setTabs([]);
          setSelected("");
          await load(true);
          return;
        }
        setMessage("正在整批遷移，關閉頁面後可返回查看結果…");
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
    } finally {
      setMigrationBusy(false);
    }
  }
  useEffect(() => {
    const job = localStorage.getItem("study-migration-job:" + uid);
    if (job)
      migrationResult(job).catch((e) => {
        setError(e.message);
        localStorage.removeItem("study-migration-job:" + uid);
      });
  }, [uid]);
  async function act(work: () => Promise<void>) {
    try {
      await work();
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const filtered = files.filter(
    (n) =>
      (!folder || n.name.startsWith(folder + "/")) &&
      (!tag || n.tags?.includes(tag)) &&
      (!category || n.categories?.includes(category)) &&
      (!query || n.match !== false),
  );
  const connected = new Set(
    files.flatMap((n) =>
      (n.links || []).flatMap((l) => (l.name ? [n.name, l.name] : [])),
    ),
  );
  const orphans = files.filter((n) => !connected.has(n.name));
  const uncategorized = files.filter((n) => !n.categories?.length);
  const unresolved = files.filter((n) =>
    n.links?.some((l) => l.status !== "resolved"),
  );
  const recent = [...files]
    .sort(
      (a, b) =>
        (Date.parse(b.updated || "") || 0) - (Date.parse(a.updated || "") || 0),
    )
    .slice(0, 15);
  async function saveCategories() {
    if (!selectedNote?.sha) return;
    await act(async () => {
      if (
        localStorage.getItem("study-note:" + uid + ":" + identity(selectedNote))
      )
        throw new Error("請先同步編輯草稿，再整理分類");
      await api("/notes/categories/" + enc(selectedNote.name), {
        method: "PUT",
        body: JSON.stringify({
          sha: selectedNote.sha,
          values: categoryText
            .split(/[,，]/)
            .map((s) => s.trim())
            .filter(Boolean),
        }),
      });
      const data = await load(true);
      const n = data?.files.find((n) => n.name === selectedNote.name);
      if (n) {
        const full = await api("/notes/" + enc(n.name));
        setTabs((old) => old.map((t) => (t.name === n.name ? full : t)));
        setSelected(identity(full));
      }
      setMessage("分類已儲存");
    });
  }
  async function fileOperation(action: string, path: string, dest = "") {
    await act(async () => {
      const n = files.find((n) => n.name === path);
      if (n && localStorage.getItem("study-note:" + uid + ":" + identity(n)))
        throw new Error("請先同步草稿，再操作檔案");
      const r = await api("/notes/operation", {
        method: "POST",
        body: JSON.stringify({
          action,
          path,
          destination: dest,
          head: index.head,
        }),
      });
      setTabs((old) => old.filter((n) => n.name !== path));
      setSelected("");
      setOperation("");
      setDestination("");
      const data = await load(true);
      if (action !== "delete") {
        const n = data?.files.find((n) => n.name === r.name);
        if (n) await open(n);
      }
      setMessage(
        action === "delete" ? "已移至垃圾桶，可於垃圾桶恢復" : "檔案操作已完成",
      );
    });
  }
  function create() {
    let name = newName.trim();
    if (!name) return;
    if (!name.endsWith(".md")) name += ".md";
    const existing = files.find((n) => n.name === name);
    if (existing) {
      open(existing);
      return;
    }
    const id = crypto.randomUUID();
    open({
      name,
      id,
      sha: null,
      title: name.split("/").pop()?.replace(/\.md$/, ""),
      content: `---\nstudy_id: ${id}\n---\n# ${name.split("/").pop()?.replace(/\.md$/, "")}\n\n`,
    });
    setNewName("");
  }
  const list = (rows: Note[]) =>
    rows.length ? (
      <div className="vault-note-list">
        {rows.slice(0, shown).map((n) => (
          <button
            key={n.name}
            className={selected === identity(n) ? "active" : ""}
            onClick={() => open(n)}
            title={n.name}
          >
            <strong>{label(n)}</strong>
            <small>{n.name}</small>
            <span>
              {(n.tags || [])
                .slice(0, 3)
                .map((t) => "#" + t)
                .join(" ")}
            </span>
          </button>
        ))}
        {rows.length > shown && (
          <button onClick={() => setShown(shown + 50)}>
            顯示更多（剩餘 {rows.length - shown} 篇）
          </button>
        )}
      </div>
    ) : (
      <p className="vault-muted">沒有符合條件的筆記。</p>
    );
  return (
    <div className={"vault " + (editor ? "vault-editor" : "vault-viewer")}>
      {switcher && <div className="vault-switch-backdrop" onClick={closeSwitcher}>
        <div className="vault-switch" role="dialog" aria-modal="true" aria-label="快速切換筆記" onClick={e => e.stopPropagation()}
          onKeyDown={e => {
            if (e.key === "Escape") { e.preventDefault(); closeSwitcher(); }
            if (e.key === "Tab") { e.preventDefault(); }
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault(); setSwitchIndex(i => Math.max(0, Math.min(switchResults.length - 1, i + (e.key === "ArrowDown" ? 1 : -1))));
            }
            if (e.key === "Enter" && switchResults[switchIndex]) {
              e.preventDefault(); open(switchResults[switchIndex]); closeSwitcher();
            }
          }}>
          <input autoFocus aria-label="快速尋找筆記" role="combobox" aria-expanded="true" aria-controls="note-switch-results"
            aria-activedescendant={switchResults[switchIndex] ? `note-switch-${switchIndex}` : undefined}
            placeholder="輸入標題或路徑…" value={switchQuery} onChange={e => { setSwitchQuery(e.target.value); setSwitchIndex(0); }} />
          <div role="listbox" id="note-switch-results">
            {switchResults.map((n, i) => <div role="option" id={`note-switch-${i}`} aria-selected={i === switchIndex}
              key={identity(n)} onMouseEnter={() => setSwitchIndex(i)} onClick={() => { open(n); closeSwitcher(); }}>
              <strong>{label(n)}</strong><small>{n.name}</small>
            </div>)}
          </div>
          {!switchResults.length && <p>沒有符合的筆記</p>}
          <small>↑ ↓ 選擇 · Enter 開啟 · Esc 關閉</small>
        </div>
      </div>}
      <header className="vault-header">
        <div>
          <small>MARKDOWN VAULT</small>
          <h1>{editor ? "筆記工作區" : "知識庫"}</h1>
          <button ref={switchTrigger} onClick={() => { switchOrigin.current = switchTrigger.current; setSwitchQuery(""); setSwitchIndex(0); setSwitcher(true); }}>快速切換筆記 · Ctrl/⌘ O</button>
        </div>
        <div className="vault-actions">
          <a
            className="vault-button"
            href={
              editor
                ? "/study/#notes"
                : "/study/editor/" +
                  (selectedNote ? "?note=" + enc(identity(selectedNote)) : "")
            }
          >
            {editor ? "返回知識檢視" : "開啟編輯工作區 ↗"}
          </a>
          <button onClick={() => load(true)}>重新同步</button>
        </div>
      </header>
      {error && (
        <p role="alert" className="vault-alert">
          {error}
        </p>
      )}
      {index.indexing && (
        <p role="status" className="vault-muted">
          正在更新 Vault 索引…
        </p>
      )}
      {index.warning && (
        <p className="vault-alert">
          {index.stale ? "目前顯示上次索引，寫入暫停。" : ""}
          {index.warning}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      <nav className="vault-mobile">
        <button onClick={() => setPanel("files")}>檔案與檢視</button>
        <button onClick={() => setPanel("note")}>筆記</button>
        <button onClick={() => setPanel("details")}>屬性與關聯</button>
      </nav>
      <div className={"vault-columns mobile-" + panel}>
        <aside className="vault-left">
          <label>
            搜尋筆記
            <input
              aria-label="搜尋筆記"
              placeholder="名稱或全文…"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                if (!editor) setView("files");
              }}
            />
          </label>
          <nav className="vault-navigation">
            {(editor
              ? ["files", "trash", "migration"]
              : ["dashboard", "files", "graph"]
            ).map((v) => (
              <button
                className={view === v ? "active" : ""}
                key={v}
                onClick={() => setView(v)}
              >
                {
                  {
                    files: "所有筆記",
                    dashboard: "整理儀表板",
                    graph: "關係圖",
                    trash: "垃圾桶",
                    migration: "固定 ID 導入",
                  }[v]
                }
              </button>
            ))}
          </nav>
          <label>
            資料夾
            <select
              aria-label="資料夾篩選"
              value={folder}
              onChange={(e) => setFolder(e.target.value)}
            >
              <option value="">全部資料夾</option>
              {allFolders.map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </label>
          <label>
            標籤
            <select value={tag} onChange={(e) => setTag(e.target.value)}>
              <option value="">全部標籤</option>
              {allTags.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label>
            網站分類
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="">全部分類</option>
              {allCategories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          {editor && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                create();
              }}
            >
              <label>
                新增筆記
                <input
                  aria-label="新筆記路徑"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="資料夾／筆記.md"
                  maxLength={220}
                />
              </label>
              <button type="submit">建立 Markdown</button>
              <small className="vault-muted">
                輸入資料夾路徑即可建立子資料夾。
              </small>
            </form>
          )}
          <div className="vault-tree">
            <FolderTree
              files={filtered}
              selected={selectedNote?.name}
              open={open}
            />
          </div>
          <small className="vault-muted">
            {files.length} 篇筆記 · GitHub 同步
          </small>
        </aside>
        <section className="vault-center">
          {loading ? (
            <p>正在建立 Vault 索引…</p>
          ) : view === "migration" ? (
            <>
              <h2>固定 ID 導入</h2>
              <p>
                先預覽每篇筆記的差異，再確認整批更新。無法明確解析的連結保留原文。
              </p>
              <button
                disabled={migrationBusy}
                onClick={() =>
                  act(async () => {
                    setMigrationBusy(true);
                    try {
                      setPreview(
                        await api("/notes/migration/preview", {
                          method: "POST",
                        }),
                      );
                      setPreviewPage(0);
                    } finally {
                      setMigrationBusy(false);
                    }
                  })
                }
              >
                產生遷移預覽
              </button>
              {preview && (
                <div className="vault-migration">
                  <p>
                    預計更新{" "}
                    {
                      preview.report.filter((r: any) => r.changed || r.after)
                        .length
                    }{" "}
                    篇；轉換{" "}
                    {preview.report.reduce(
                      (sum: number, r: any) => sum + r.links,
                      0,
                    )}{" "}
                    個連結；保留{" "}
                    {preview.report.reduce(
                      (sum: number, r: any) =>
                        sum + (r.unresolved?.length || 0),
                      0,
                    )}{" "}
                    個未解析連結；
                    {preview.report.filter((r: any) => r.error).length}{" "}
                    篇暫不更新。
                  </p>
                  <p>
                    基準版本：<code>{preview.head}</code> ·{" "}
                    {preview.report.length} 筆項目
                  </p>
                  <div className="vault-actions">
                    <button
                      disabled={previewPage === 0}
                      onClick={() => setPreviewPage(previewPage - 1)}
                    >
                      上一頁
                    </button>
                    <span>
                      第 {previewPage + 1} /{" "}
                      {Math.max(1, Math.ceil(preview.report.length / 20))} 頁
                    </span>
                    <button
                      disabled={(previewPage + 1) * 20 >= preview.report.length}
                      onClick={() => setPreviewPage(previewPage + 1)}
                    >
                      下一頁
                    </button>
                  </div>
                  {preview.report
                    .slice(previewPage * 20, (previewPage + 1) * 20)
                    .map((r: any) => (
                      <MigrationChange
                        key={preview.token + r.name}
                        row={r}
                        token={preview.token}
                        api={api}
                      />
                    ))}
                  <button
                    disabled={
                      migrationBusy ||
                      !preview.report.some((r: any) => r.changed || r.after)
                    }
                    onClick={() =>
                      act(async () => {
                        setMigrationBusy(true);
                        try {
                          const r = await api(
                            "/notes/migration/apply?background=true",
                            {
                              method: "POST",
                              body: JSON.stringify({ token: preview.token }),
                            },
                          );
                          await migrationResult(r.job);
                        } finally {
                          setMigrationBusy(false);
                        }
                      })
                    }
                  >
                    確認預覽並套用至 Vault
                  </button>
                </div>
              )}
            </>
          ) : view === "trash" ? (
            <>
              <h2>垃圾桶</h2>
              {index.files.filter(trash).map((n) => (
                <div key={n.name} className="vault-trash-row">
                  <span>{n.name.split("/").slice(2).join("/")}</span>
                  <button onClick={() => fileOperation("restore", n.name)}>
                    恢復
                  </button>
                </div>
              ))}
            </>
          ) : view === "graph" || view === "localgraph" ? (
            <>
              <h2>知識關係圖</h2>
              <Graph
                key={view}
                defaultLocal={view === "localgraph"}
                files={filtered}
                open={open}
                selected={selectedNote}
              />
            </>
          ) : !editor && view === "dashboard" ? (
            <>
              <h2>整理儀表板</h2>
              <div className="vault-stats">
                {[
                  ["筆記", files.length],
                  ["未分類", uncategorized.length],
                  ["孤立筆記", orphans.length],
                  ["待整理連結", unresolved.length],
                ].map(([s, n]) => (
                  <div key={s}>
                    <strong>{n}</strong>
                    <span>{s}</span>
                  </div>
                ))}
              </div>
              <div className="vault-dashboard">
                {[
                  ["最近更新", recent],
                  ["未分類", uncategorized],
                  ["孤立筆記", orphans],
                  ["待建立或失效連結", unresolved],
                ].map(([title, rows]) => (
                  <section key={title as string}>
                    <h3>{title as string}</h3>
                    {list(rows as Note[])}
                  </section>
                ))}
              </div>
            </>
          ) : (
            <>
              {editor && (
                <div className="vault-tabs" role="tablist">
                  {tabs.map((n) => (
                    <div key={identity(n)}>
                      <button
                        role="tab"
                        aria-selected={selected === identity(n)}
                        onClick={() => setSelected(identity(n))}
                      >
                        {label(n)}
                      </button>
                      <button
                        aria-label={"關閉 " + label(n)}
                        onClick={() => {
                          setTabs((old) =>
                            old.filter((t) => identity(t) !== identity(n)),
                          );
                          if (selected === identity(n))
                            setSelected(
                              identity(
                                tabs.find((t) => identity(t) !== identity(n)) ||
                                  ({ name: "" } as Note),
                              ),
                            );
                        }}
                      >
                        ×
                      </button>
                    </div>
                  ))}
                </div>
              )}
              {selectedNote ? (
                <>
                  <div className="vault-note-heading">
                    <div>
                      <small>{selectedNote.name}</small>
                      <h2>{label(selectedNote)}</h2>
                    </div>
                    {!editor && (
                      <button
                        onClick={() => {
                          setTabs([]);
                          setSelected("");
                        }}
                      >
                        返回列表
                      </button>
                    )}
                  </div>
                  {selectedNote.error && (
                    <p role="alert">{selectedNote.error}</p>
                  )}
                  {editor ? (
                    <>
                      {tabs.map((tab) => (
                        <div
                          key={identity(tab)}
                          hidden={identity(tab) !== selected}
                        >
                          <NoteEditor
                            initial={tab}
                            reveal={revealMention}
                            uid={uid}
                            api={api}
                            files={files}
                            open={open}
                            saved={async (n) => {
                              setTabs((old) =>
                                old.map((t) =>
                                  identity(t) === identity(tab) ? n : t,
                                ),
                              );
                              if (identity(tab) !== identity(n))
                                setSelected((current) =>
                                  current === identity(tab)
                                    ? identity(n)
                                    : current,
                                );
                              await load(true);
                            }}
                          />
                        </div>
                      ))}
                    </>
                  ) : (
                    <Reader note={selectedNote} files={files} open={open} />
                  )}
                </>
              ) : editor ? (
                <div className="vault-empty">
                  <h2>讓想法彼此連結</h2>
                  <p>從左側選擇筆記，或輸入路徑建立新筆記。</p>
                  <p>
                    使用固定 ID 插入雙向連結，改名與搬移後仍可找到同一篇筆記。
                  </p>
                </div>
              ) : (
                <>
                  <h2>所有筆記</h2>
                  {list(filtered)}
                </>
              )}
            </>
          )}
        </section>
        <aside className="vault-right">
          {selectedNote ? (
            <>
              <h3>筆記屬性</h3>
              <details>
                <summary className="vault-muted">筆記識別資訊</summary>
                <small className="vault-muted">
                  {selectedNote.id || "尚未導入固定 ID"}
                </small>
              </details>
              <label>
                網站分類
                <input
                  aria-label="筆記分類"
                  value={categoryText}
                  onChange={(e) => setCategoryText(e.target.value)}
                  placeholder="密碼學, 複習"
                />
              </label>
              <button
                disabled={!selectedNote.sha}
                title="有未同步草稿時請先同步"
                onClick={saveCategories}
              >
                儲存分類
              </button>
              <h3>大綱</h3>
              {Array.from(
                body(selectedNote.content).matchAll(/^(#{1,6})\s+(.+)$/gm),
              ).map((m, i) => (
                <button
                  className="vault-outline"
                  key={i}
                  style={{ paddingLeft: m[1].length * 8 }}
                  onClick={() => {
                    const area = editor
                      ? document.querySelector<HTMLTextAreaElement>(
                          `textarea[data-note="${CSS.escape(identity(selectedNote))}"]`,
                        )
                      : null;
                    if (area) {
                      const position = area.value.indexOf(m[0]);
                      if (position >= 0) {
                        area.focus();
                        area.setSelectionRange(position, position);
                        area.scrollTop =
                          area.value.slice(0, position).split("\n").length * 25;
                      }
                    } else anchorJump(m[2]);
                  }}
                >
                  {m[2]}
                </button>
              ))}
              <h3>反向連結</h3>
              {(
                files.find((n) => n.name === selectedNote.name)?.backlinks || []
              ).map((b, i) => (
                <button
                  key={i}
                  onClick={() => {
                    const n = files.find((n) => n.name === b.name);
                    if (n) open(n);
                  }}
                >
                  {b.title}
                </button>
              ))}
              <h3>對外連結</h3>
              {(
                files.find((n) => n.name === selectedNote.name)?.links || []
              ).map((l, i) => (
                <button
                  key={i}
                  disabled={!l.name}
                  onClick={() => {
                    const n = files.find((n) => n.name === l.name);
                    if (n) open(n);
                  }}
                >
                  {l.name
                    ? label(
                        files.find((n) => n.name === l.name) ||
                          ({ name: l.name } as Note),
                      )
                    : l.target}
                  {l.status !== "resolved" ? " · 未解析" : ""}
                </button>
              ))}
              <section aria-label="未連結提及">
                <h3>未連結提及{mentions ? `（${mentions.total}）` : ""}</h3>
                <p className="vault-muted">其他筆記提到此標題或檔名，但該處文字尚未建立連結。程式碼與既有連結不列入。</p>
                {mentionError ? <p role="alert">{mentionError}</p> : !mentions ? <p className="vault-muted">{selectedNote.sha === null ? "同步後即可探索提及。" : "正在尋找提及…"}</p> : <>
                  {mentions.stale && <p className="vault-muted">目前顯示上次同步的提及。</p>}
                  {mentions.mentions.map((m, i) => <div className="vault-mention" key={m.name + ":" + m.start}>
                    <strong>{m.title}</strong><small>{m.name}</small>
                    <p>{m.before}<mark>{m.text}</mark>{m.after}</p>
                    <button onClick={async () => {
                      const note = files.find(n => n.name === m.name);
                      if (note) { await open(note); setRevealMention({ ...m, request: Date.now() + i, target: selectedNote }); }
                    }}>{editor ? "開啟並選取提及" : "閱讀來源筆記"}</button>
                  </div>)}
                  {!mentions.total && <p className="vault-muted">沒有找到未連結提及。</p>}
                  {mentions.total > mentions.mentions.length && <p className="vault-muted">顯示前 {mentions.mentions.length} 處提及，可透過全文搜尋繼續整理。</p>}
                </>}
              </section>
              <section aria-label="探索相關筆記">
                <h3>探索相關筆記</h3>
                <p className="vault-muted">依共同標籤、分類與對外連結，找出尚未連結的筆記。</p>
                {related.length ? related.map(({note, reasons}) => <button key={identity(note)} onClick={() => open(note)}>
                  <strong>{label(note)}</strong><small style={{display: "block"}}>{reasons.join(" · ")}</small>
                </button>) : <p className="vault-muted">目前沒有尚未連結的相關筆記。加入分類或標籤後可在此探索。</p>}
              </section>
              <button onClick={() => setView("localgraph")}>
                查看鄰近關係圖
              </button>
              {editor && (
                <>
                  <h3>檔案管理</h3>
                  <button
                    onClick={() => {
                      setOperation("move");
                      setDestination(selectedNote.name);
                    }}
                  >
                    改名／搬移
                  </button>
                  <button onClick={() => setOperation("delete")}>
                    移至垃圾桶
                  </button>
                  {operation === "move" && (
                    <>
                      <input
                        aria-label="目的筆記路徑"
                        value={destination}
                        onChange={(e) => setDestination(e.target.value)}
                      />
                      <button
                        onClick={() =>
                          fileOperation("move", selectedNote.name, destination)
                        }
                      >
                        確認搬移
                      </button>
                    </>
                  )}
                  {operation === "delete" && (
                    <p>
                      筆記會移入垃圾桶並保留 ID。
                      <button
                        onClick={() =>
                          fileOperation("delete", selectedNote.name)
                        }
                      >
                        確認移至垃圾桶
                      </button>
                    </p>
                  )}
                  {operation && (
                    <button onClick={() => setOperation("")}>取消</button>
                  )}
                </>
              )}
            </>
          ) : (
            <>
              <h3>知識庫</h3>
              <p className="vault-muted">
                選擇筆記後可查看大綱、分類及雙向連結。
              </p>
              <p className="vault-muted">圖片與附件保留文字連結。</p>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

function MigrationChange({
  row,
  token,
  api,
}: {
  row: any;
  token: string;
  api: Api;
}) {
  const [diff, setDiff] = useState<any>(row),
    [error, setError] = useState("");
  async function fetchDiff(open: boolean) {
    if (!open || diff.before !== undefined || !row.changed) return;
    try {
      setDiff(
        await api(
          "/notes/migration/diff?token=" +
            enc(token) +
            "&path=" +
            enc(row.name),
        ),
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <details onToggle={(e) => fetchDiff(e.currentTarget.open)}>
      <summary>
        {row.name} · {row.error || `${row.links} 個連結轉換`}
      </summary>
      {row.unresolved?.length > 0 && <p>未解析：{row.unresolved.join("、")}</p>}
      {error && <p role="alert">{error}</p>}
      {diff.before !== undefined && (
        <div className="vault-diff">
          <div>
            <h3>原始版本</h3>
            <pre>{diff.before}</pre>
          </div>
          <div>
            <h3>更新版本</h3>
            <pre>{diff.after}</pre>
          </div>
        </div>
      )}
    </details>
  );
}

function FolderBranch({
  name,
  children,
}: {
  name: string;
  children: () => React.ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <details onToggle={(e) => setExpanded(e.currentTarget.open)}>
      <summary>{name}</summary>
      {expanded && <div>{children()}</div>}
    </details>
  );
}
function FolderTree({
  files,
  selected,
  open,
}: {
  files: Note[];
  selected?: string;
  open: (n: Note) => void;
}) {
  function tree(prefix: string): React.ReactNode {
    const direct = files.filter(
      (n) =>
        n.name.startsWith(prefix) && !n.name.slice(prefix.length).includes("/"),
    );
    const folders = [
      ...new Set(
        files
          .filter(
            (n) =>
              n.name.startsWith(prefix) &&
              n.name.slice(prefix.length).includes("/"),
          )
          .map((n) => n.name.slice(prefix.length).split("/")[0]),
      ),
    ].sort();
    return (
      <>
        {folders.map((f) => (
          <FolderBranch
            key={f}
            name={f}
            children={() => tree(prefix + f + "/")}
          />
        ))}
        {direct.map((n) => (
          <button
            className={selected === n.name ? "active" : ""}
            key={n.name}
            onClick={() => open(n)}
          >
            {n.name.slice(prefix.length)}
          </button>
        ))}
      </>
    );
  }
  return <>{tree("")}</>;
}

function Graph({
  files,
  open,
  selected,
  defaultLocal = false,
}: {
  files: Note[];
  open: (n: Note) => void;
  selected?: Note;
  defaultLocal?: boolean;
}) {
  const [local, setLocal] = useState(defaultLocal),
    [scale, setScale] = useState(1),
    [pan, setPan] = useState({ x: 0, y: 0 }),
    [positions, setPositions] = useState<
      Record<string, { x: number; y: number }>
    >({}),
    [hover, setHover] = useState<Note | null>(null),
    [listOpen, setListOpen] = useState(false),
    [limit, setLimit] = useState(50);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drag = useRef<{
    name?: string;
    x: number;
    y: number;
    origin: { x: number; y: number };
    moved: boolean;
  } | null>(null);
  const rows = useMemo(() => {
    if (!local || !selected) return files;
    const current = files.find((n) => n.name === selected.name) || selected;
    const adjacent = new Set([
      current.name,
      ...(current.links || []).flatMap((l) => (l.name ? [l.name] : [])),
      ...(current.backlinks || []).map((b) => b.name),
    ]);
    return files.filter((n) => adjacent.has(n.name));
  }, [files, local, selected]);
  const points = useMemo(() => {
    const groups = new Map<string, Note[]>();
    rows.forEach((n) => {
      const folder = n.name.split("/").slice(0, -1).join("/") || "/";
      let group = groups.get(folder);
      if (!group) {
        group = [];
        groups.set(folder, group);
      }
      group.push(n);
    });
    const columns = Math.ceil(Math.sqrt(groups.size || 1));
    const maxGroup = Math.max(
      1,
      ...Array.from(groups.values()).map((g) => g.length),
    );
    const spacing = Math.max(70, Math.sqrt(maxGroup) * 18);
    const raw: Record<string, { x: number; y: number }> = {};
    Array.from(groups.values()).forEach((group, g) =>
      group.forEach((n, i) => {
        const angle = i * 2.399963;
        const radius = Math.sqrt(i) * 8;
        raw[n.name] = {
          x: (g % columns) * spacing + Math.cos(angle) * radius,
          y: Math.floor(g / columns) * spacing + Math.sin(angle) * radius,
        };
      }),
    );
    const vals = Object.values(raw);
    if (!vals.length) return raw;
    const minX = Math.min(...vals.map((p) => p.x)),
      maxX = Math.max(...vals.map((p) => p.x)),
      minY = Math.min(...vals.map((p) => p.y)),
      maxY = Math.max(...vals.map((p) => p.y));
    const fit = Math.min(
      620 / Math.max(100, maxX - minX),
      390 / Math.max(100, maxY - minY),
    );
    return Object.fromEntries(
      rows.map((n) => [
        n.name,
        positions[n.name] || {
          x: 350 + (raw[n.name].x - (maxX + minX) / 2) * fit,
          y: 240 + (raw[n.name].y - (maxY + minY) / 2) * fit,
        },
      ]),
    );
  }, [rows, positions]);
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const ratio = window.devicePixelRatio || 1;
    element.width = 700 * ratio;
    element.height = 480 * ratio;
    const ctx = element.getContext("2d");
    if (!ctx) return;
    ctx.scale(ratio, ratio);
    ctx.clearRect(0, 0, 700, 480);
    ctx.translate(pan.x + 350, pan.y + 240);
    ctx.scale(scale, scale);
    ctx.translate(-350, -240);
    ctx.lineWidth = 0.5 / scale;
    ctx.strokeStyle = "rgba(140,120,174,.2)";
    for (const n of rows)
      for (const l of n.links || []) {
        if (!l.name || !points[l.name]) continue;
        ctx.beginPath();
        ctx.moveTo(points[n.name].x, points[n.name].y);
        ctx.lineTo(points[l.name].x, points[l.name].y);
        ctx.stroke();
      }
    for (const n of rows) {
      const p = points[n.name];
      const highlighted = n.name === selected?.name || n.name === hover?.name;
      ctx.beginPath();
      ctx.fillStyle = highlighted ? "#7047ac" : "#ac9ac8";
      ctx.arc(
        p.x,
        p.y,
        (highlighted ? 5 : rows.length > 300 ? 2 : 4) / Math.sqrt(scale),
        0,
        Math.PI * 2,
      );
      ctx.fill();
      if (
        highlighted ||
        rows.length < 50 ||
        (scale > 2.5 && rows.length < 500)
      ) {
        ctx.font = `${11 / Math.sqrt(scale)}px sans-serif`;
        ctx.textAlign = "center";
        ctx.fillStyle = "#574764";
        ctx.fillText(label(n).slice(0, 26), p.x, p.y + 17 / Math.sqrt(scale));
      }
    }
  }, [points, rows, pan, scale, selected, hover]);
  function coordinates(e: React.PointerEvent<HTMLCanvasElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) * 700) / rect.width,
      y: ((e.clientY - rect.top) * 480) / rect.height,
    };
  }
  function hit(x: number, y: number) {
    const world = {
      x: (x - pan.x - 350) / scale + 350,
      y: (y - pan.y - 240) / scale + 240,
    };
    let best: Note | undefined,
      distance = 100;
    for (const n of rows) {
      const p = points[n.name];
      const d = Math.hypot(p.x - world.x, p.y - world.y) * scale;
      if (d < distance && d < 10) {
        best = n;
        distance = d;
      }
    }
    return best;
  }
  return (
    <>
      <div className="vault-actions">
        <button
          disabled={!selected}
          onClick={() => {
            setLocal(!local);
            setScale(1);
            setPan({ x: 0, y: 0 });
          }}
        >
          {local ? "顯示全域" : "只看選取筆記鄰近關係"}
        </button>
        <button
          aria-label="放大關係圖"
          onClick={() => setScale((s) => Math.min(8, s * 1.3))}
        >
          ＋
        </button>
        <button
          aria-label="縮小關係圖"
          onClick={() => setScale((s) => Math.max(0.3, s / 1.3))}
        >
          −
        </button>
        <button
          onClick={() => {
            setScale(1);
            setPan({ x: 0, y: 0 });
            setPositions({});
          }}
        >
          重設
        </button>
      </div>
      <p className="vault-muted">
        {rows.length} 篇筆記 · 依資料夾排列 · 拖曳移動，點選閱讀
        {hover ? " · " + label(hover) : ""}
      </p>
      <canvas
        ref={canvas}
        className="vault-graph"
        role="img"
        aria-label="筆記關係圖"
        onPointerDown={(e) => {
          const p = coordinates(e),
            n = hit(p.x, p.y);
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = {
            name: n?.name,
            x: p.x,
            y: p.y,
            origin: n ? points[n.name] : pan,
            moved: false,
          };
        }}
        onPointerMove={(e) => {
          const p = coordinates(e),
            d = drag.current;
          if (!d) {
            setHover(hit(p.x, p.y) || null);
            return;
          }
          if (Math.hypot(p.x - d.x, p.y - d.y) > 4) d.moved = true;
          const next = {
            x: d.origin.x + (p.x - d.x) / (d.name ? scale : 1),
            y: d.origin.y + (p.y - d.y) / (d.name ? scale : 1),
          };
          if (d.name) setPositions((old) => ({ ...old, [d.name!]: next }));
          else setPan(next);
        }}
        onPointerUp={() => {
          const d = drag.current;
          if (d?.name && !d.moved) {
            const n = rows.find((n) => n.name === d.name);
            if (n) open(n);
          }
          drag.current = null;
        }}
        onPointerCancel={() => {
          drag.current = null;
        }}
        onPointerLeave={() => setHover(null)}
      />
      <details onToggle={(e) => setListOpen(e.currentTarget.open)}>
        <summary>關係清單（{rows.length} 篇，可使用鍵盤操作）</summary>
        {listOpen && (
          <>
            {rows.slice(0, limit).map((n) => (
              <div key={n.name}>
                <button aria-label={"閱讀 " + label(n)} onClick={() => open(n)}>
                  {label(n)}
                </button>
                <span>
                  {" "}
                  →{" "}
                  {(n.links || [])
                    .filter((l) => l.name)
                    .map((l) => l.name)
                    .join("、") || "無連結"}
                </span>
              </div>
            ))}
            {rows.length > limit && (
              <button onClick={() => setLimit(limit + 50)}>顯示更多</button>
            )}
          </>
        )}
      </details>
    </>
  );
}

function NoteEditor({
  initial,
  uid,
  api,
  files,
  open,
  saved,
  reveal,
}: {
  initial: Note;
  uid: string;
  api: Api;
  files: Note[];
  open: (n: Note) => void;
  saved: (n: Note) => Promise<void>;
  reveal: RevealMention | null;
}) {
  const key = "study-note:" + uid + ":" + identity(initial),
    legacy = "study-note:" + uid + ":" + initial.name;
  const basename = initial.name.split("/").pop();
  const oldKey =
    files.filter((n) => n.name.split("/").pop() === basename).length === 1
      ? "study-note:" + uid + ":" + basename
      : legacy;
  const cached = useMemo(() => {
    try {
      return JSON.parse(
        localStorage.getItem(key) ||
          localStorage.getItem(legacy) ||
          localStorage.getItem(oldKey) ||
          "null",
      );
    } catch {
      return null;
    }
  }, []);
  const [text, setText] = useState<string>(cached?.content ?? initial.content),
    [sha, setSha] = useState<string | null>(cached ? cached.sha : initial.sha),
    [base, setBase] = useState(initial.content),
    [status, setStatus] = useState(cached ? "已恢復本機草稿" : "已讀取 GitHub"),
    [blocked, setBlocked] = useState(false),
    [busy, setBusy] = useState(false),
    [remote, setRemote] = useState<Note | null>(null),
    [preview, setPreview] = useState(false),
    [linkSearch, setLinkSearch] = useState(""),
    [picker, setPicker] = useState(false),
    [source, setSource] = useState(false);
  const [inlineLink, setInlineLink] = useState<{ start: number; end: number; query: string } | null>(null);
  const [inlineIndex, setInlineIndex] = useState(0);
  const dismissedLink = useRef("");
  const inlineResults = inlineLink ? files.filter(n => n.id && !n.error && !trash(n) &&
    (n.name + " " + label(n)).toLocaleLowerCase().includes(inlineLink.query.toLocaleLowerCase())).slice(0, 12) : [];
  function detectLink(area: HTMLTextAreaElement) {
    const signature = area.value + ":" + area.selectionStart + ":" + area.selectionEnd;
    if (dismissedLink.current === signature) return;
    dismissedLink.current = "";
    if (area.selectionStart !== area.selectionEnd) { setInlineLink(null); return; }
    const end = area.selectionStart;
    const prefix = area.value.slice(0, end);
    const match = prefix.match(/\[\[([^\[\]\n|]*)$/);
    if (!match || (source && end - match[0].length < text.length - body(text).length)) { setInlineLink(null); return; }
    const next = { start: end - match[0].length, end: end + (area.value.slice(end, end + 2) === "]]" ? 2 : 0), query: match[1] };
    if (!inlineLink || inlineLink.start !== next.start || inlineLink.end !== next.end || inlineLink.query !== next.query) setInlineIndex(0);
    setInlineLink(next);
  }
  const latest = useRef(text);
  latest.current = text;
  const saving = useRef(false);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const alive = useRef(true);
  const dirty = text !== base || sha === null;
  const revealedRequest = useRef<number | null>(null);
  useEffect(() => {
    if (!reveal || reveal.name !== initial.name || revealedRequest.current === reveal.request) return;
    if (text !== initial.content || sha !== reveal.sha) {
      revealedRequest.current = reveal.request;
      setStatus("這篇筆記有草稿或版本已更新，請搜尋提及文字後再建立連結；草稿已保留。");
      return;
    }
    if (preview || !source) { setPreview(false); setSource(true); return; }
    revealedRequest.current = reveal.request;
    requestAnimationFrame(() => {
      const area = textarea.current;
      area?.focus(); area?.setSelectionRange(reveal.start, reveal.end);
      if (area) area.scrollTop = area.value.slice(0, reveal.start).split("\n").length * 25;
    });
    setStatus("已選取提及文字，可用「插入筆記連結」替換為固定 ID 連結。");
  }, [reveal?.request, source, preview]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);
  useEffect(() => {
    if (!dirty && !busy && initial.sha !== sha) {
      setText(initial.content);
      setBase(initial.content);
      setSha(initial.sha);
    }
  }, [initial.sha, busy, dirty]);
  useEffect(() => {
    if (text === base && sha !== null) {
      localStorage.removeItem(key);
      localStorage.removeItem(legacy);
      localStorage.removeItem(oldKey);
    } else
      localStorage.setItem(
        key,
        JSON.stringify({ name: initial.name, content: text, sha }),
      );
  }, [text, sha, base]);
  async function save() {
    if (saving.current || blocked || !dirty) return;
    saving.current = true;
    setBusy(true);
    const content = latest.current;
    setStatus("同步中…");
    try {
      const r = await api("/notes/" + enc(initial.name) + "?vault_root=true", {
        method: "PUT",
        body: JSON.stringify({ content, sha }),
      });
      const result = r.content ?? content;
      let draft = latest.current === content ? result : latest.current;
      if (r.id && !/^study_id:/m.test(draft))
        draft = draft.startsWith("---\n")
          ? draft.replace(/^---\n/, `---\nstudy_id: ${r.id}\n`)
          : `---\nstudy_id: ${r.id}\n---\n${draft}`;
      localStorage.setItem(
        key,
        JSON.stringify({ name: initial.name, content: draft, sha: r.sha }),
      );
      if (alive.current) {
        setSha(r.sha);
        setBase(result);
        setText(draft);
        setStatus("已同步 GitHub · " + new Date().toLocaleTimeString());
      }
      await saved({ ...initial, ...r, content: result });
    } catch (e) {
      if (alive.current) {
        setBlocked(true);
        setStatus((e as Error).message);
      }
    } finally {
      saving.current = false;
      if (alive.current) setBusy(false);
    }
  }
  useEffect(() => {
    if (!dirty || blocked || busy) return;
    const timer = setTimeout(save, 2000);
    return () => clearTimeout(timer);
  }, [text, sha, base, blocked, busy]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    addEventListener("beforeunload", warn);
    return () => removeEventListener("beforeunload", warn);
  }, [dirty]);
  useEffect(() => {
    if (dirty || busy || blocked || !sha) return;
    const timer = setInterval(async () => {
      try {
        const r = await api("/notes/" + enc(initial.name));
        if (
          alive.current &&
          latest.current === base &&
          !saving.current &&
          r.sha !== sha
        ) {
          setText(r.content);
          setBase(r.content);
          setSha(r.sha);
          setStatus("已更新為 GitHub 最新版本");
        }
      } catch {}
    }, 15000);
    return () => clearInterval(timer);
  }, [dirty, busy, blocked, sha, base]);
  async function fetchRemote() {
    try {
      const r = await api("/notes/" + enc(initial.name));
      setRemote(r);
      setBlocked(true);
      setStatus("請合併 GitHub 最新版本後再同步");
    } catch (e) {
      setStatus((e as Error).message);
    }
  }
  function exportDraft() {
    const u = URL.createObjectURL(
      new Blob([text], { type: "text/markdown;charset=utf-8" }),
    );
    const a = document.createElement("a");
    a.href = u;
    a.download = initial.name.split("/").pop()!;
    a.click();
    setTimeout(() => URL.revokeObjectURL(u), 10000);
  }
  function formatSelection(marker: string) {
    const area = textarea.current;
    if (!area) return;
    const start = area.selectionStart, end = area.selectionEnd;
    const value = source ? text : body(text);
    const next = value.slice(0, start) + marker + value.slice(start, end) + marker + value.slice(end);
    setText((source ? "" : text.slice(0, text.length - body(text).length)) + next);
    requestAnimationFrame(() => { area.focus(); area.setSelectionRange(start + marker.length, end + marker.length); });
  }
  function insert(n: Note, completion = false, alias = label(n)) {
    if (!n.id) return;
    const area = textarea.current;
    const prefixLength = text.length - body(text).length;
    const offset = source ? 0 : prefixLength;
    const start = Math.max(
      prefixLength,
      (completion && inlineLink ? inlineLink.start : area?.selectionStart ?? body(text).length) + offset,
    );
    const end = Math.max(
      start,
      (completion && inlineLink ? inlineLink.end : area?.selectionEnd ?? body(text).length) + offset,
    );
    const link = `[[id:${n.id}|${alias.replace(/[|\]]/g, "")}]]`;
    setText(text.slice(0, start) + link + text.slice(end));
    setPicker(false);
    setInlineLink(null);
    requestAnimationFrame(() => {
      area?.focus();
      area?.setSelectionRange(
        start + link.length - offset,
        start + link.length - offset,
      );
    });
  }
  return (
    <section className="vault-edit" onKeyDown={e => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "e") {
        e.preventDefault(); setPreview(p => !p);
      }
    }}>
      <p role="status">{status}</p>
      <div className="vault-actions">
        {reveal?.name === initial.name && reveal.target.id && <button
          disabled={text !== initial.content || sha !== reveal.sha || !source || preview}
          onClick={() => {
            const area = textarea.current;
            if (!area || text !== initial.content || sha !== reveal.sha) return;
            area.setSelectionRange(reveal.start, reveal.end);
            insert(reveal.target, false, reveal.text);
          }}>將提及連結至 {label(reveal.target)}</button>}
        {!preview && <>
          <button title="Ctrl/⌘ B" onClick={() => formatSelection("**")}>粗體</button>
          <button title="Ctrl/⌘ I" onClick={() => formatSelection("*")}>斜體</button>
          <button onClick={() => formatSelection("`")}>行內程式碼</button>
        </>}
        <button disabled={busy || blocked || !dirty} onClick={save}>
          立即同步
        </button>
        <button onClick={() => setPreview(!preview)}>
          {preview ? "編輯" : "Markdown 預覽"}
        </button>
        <button onClick={() => setPicker(!picker)}>插入筆記連結</button>
        <button onClick={() => setSource(!source)}>
          {source ? "只編輯正文" : "完整 Markdown"}
        </button>
        <button disabled={busy} onClick={fetchRemote}>
          讀取 GitHub 最新版本
        </button>
        <button onClick={exportDraft}>下載草稿</button>
        {blocked && !remote && (
          <button onClick={() => setBlocked(false)}>重試同步</button>
        )}
      </div>
      {picker && (
        <div className="vault-picker">
          <input
            aria-label="尋找連結筆記"
            value={linkSearch}
            onChange={(e) => setLinkSearch(e.target.value)}
            placeholder="輸入筆記名稱"
          />
          {files
            .filter((n) => (n.name + " " + label(n)).includes(linkSearch))
            .map((n) => (
              <button
                key={n.name}
                disabled={!n.id || !!n.error}
                onClick={() => insert(n)}
              >
                {label(n)} <small>{n.id ? "" : "（請先導入 ID）"}</small>
              </button>
            ))}
        </div>
      )}
      {!preview && inlineLink && <div className="vault-inline-links">
        <small>連結筆記 · ↑ ↓ 選擇 · Enter 插入 · Esc 關閉</small>
        <div role="listbox" id={"inline-links-" + identity(initial)} aria-label="行內連結建議">
          {inlineResults.map((n, i) => <div role="option" key={identity(n)} id={"inline-link-" + identity(initial) + "-" + i}
            aria-selected={inlineIndex === i} onMouseDown={e => e.preventDefault()} onClick={() => insert(n, true)}>
            <strong>{label(n)}</strong><small>{n.name}</small>
          </div>)}
        </div>
        {!inlineResults.length && <p>沒有符合的固定 ID 筆記，可用新增筆記或固定 ID 導入後再連結。</p>}
      </div>}
      {preview ? (
        <Reader note={initial} files={files} open={open} text={text} />
      ) : (
        <textarea
          ref={textarea}
          data-note={identity(initial)}
          className="note-editor"
          aria-label="Markdown 筆記內容"
          value={source ? text : body(text)}
          maxLength={200000}
          aria-autocomplete="list"
          aria-controls={inlineLink ? "inline-links-" + identity(initial) : undefined}
          aria-activedescendant={inlineLink && inlineResults[inlineIndex] ? "inline-link-" + identity(initial) + "-" + inlineIndex : undefined}
          onSelect={e => detectLink(e.currentTarget)}
          onChange={(e) => {
            setText(
              source
                ? e.target.value
                : text.slice(0, text.length - body(text).length) +
                    e.target.value,
            );
            detectLink(e.currentTarget);
          }}
          spellCheck={false}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing) return;
            if (inlineLink && ["Escape", "ArrowDown", "ArrowUp", "Enter"].includes(e.key)) {
              if (e.key === "Escape") {
                e.preventDefault();
                dismissedLink.current = e.currentTarget.value + ":" + e.currentTarget.selectionStart + ":" + e.currentTarget.selectionEnd;
                setInlineLink(null); return;
              }
              if (inlineResults.length) {
                e.preventDefault();
                if (e.key === "Enter") insert(inlineResults[inlineIndex], true);
                else setInlineIndex(i => (i + (e.key === "ArrowDown" ? 1 : -1) + inlineResults.length) % inlineResults.length);
                return;
              }
            }
            if ((e.ctrlKey || e.metaKey) && ["b", "i"].includes(e.key.toLowerCase())) {
              e.preventDefault(); formatSelection(e.key.toLowerCase() === "b" ? "**" : "*");
            }
            if ((e.ctrlKey || e.metaKey) && e.key === "s") {
              e.preventDefault();
              save();
            }
          }}
        />
      )}
      {remote && (
        <div>
          <h3>GitHub 最新版本（請手動合併）</h3>
          <pre className="library-text">{remote.content}</pre>
          <button
            onClick={() => {
              if (!source)
                setText(
                  remote.content.slice(
                    0,
                    remote.content.length - body(remote.content).length,
                  ) + body(text),
                );
              setSha(remote.sha);
              setBase(remote.content);
              setRemote(null);
              setBlocked(false);
              setStatus("已採用最新版本作為基準，將同步編輯區內容");
            }}
          >
            已完成合併，以編輯區內容同步
          </button>
          <button
            onClick={() => {
              setText(remote.content);
              setSha(remote.sha);
              setBase(remote.content);
              setRemote(null);
              setBlocked(false);
              setStatus("已載入 GitHub 最新版本");
            }}
          >
            改用 GitHub 版本
          </button>
        </div>
      )}
    </section>
  );
}
