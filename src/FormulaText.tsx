import React from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';
import {splitMath} from './MathText';

export default function FormulaText({text}: {text: string}) {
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
