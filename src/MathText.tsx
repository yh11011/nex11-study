import React from 'react';
import katex from 'katex';

export type TextPart = {text: string; formula?: boolean; display?: boolean};
/** Explicit delimiters only: do not infer formulas from damaged PDF text. */
export function splitMath(text: string): TextPart[] {
  const parts: TextPart[] = [];
  const delimiters = ['$$', '\\[', '\\(', '$'];
  let plain = '', i = 0;
  const flush = () => {if (plain) parts.push({text: plain}); plain = '';};
  while (i < text.length) {
    if (text.startsWith('\\$', i)) {plain += '$'; i += 2; continue;}
    const open = delimiters.find(d => text.startsWith(d, i));
    if (!open) {plain += text[i++]; continue;}
    const close = open === '\\[' ? '\\]' : open === '\\(' ? '\\)' : open;
    let end = i + open.length;
    while (end < text.length) {
      if (text.startsWith(close, end) && text[end - 1] !== '\\') break;
      end++;
    }
    if (end >= text.length) {plain += open; i += open.length; continue;}
    flush();
    parts.push({text: text.slice(i + open.length, end), formula: true, display: open === '$$' || open === '\\['});
    i = end + close.length;
  }
  flush(); return parts;
}

const CODE_TOKEN_RE = /(#.*$|\/\/.*$)|('(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")|(<[\u4e00-\u9fff][^>\n]*>)|\b(def|return|if|elif|else|for|in|while|break|continue|and|or|not|True|False|None|class|import|from|pass|void|int|char|float|double|switch|case|default)\b|\b(range|reversed|print|len|max|min|sum|sorted|list|map|push|pop|append|work|f|F|is_leap_year)\b(?=\s*\()|\b(\d+(?:\.\d+)?)\b|(==|!=|<=|>=|\/\/|\+=|-=|\*=|%=|[=+\-*/%<>:()\[\],;])/g;

function highlightCodeTokens(codePart: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  CODE_TOKEN_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  let k = 0;
  while ((match = CODE_TOKEN_RE.exec(codePart)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(codePart.slice(lastIndex, match.index));
    }
    const [full, comment, str, placeholder, keyword, func, num, op] = match;
    const cls = comment
      ? 'ide-tok-comment'
      : str
        ? 'ide-tok-string'
        : placeholder
          ? 'ide-tok-placeholder'
          : keyword
            ? 'ide-tok-keyword'
            : func
              ? 'ide-tok-func'
              : num
                ? 'ide-tok-number'
                : op
                  ? 'ide-tok-op'
                  : '';
    nodes.push(
      cls ? (
        <span key={k++} className={cls}>
          {full}
        </span>
      ) : (
        full
      ),
    );
    lastIndex = match.index + full.length;
  }
  if (lastIndex < codePart.length) {
    nodes.push(codePart.slice(lastIndex));
  }
  return nodes;
}

function renderCodeLineContent(line: string): React.ReactNode {
  if (!line) {
    return <span className="ide-empty-line">{''}</span>;
  }
  const leadingMatch = line.match(/^( +)/);
  const leadingSpaces = leadingMatch ? leadingMatch[1].length : 0;
  const indentGroups = Math.floor(leadingSpaces / 4);
  const remainderSpaces = leadingSpaces % 4;
  const rest = line.slice(leadingSpaces);

  const indentNodes: React.ReactNode[] = [];
  for (let i = 0; i < indentGroups; i++) {
    indentNodes.push(
      <span key={`ind-${i}`} className="ide-indent-guide">
        {'    '}
      </span>,
    );
  }
  if (remainderSpaces > 0) {
    indentNodes.push(' '.repeat(remainderSpaces));
  }

  return (
    <>
      {indentNodes}
      {highlightCodeTokens(rest)}
    </>
  );
}

export function IdeCodeBlock({
  code,
  language = 'python',
  filename,
  compact = false,
}: {
  code: string;
  language?: string;
  filename?: string;
  compact?: boolean;
}) {
  const normalized = (code || '').replace(/\r\n/g, '\n').replace(/\n$/, '');
  const lines = normalized.split('\n');
  const langLower = (language || 'python').toLowerCase();
  const isC = langLower === 'c' || langLower === 'cpp' || langLower === 'c++';
  const langLabel = isC ? (langLower === 'c' ? 'C' : 'C++') : 'Python 3';
  const resolvedFilename = filename || (isC ? 'main.c' : 'main.py');

  return (
    <div
      className={compact ? 'ide-code-block compact' : 'ide-code-block'}
      role="region"
      aria-label={`${langLabel} 程式碼（共 ${lines.length} 行）`}
    >
      <div className="ide-code-header" aria-hidden="true">
        <div className="ide-window-dots">
          <span className="ide-dot close" />
          <span className="ide-dot minimize" />
          <span className="ide-dot expand" />
        </div>
        <span className="ide-filename">{resolvedFilename}</span>
        <span className="ide-meta">
          {langLabel} · {lines.length} 行
        </span>
      </div>
      <pre className="ide-code-pre">
        <code className="ide-code-content">
          {lines.map((line, idx) => {
            const leadingSpaces = line.match(/^( +)/)?.[1].length || 0;
            const indentLevel = Math.floor(leadingSpaces / 4);
            return (
              <span className="ide-code-line" key={idx} data-line={idx + 1}>
                <span className="ide-line-number" data-line={idx + 1} aria-hidden="true" />
                <span className="ide-line-text" data-indent={indentLevel}>
                  {renderCodeLineContent(line)}
                </span>
                {idx < lines.length - 1 ? '\n' : ''}
              </span>
            );
          })}
        </code>
      </pre>
    </div>
  );
}

function renderPlainWithInlineCode(text: string): React.ReactNode {
  if (!text.includes('`')) return text;
  const nodes: React.ReactNode[] = [];
  const inlineRe = /`([^`\n]+)`/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let idx = 0;
  while ((m = inlineRe.exec(text)) !== null) {
    if (m.index > last) {
      nodes.push(text.slice(last, m.index));
    }
    nodes.push(
      <code key={`ic-${idx++}`} className="ide-inline-code">
        {m[1]}
      </code>,
    );
    last = m.index + m[0].length;
  }
  if (last < text.length) {
    nodes.push(text.slice(last));
  }
  return <>{nodes}</>;
}

function renderMathAndInlineSegment(segment: string, keyPrefix: string) {
  return splitMath(segment).map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (!part.formula) return <React.Fragment key={key}>{renderPlainWithInlineCode(part.text)}</React.Fragment>;
    try {
      const html = katex.renderToString(part.text, {
        displayMode: part.display,
        throwOnError: true,
        trust: false,
        strict: 'error',
        maxExpand: 1000,
      });
      return <span key={key} className={part.display ? 'math-block' : 'math-inline'} dangerouslySetInnerHTML={{__html: html}} />;
    } catch {
      return (
        <span key={key} className="math-invalid" role="note" aria-label="公式尚無法正確顯示">
          <code>{part.text}</code>
          <small>公式待確認</small>
        </span>
      );
    }
  });
}

export function PlainCodeBlock({
  code,
  language,
}: {
  code: string;
  language?: string;
}) {
  const normalized = (code || '').replace(/\r\n/g, '\n').replace(/\n$/, '');
  const langLower = (language || '').toLowerCase();
  const langLabel =
    langLower === 'c'
      ? 'C'
      : langLower === 'cpp' || langLower === 'c++'
        ? 'C++'
        : langLower === 'python' || langLower === 'py'
          ? 'Python'
          : '程式碼';

  return (
    <pre
      className="plain-code-block"
      role="region"
      aria-label={`${langLabel} 程式碼`}
    >
      <code className="plain-code-content">{normalized}</code>
    </pre>
  );
}

export function MathText({text}: {text: string}) {
  const input = text || '';
  if (!input.includes('```')) {
    return <>{renderMathAndInlineSegment(input, 'm')}</>;
  }
  const elements: React.ReactNode[] = [];
  const fenceRe = /\n?```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```\n?/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let blockIdx = 0;
  while ((match = fenceRe.exec(input)) !== null) {
    if (match.index > lastIndex) {
      const before = input.slice(lastIndex, match.index);
      if (before) {
        elements.push(...renderMathAndInlineSegment(before, `seg-${blockIdx}`));
      }
    }
    const lang = match[1] || 'python';
    const code = match[2];
    elements.push(<PlainCodeBlock key={`code-${blockIdx}`} language={lang} code={code} />);
    blockIdx++;
    lastIndex = match.index + match[0].length;
  }
  if (lastIndex < input.length) {
    const after = input.slice(lastIndex);
    if (after) {
      elements.push(...renderMathAndInlineSegment(after, `seg-${blockIdx}`));
    }
  }
  return <>{elements}</>;
}
