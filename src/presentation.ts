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
}

export type InteractionKind = "single" | "multiple" | "fill" | "essay";

export interface ParsedQuestion {
  passage: string | null;
  stem: string;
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
    return {
      passage,
      stem: cleanedBody,
      options: [],
      interactionKind,
      isChoice: false,
      rawOptions,
    };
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
    return {
      passage: explicitPassage || pPassage || passage,
      stem: cleanStem,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    };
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

    return {
      passage,
      stem: cleanedBody,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    };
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

    return {
      passage,
      stem: stem || cleanedBody,
      options: parsedOptions,
      interactionKind,
      isChoice: true,
      rawOptions,
    };
  }

  // Fallback: If option body extraction could not cleanly split without ambiguity,
  // preserve entire body as stem and provide label-based options, avoiding content loss.
  const fallbackOptions: ParsedOption[] = rawOptions.map((lbl) => ({
    value: lbl,
    label: lbl,
    text: lbl,
  }));

  return {
    passage,
    stem: cleanedBody,
    options: fallbackOptions,
    interactionKind,
    isChoice: true,
    rawOptions,
  };
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
