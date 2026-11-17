/**
 * Presentation adapter for Study questions.
 * Handles:
 * 1. Separating prompt/stem, shared reading passages, and options.
 * 2. Normalizing choice items so option text appears only once and is fully clickable.
 * 3. Distinguishing interaction kind: single / multiple / fill / essay.
 * 4. Converting emphasis underlines to quotes while strictly preserving fill-in-the-blank blanks.
 * 5. Safe rendering support (math/KaTeX, avoiding unsafe injection).
 */

export interface ParsedOption {
  value: string;
  label: string;
  text: string;
  displayText?: string;
}

export type InteractionKind = "single" | "multiple" | "fill" | "essay";

export interface ParsedQuestion {
  passage: string | null;
  stem: string;
  displayStem?: string;
  options: ParsedOption[];
  interactionKind: InteractionKind;
  isChoice: boolean;
  rawOptions: string[];
}

export interface QuestionData {
  id?: string;
  source_id?: string;
  kind: string;
  body: string;
  options?: string[];
  subject?: string;
  concept?: string;
  [key: string]: any;
}

/**
 * Distinguish interaction kind from content classification.
 * - single: single choice
 * - multiple: multiple choice
 * - fill: short fill-in-the-blank (e.g. math blanks, single line)
 * - essay: written / essay self-graded calculation
 */
export function determineInteractionKind(kind: string, body: string): InteractionKind {
  if (kind === "single") return "single";
  if (kind === "multiple") return "multiple";

  // When kind is 'written' or other non-choice:
  // Detect if it is fill-in-the-blank vs essay/long written
  const hasBlank = /_{2,}|（\s*填空\s*）|□|\b[A-J]\.\s*sin|\b[A-J]\.\s*圖/.test(body) ||
    /＝\s*_{2,}|=\s*_{2,}|為\s*_{2,}|為\s*□/.test(body);

  if (hasBlank) {
    return "fill";
  }
  return "essay";
}

/**
 * Convert emphasis underlines into quotes, but strictly preserve fill-in-the-blank underlines.
 * Fill blanks typically have:
 * - 2 or more underscores (e.g. `_______`, `__`)
 * - Or appear as blank targets in mathematical / grammar sentences.
 * Emphasis underlines in HTML (<ins>, <u>) or markdown without fill intent:
 * - `<u>...</u>` or `<ins>...</ins>` -> 「...」
 */
export function normalizeUnderlinesAndQuotes(text: string): string {
  if (!text) return "";

  // 1. <u>___</u> or <ins>___</ins> containing fill blanks -> preserve blank
  let out = text.replace(/<(?:u|ins)\b[^>]*>\s*([_]{2,})\s*<\/(?:u|ins)>/gi, "$1");

  // 2. <u>text</u> or <ins>text</ins> where text is not blank -> 「text」
  out = out.replace(/<(?:u|ins)\b[^>]*>(.*?)<\/(?:u|ins)>/gi, "「$1」");

  return out;
}

/**
 * Extract shared reading passage if present and explicitly associated with target question.
 */
export function extractPassage(
  body: string,
  questionNumber?: string | number
): { passage: string | null; remainingBody: string; passageId: string | null } {
  const norm = body.replace(/\r\n/g, "\n");

  let qNumInt: number | null = null;
  if (questionNumber !== undefined && questionNumber !== null) {
    const digits = String(questionNumber).replace(/\D/g, "");
    if (digits) {
      qNumInt = parseInt(digits, 10);
    }
  }

  // Pattern A: Marker for reading group range: e.g. 第 15-16 題為閱讀題組 或 第 15 至 16 題閱讀題組
  const passageRangeMatch = norm.match(
    /(?:^|\n)(第\s*(\d{1,3})\s*(?:[-－–—~～]|至|到)\s*(\d{1,3})\s*(?:題)?[^\n]{0,60}(?:閱讀題組|題組|閱讀)[^\n]*)/i
  );

  if (passageRangeMatch && passageRangeMatch.index !== undefined) {
    const startQ = parseInt(passageRangeMatch[2], 10);
    const endQ = parseInt(passageRangeMatch[3], 10);
    if (startQ <= endQ && endQ - startQ <= 20) {
      const inRange = qNumInt !== null ? (startQ <= qNumInt && qNumInt <= endQ) : true;
      if (inRange) {
        const targetNum = qNumInt !== null ? qNumInt : startQ;
        const promptPat = new RegExp(
          `(?:\\n|^)\\s*(?:(?:第\\s*)?${targetNum}\\s*[.．、]|第\\s*${targetNum}\\s*題)`,
          "m"
        );
        const promptIndex = norm.slice(passageRangeMatch.index + passageRangeMatch[0].length).search(promptPat);
        if (promptIndex !== -1) {
          const cutPos = passageRangeMatch.index + passageRangeMatch[0].length + promptIndex;
          const passage = norm.slice(passageRangeMatch.index, cutPos).trim();
          const remaining = norm.slice(cutPos).trim();
          const passageId = `passage-${startQ}-${endQ}`;
          return { passage, remainingBody: remaining, passageId };
        }
      }
    }
  }

  // Pattern B: Prefix section for group context
  const contextHeaderMatch = norm.match(
    /(?:^|\n)(###?\s*【題組情境[^】]*】\s*\n)([\s\S]*?)(?=\n###?|\n(?:\(?[1-9]\d{0,2}[.．、]|第\s*\d{1,3}\s*題)|\Z)/
  );
  if (contextHeaderMatch && contextHeaderMatch.index !== undefined) {
    const passage = contextHeaderMatch[0].trim();
    const remaining = (
      norm.slice(0, contextHeaderMatch.index) +
      "\n" +
      norm.slice(contextHeaderMatch.index + contextHeaderMatch[0].length)
    ).trim();
    let hashVal = 0;
    for (let i = 0; i < passage.length; i++) {
      hashVal = (hashVal << 5) - hashVal + passage.charCodeAt(i);
      hashVal |= 0;
    }
    const passageId = `passage-ctx-${Math.abs(hashVal)}`;
    return { passage, remainingBody: remaining, passageId };
  }

  return { passage: null, remainingBody: norm, passageId: null };
}

/**
 * Parse prompt stem and full options.
 * Guarantees:
 * 1. Options are not repeated in the stem if successfully separated.
 * 2. If options already contain full descriptive text (e.g. APCS: "x=3, y=8"),
 *    they are used directly and stem is preserved.
 * 3. If parsing fails, original text is preserved gracefully without dropping content.
 */
export function parseQuestion(q: QuestionData): ParsedQuestion {
  const interactionKind = determineInteractionKind(q.kind, q.body);
  const isChoice = interactionKind === "single" || interactionKind === "multiple";
  const rawOptions = (q.options || []).map((o) => String(o).trim());

  const explicitPassage = typeof q.passage_text === "string"
    ? q.passage_text.replace(/\r\n/g, "\n").trim() || null
    : null;
  const extracted = extractPassage(q.body, q.number);
  const normalizedBody = q.body.replace(/\r\n/g, "\n").trimStart();
  const passage = explicitPassage || extracted.passage;
  const remainingBody = explicitPassage && normalizedBody.startsWith(explicitPassage)
    ? normalizedBody.slice(explicitPassage.length).trimStart()
    : extracted.remainingBody;
  let cleanedBody = normalizeUnderlinesAndQuotes(remainingBody);

  if (!isChoice || rawOptions.length === 0) {
    return finalizeParsedQuestion(q, {
      passage,
      stem: cleanedBody,
      options: [],
      interactionKind,
      isChoice: false,
      rawOptions,
    });
  }

  // Priority 1: Direct structured option fields from database (option_a, option_b, etc.)
  if (isChoice && q.option_a && q.option_b) {
    const isDigits = rawOptions.length > 0 && rawOptions.every((o) => /^[1-5]$/.test(o));
    const isFullText = rawOptions.length > 0 && !rawOptions.every((o) => /^[A-E1-5]$/i.test(o));
    const optKeys = ["option_a", "option_b", "option_c", "option_d", "option_e"];
    const parsedOptions: ParsedOption[] = [];

    for (let i = 0; i < optKeys.length; i++) {
      const textVal = q[optKeys[i]];
      if (textVal !== undefined && textVal !== null && String(textVal).trim() !== "") {
        const defaultLetter = String.fromCharCode(65 + i); // A, B, C, D, E
        const label = isDigits && rawOptions[i] ? rawOptions[i] : defaultLetter;
        let value = defaultLetter;
        if (isFullText) {
          value = String(textVal).trim();
        } else if (isDigits && rawOptions[i]) {
          value = rawOptions[i];
        } else if (rawOptions[i]) {
          value = rawOptions[i];
        }
        parsedOptions.push({
          value,
          label,
          text: String(textVal).trim(),
        });
      }
    }

    let sourceStem = (q.stem || remainingBody).replace(/\r\n/g, "\n").trimStart();
    if (explicitPassage && sourceStem.startsWith(explicitPassage)) {
      sourceStem = sourceStem.slice(explicitPassage.length).trimStart();
    }
    const { passage: pPassage, remainingBody: pBody } = extractPassage(sourceStem, q.number);
    const cleanStem = normalizeUnderlinesAndQuotes(pBody || q.stem || cleanedBody);
    return finalizeParsedQuestion(q, {
      passage: explicitPassage || pPassage || passage,
      stem: cleanStem,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    });
  }

  // Check if rawOptions already contain full text (not just single letter/digit label like 'A', '1')
  const isLabelOnly = rawOptions.every((o) => /^[A-E1-5]$/i.test(o));

  if (!isLabelOnly) {
    // Options already contain complete text (e.g. APCS or formatted items)
    const parsedOptions: ParsedOption[] = rawOptions.map((opt, idx) => {
      const defaultLabel = String.fromCharCode(65 + idx); // A, B, C...
      return {
        value: opt,
        label: defaultLabel,
        text: opt,
      };
    });

    return finalizeParsedQuestion(q, {
      passage,
      stem: cleanedBody,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    });
  }

  // Options are single labels like ['A', 'B', 'C', 'D'] or ['1', '2', '3', '4', '5']
  // Attempt to locate and split options from cleanedBody sequentially
  const matchedPositions: { start: number; end: number; label: string }[] = [];
  let searchFrom = 0;

  for (const label of rawOptions) {
    // Style 1: paren (A), （A）, (1), （1） - parentheses are self-delimited
    const parenPat = new RegExp(`[（(]\\s*${escapeRegex(label)}\\s*[）)]`, "i");
    const sub = cleanedBody.slice(searchFrom);
    const mParen = parenPat.exec(sub);

    if (mParen) {
      const start = searchFrom + mParen.index;
      const end = start + mParen[0].length;
      matchedPositions.push({ start, end, label });
      searchFrom = end;
      continue;
    }

    // Style 2: dot A., A、, 1. - requires boundary before label
    const dotPat = new RegExp(`(?:^|[\\s\\n，,。；;：:\\)）\\]])${escapeRegex(label)}[.．、]`, "i");
    const mDot = dotPat.exec(sub);
    if (mDot) {
      const prefixOffset = mDot[0].search(new RegExp(`${escapeRegex(label)}[.．、]`, "i"));
      const start = searchFrom + mDot.index + (prefixOffset > 0 ? prefixOffset : 0);
      const end = searchFrom + mDot.index + mDot[0].length;
      matchedPositions.push({ start, end, label });
      searchFrom = end;
      continue;
    }

    break;
  }

  // Verify that all options were found in strictly ascending order
  const allFound = matchedPositions.length === rawOptions.length;
  let strictlyAscending = allFound;
  if (allFound) {
    for (let i = 0; i < matchedPositions.length - 1; i++) {
      if (matchedPositions[i].start >= matchedPositions[i + 1].start) {
        strictlyAscending = false;
        break;
      }
    }
  }

  if (allFound && strictlyAscending) {
    const stem = cleanedBody.slice(0, matchedPositions[0].start).trim();
    const parsedOptions: ParsedOption[] = [];

    for (let i = 0; i < matchedPositions.length; i++) {
      const cur = matchedPositions[i];
      const nextStart = i + 1 < matchedPositions.length ? matchedPositions[i + 1].start : cleanedBody.length;
      let optContent = cleanedBody.slice(cur.end, nextStart).trim();
      if (i === matchedPositions.length - 1) {
        optContent = optContent.replace(/[。．]\s*[A-E]{1,5}\s*$/, "").trim();
      }

      parsedOptions.push({
        value: cur.label,
        label: cur.label,
        text: optContent || cur.label,
      });
    }

    return finalizeParsedQuestion(q, {
      passage,
      stem: stem || cleanedBody,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    });
  }

  // Fallback: If option body extraction could not cleanly split without ambiguity,
  // preserve entire body as stem and provide label-based options, avoiding content loss.
  const fallbackOptions: ParsedOption[] = rawOptions.map((lbl) => ({
    value: lbl,
    label: lbl,
    text: lbl,
  }));

  return finalizeParsedQuestion(q, {
    passage,
    stem: cleanedBody,
    options: fallbackOptions,
    interactionKind,
    isChoice: true,
    rawOptions,
  });
}

function finalizeParsedQuestion(q: QuestionData, parsed: ParsedQuestion): ParsedQuestion {
  const displayStem = formatStemWithIdeCode(q, parsed.stem);
  const options = parsed.options.map((opt) => {
    const formatted = formatOptionWithIdeCode(q, opt.text);
    return formatted !== opt.text ? { ...opt, displayText: formatted } : opt;
  });
  return {
    ...parsed,
    ...(displayStem !== parsed.stem ? { displayStem } : {}),
    options,
  };
}

/**
 * Expand inline Python statements separated by `;` or single-line block headers (`for ...:`, `while ...:`, `if ...:`)
 * into properly line-broken and 4-space indented multi-line Python code.
 */
export function expandPythonStatements(rawCode: string, baseIndent = 0): string {
  const rawLines = rawCode.replace(/\r\n/g, "\n").split("\n");
  if (rawLines.length > 1) {
    const expandedMulti: string[] = [];
    for (const rawLine of rawLines) {
      const leading = rawLine.match(/^( *)/)?.[1].length || 0;
      const trimmed = rawLine.trim();
      if (!trimmed) {
        expandedMulti.push("");
        continue;
      }
      if (trimmed.includes(";") || /^(?:for|while|if|elif|else|def)\b[^:]*:\s*\S+/.test(trimmed)) {
        expandedMulti.push(expandSingleLinePython(trimmed, Math.floor(leading / 4)));
      } else {
        expandedMulti.push(rawLine);
      }
    }
    return expandedMulti.join("\n");
  }
  return expandSingleLinePython(rawCode.trim(), baseIndent);
}

function expandSingleLinePython(line: string, indentLevel: number): string {
  const pad = "    ".repeat(indentLevel);
  const headerMatch = line.match(/^((?:for|while|if|elif|def)\s+[^:]+|else):\s*(.+)$/);
  if (headerMatch) {
    const header = headerMatch[1].trim();
    const rest = headerMatch[2].trim();
    return `${pad}${header}:\n${expandSingleLinePython(rest, indentLevel + 1)}`;
  }
  const statements = line
    .split(";")
    .map((s) => s.trim())
    .filter(Boolean);
  if (statements.length > 1) {
    return statements.map((stmt) => expandSingleLinePython(stmt, indentLevel)).join("\n");
  }
  return `${pad}${line}`;
}

function isApcsQuestion(q: QuestionData, stem: string): boolean {
  if (q.subject === "APCS") return true;
  if (typeof q.source_id === "string" && q.source_id.toLowerCase().startsWith("apcs")) return true;
  if (typeof q.id === "string" && q.id.toLowerCase().startsWith("apcs")) return true;
  if (/執行(?:下列)?\s*Python|執行下列程式碼/.test(stem)) return true;
  return false;
}

/**
 * Format APCS question stems that contain code into structured prompt + fenced IDE code block
 * so line breaks, indentation, and statement boundaries are unambiguously visible.
 */
export function formatStemWithIdeCode(q: QuestionData, cleanStem: string): string {
  if (!cleanStem || cleanStem.includes("```")) {
    return cleanStem;
  }
  if (!isApcsQuestion(q, cleanStem)) {
    return cleanStem;
  }

  const trimmed = cleanStem.trim();

  // Pattern 1: "執行 Python：x = 3; y = 5; x, y = y, x + y。最後 x 與 y 分別為何？"
  const inlineExecMatch = trimmed.match(/^執行\s*Python\s*[：:]\s*([^。]+)。\s*(.+)$/);
  if (inlineExecMatch) {
    const code = expandPythonStatements(inlineExecMatch[1]);
    const questionTail = inlineExecMatch[2].trim();
    return `執行下列 Python 程式後，${questionTail}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 2: "若 n=37，依序執行 while n > 0: n //= 2; count += 1（count 初值為 0），最後 count 為何？"
  const inlineWhileMatch = trimmed.match(
    /^若\s*([a-zA-Z_]\w*\s*=\s*[^，,]+)[，,]\s*依序執行\s*(while\s+[^（(]+)(?:[（(]([^）)]*)[）)])?[，,]\s*(.+)$/
  );
  if (inlineWhileMatch) {
    const initAssign = inlineWhileMatch[1].trim().replace(/\s*=\s*/, " = ");
    const loopCode = inlineWhileMatch[2].trim();
    const noteText = inlineWhileMatch[3] || "";
    const questionTail = inlineWhileMatch[4].trim();
    const initLines = [initAssign];
    const extraInitMatch = noteText.match(/([a-zA-Z_]\w*)\s*初值為\s*(\d+)/);
    if (extraInitMatch) {
      initLines.push(`${extraInitMatch[1]} = ${extraInitMatch[2]}`);
    }
    const expandedLoop = expandPythonStatements(loopCode);
    const fullCode = [...initLines, expandedLoop].join("\n");
    return `執行下列 Python 程式後，${questionTail}\n\`\`\`python\n${fullCode}\n\`\`\``;
  }

  // Pattern 3: "程式要判斷整數 n 是否為閏年。下列哪個條件正確？"
  if (trimmed.includes("判斷整數 n 是否為閏年")) {
    const code = ["if <條件>:", "    is_leap = True", "else:", "    is_leap = False"].join("\n");
    return `${trimmed}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 4: "陣列 a=[4,1,7,1,9]。執行 a[1:4] = reversed(a[1:4]) 後，a 為何？"
  const arrayExecMatch = trimmed.match(/^陣列\s*(a\s*=\s*\[[^\]]+\])\s*。\s*執行\s*(.+?)\s*後[，,]\s*(.+)$/);
  if (arrayExecMatch) {
    const initLine = arrayExecMatch[1].replace(/\s*=\s*/, " = ");
    const stmtLine = expandPythonStatements(arrayExecMatch[2]);
    const questionTail = arrayExecMatch[3].trim();
    return `執行下列 Python 程式後，${questionTail}\n\`\`\`python\n${initLine}\n${stmtLine}\n\`\`\``;
  }

  // Pattern 5: "字串 s='APCS2026'。s[1::2] 的結果為何？"
  const strSliceMatch = trimmed.match(/^字串\s*(s\s*=\s*'[^']+'|s\s*=\s*"[^"]+")\s*。\s*([a-zA-Z_]\w*\[[^\]]+\])\s*的結果為何？$/);
  if (strSliceMatch) {
    const initLine = strSliceMatch[1].replace(/\s*=\s*/, " = ");
    const sliceExpr = strSliceMatch[2].trim();
    return `執行下列 Python 程式後，\`${sliceExpr}\` 的結果為何？\n\`\`\`python\n${initLine}\nresult = ${sliceExpr}\n\`\`\``;
  }

  // Pattern 6: Binary search closed interval [lo, hi] with mid=(lo+hi)//2
  if (trimmed.includes("閉區間 [lo, hi]") && trimmed.includes("mid=(lo+hi)//2")) {
    const code = [
      "lo, hi = 0, 1023",
      "while lo <= hi:",
      "    mid = (lo + hi) // 2",
      "    if a[mid] == target:",
      "        break",
      "    elif a[mid] < target:",
      "        lo = mid + 1",
      "    else:",
      "        hi = mid - 1",
    ].join("\n");
    return `${trimmed}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 7: Stack push/pop sequence "依序對空堆疊執行 push(2)、push(5)、pop()、push(7)、pop()。兩次 pop 的值依序為何？"
  const stackMatch = trimmed.match(/^依序對空堆疊執行\s*((?:(?:push|pop)\([^)]*\)[、，,\s]*)+)。\s*(.+)$/);
  if (stackMatch) {
    const ops = stackMatch[1]
      .split(/[、，,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    const questionTail = stackMatch[2].trim();
    return `依序對空堆疊執行下列操作，${questionTail}\n\`\`\`python\n${ops.join("\n")}\n\`\`\``;
  }

  // Pattern 8: Recursive function "函式 f(n)：若 n<=1 回傳 1，否則回傳 n*f(n-1)。f(5) 為何？"
  const recFuncMatch = trimmed.match(
    /^函式\s*([a-zA-Z_]\w*\([^)]+\))\s*[：:]\s*若\s*([^\s]+)\s*回傳\s*([^，,]+)[，,]\s*否則回傳\s*([^。]+)。\s*(.+)$/
  );
  if (recFuncMatch) {
    const sig = recFuncMatch[1].trim();
    const cond = recFuncMatch[2].trim();
    const baseVal = recFuncMatch[3].trim();
    const recVal = recFuncMatch[4].trim();
    const questionTail = recFuncMatch[5].trim();
    const callExpr = questionTail.match(/^([a-zA-Z_]\w*\([^)]+\))/)?.[1];
    const codeLines = [
      `def ${sig}:`,
      `    if ${cond}:`,
      `        return ${baseVal}`,
      `    return ${recVal}`,
    ];
    if (callExpr) {
      codeLines.push("", callExpr);
    }
    return `執行下列 Python 函式後，${questionTail}\n\`\`\`python\n${codeLines.join("\n")}\n\`\`\``;
  }

  // Pattern 9: 0/1 knapsack 1D DP "0/1 背包以一維 dp[w] 更新時，容量 w 應採何種順序？"
  if (trimmed.includes("0/1 背包以一維 dp[w] 更新")) {
    const code = [
      "for weight, value in items:",
      "    for w in <容量更新順序>:",
      "        dp[w] = max(dp[w], dp[w - weight] + value)",
    ].join("\n");
    return `${trimmed}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 10: Fibonacci recurrence "費氏數列 F(0)=0、F(1)=1、F(n)=F(n-1)+F(n-2)。F(8) 為何？"
  if (trimmed.includes("F(0)=0") && trimmed.includes("F(n)=F(n-1)+F(n-2)")) {
    const code = [
      "def F(n):",
      "    if n == 0:",
      "        return 0",
      "    if n == 1:",
      "        return 1",
      "    return F(n - 1) + F(n - 2)",
    ].join("\n");
    return `${trimmed}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 11: Nested loops "兩層迴圈：for i in range(n): for j in range(i): work()。work() 為 O(1)，總複雜度為何？"
  const nestedLoopMatch = trimmed.match(/^兩層迴圈\s*[：:]\s*(for\s+[^。]+)。\s*(.+)$/);
  if (nestedLoopMatch) {
    const code = expandPythonStatements(nestedLoopMatch[1]);
    const questionTail = nestedLoopMatch[2].trim();
    return `執行下列兩層迴圈（${questionTail}\n\`\`\`python\n${code}\n\`\`\``.replace(
      /（work\(\)\s*為\s*O\(1\)[，,]\s*總複雜度為何？/,
      "其中 `work()` 為 O(1)），總時間複雜度為何？"
    );
  }

  // Pattern 12: Prefix sum "陣列 [3,1,4,1,5] 的前綴和 P[0]=0，P[i+1]=P[i]+a[i]。索引 1 到 3（含）的區間和為何？"
  const prefixSumMatch = trimmed.match(/^陣列\s*(\[[^\]]+\])\s*的前綴和\s*P\[0\]=0[，,]\s*P\[i\+1\]=P\[i\]\+a\[i\]。\s*(.+)$/);
  if (prefixSumMatch) {
    const arrLiteral = prefixSumMatch[1].replace(/,/g, ", ");
    const questionTail = prefixSumMatch[2].trim();
    const code = [
      `a = ${arrLiteral}`,
      "P = [0] * (len(a) + 1)",
      "for i in range(len(a)):",
      "    P[i + 1] = P[i] + a[i]",
    ].join("\n");
    return `陣列 \`a\` 與前綴和 \`P\` 定義如下，${questionTail}\n\`\`\`python\n${code}\n\`\`\``;
  }

  // Pattern 13: Multi-line stem where line 1 is prompt and subsequent lines are code
  // e.g. "執行下列 Python 程式後，s 為何？\ns = 0\nfor i in range(1, 6):\n    s += i * i"
  const lines = trimmed.split("\n");
  if (lines.length >= 2) {
    const firstCodeIdx = lines.findIndex((line, idx) => idx > 0 && looksLikeCodeLine(line));
    if (firstCodeIdx > 0) {
      const promptPart = lines.slice(0, firstCodeIdx).join("\n").trim();
      const rawCodePart = lines.slice(firstCodeIdx).join("\n");
      const expandedCode = expandPythonStatements(rawCodePart);
      return `${promptPart}\n\`\`\`python\n${expandedCode}\n\`\`\``;
    }
  }

  return cleanStem;
}

function looksLikeCodeLine(line: string): boolean {
  const t = line.trim();
  if (!t) return false;
  if (/^(?:def|for|while|if|elif|else|return|print|import|from|class|void|int|char)\b/.test(t)) return true;
  if (/^[a-zA-Z_]\w*(?:\s*,\s*[a-zA-Z_]\w*)*\s*(?:=|\+=|-=|\*=|\/\/=|%=)/.test(t)) return true;
  if (/^ {2,}\S/.test(line)) return true;
  return false;
}

export function formatOptionWithIdeCode(q: QuestionData, text: string): string {
  if (!text || text.includes("`")) return text;
  if (q.subject !== "APCS" && !(typeof q.source_id === "string" && q.source_id.startsWith("apcs"))) {
    return text;
  }
  const t = text.trim();
  if (t.includes("\n") && looksLikeCodeLine(t.split("\n")[0])) {
    return `\`\`\`python\n${expandPythonStatements(t)}\n\`\`\``;
  }
  // Single-line code expression or literal option in APCS
  if (
    /^(?:[a-zA-Z_]\w*\s*%\s*\d+|\[[^\]]+\]|'[^']+'|"[^"]+"|[a-zA-Z_]\w*=\d+[，,]\s*[a-zA-Z_]\w*=\d+|O\([^)]+\))$/.test(
      t
    )
  ) {
    return `\`${t}\``;
  }
  return text;
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
