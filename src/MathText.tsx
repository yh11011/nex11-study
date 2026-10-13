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
export function MathText({text}: {text: string}) {
  return <>{splitMath(text || '').map((part, i) => {
    if (!part.formula) return <React.Fragment key={i}>{part.text}</React.Fragment>;
    try {
      const html = katex.renderToString(part.text, {displayMode: part.display, throwOnError: true, trust: false, strict: 'error', maxExpand: 1000});
      return <span key={i} className={part.display ? 'math-block' : 'math-inline'} dangerouslySetInnerHTML={{__html: html}} />;
    } catch {
      return <span key={i} className="math-invalid" role="note" aria-label="公式尚無法正確顯示"><code>{part.text}</code><small>公式待確認</small></span>;
    }
  })}</>;
}
