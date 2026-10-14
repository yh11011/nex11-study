import React from 'react';
const FormulaText = React.lazy(() => import('./FormulaText'));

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
class FormulaBoundary extends React.Component<{text: string; children: React.ReactNode}, {failed: boolean}> {
  state = {failed: false};
  static getDerivedStateFromError() { return {failed: true}; }
  render() {
    return this.state.failed
      ? <span className="math-invalid" role="note" aria-label="公式排版載入失敗"><code>{this.props.text}</code><small>公式排版載入失敗，原文已保留；重新載入頁面可重試。</small></span>
      : this.props.children;
  }
}

export function MathText({text}: {text: string}) {
  const parts = splitMath(text || '');
  if (!parts.some(part => part.formula)) return <>{parts.map(part => part.text).join('')}</>;
  return <FormulaBoundary text={text}>
    <React.Suspense fallback={<span>{text}</span>}><FormulaText text={text} /></React.Suspense>
  </FormulaBoundary>;
}
