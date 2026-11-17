import { test, expect } from "@playwright/test";
import {
  determineInteractionKind,
  normalizeUnderlinesAndQuotes,
  extractPassage,
  parseQuestion,
  expandPythonStatements,
  formatStemWithIdeCode,
} from "../../src/presentation";

test.describe("Presentation adapter unit tests", () => {
  test("separates stem and options when options are in body", () => {
    const q = {
      kind: "single",
      body: "下列何者為正確的實驗步驟？\n(A) 倒入燒杯加熱\n(B) 靜置五分鐘\n(C) 進行過濾\n(D) 秤重記錄",
      options: ["A", "B", "C", "D"],
    };
    const parsed = parseQuestion(q);
    expect(parsed.interactionKind).toBe("single");
    expect(parsed.stem).toBe("下列何者為正確的實驗步驟？");
    expect(parsed.options).toHaveLength(4);
    expect(parsed.options[0]).toEqual({
      value: "A",
      label: "A",
      text: "倒入燒杯加熱",
    });
    expect(parsed.options[3]).toEqual({
      value: "D",
      label: "D",
      text: "秤重記錄",
    });
    // Ensure options are NOT in stem anymore
    expect(parsed.stem).not.toContain("(A)");
    expect(parsed.stem).not.toContain("倒入燒杯加熱");
  });

  test("handles APCS style questions with already complete option texts", () => {
    const q = {
      kind: "single",
      body: "執行下列程式碼片段後，輸出為何？\nx = 3; y = 5;",
      options: ["x=3，y=8", "x=5，y=8", "x=5，y=5", "x=8，y=5"],
    };
    const parsed = parseQuestion(q);
    expect(parsed.interactionKind).toBe("single");
    expect(parsed.stem).toContain("x = 3; y = 5;");
    expect(parsed.options).toHaveLength(4);
    expect(parsed.options[0].value).toBe("x=3，y=8");
    expect(parsed.options[0].text).toBe("x=3，y=8");
  });

  test("distinguishes multiple choice and single choice", () => {
    expect(determineInteractionKind("single", "題幹")).toBe("single");
    expect(determineInteractionKind("multiple", "複選題幹")).toBe("multiple");
    expect(determineInteractionKind("written", "計算下列之值：\nx = _______")).toBe("fill");
    expect(determineInteractionKind("written", "請詳細申論說明其原因及影響。")).toBe("essay");
  });

  test("converts emphasis underlines to quotes but strictly preserves fill-in blanks", () => {
    const textWithEmphasis = "這是一個<u>關鍵觀念</u>，請根據<ins>重點名詞</ins>作答。";
    const converted = normalizeUnderlinesAndQuotes(textWithEmphasis);
    expect(converted).toContain("「關鍵觀念」");
    expect(converted).toContain("「重點名詞」");

    // Fill in the blank underline must NOT be converted
    const textWithBlank = "若方程式之解為 x = _______ ，則其倒數為 ______。";
    const blankPreserved = normalizeUnderlinesAndQuotes(textWithBlank);
    expect(blankPreserved).toBe("若方程式之解為 x = _______ ，則其倒數為 ______。");
  });

  test("extracts reading passage and binds to target question", () => {
    const textWithPassage =
      "第 15-16 題為閱讀題組。請閱讀甲文與乙文，回答第15-16題。\n這是很長的文章甲與文章乙。\n\n15. 根據甲文所述，下列何者正確？\n(A)選項一\n(B)選項二";
    const { passage, remainingBody } = extractPassage(textWithPassage);
    expect(passage).toBeTruthy();
    expect(passage).toContain("第 15-16 題為閱讀題組");
    expect(passage).toContain("這是很長的文章甲與文章乙。");
    expect(remainingBody).toContain("15. 根據甲文所述，下列何者正確？");
    expect(remainingBody).not.toContain("第 15-16 題為閱讀題組");
  });

  test("parses math question 1 options correctly", () => {
    const q = {
      kind: "single",
      body: "1. 設 a = cos1 ， b = cos 2 ， c = cos3 ， d = sin 4 ， e = sin 5 ，則這五個數的中位數為\n(1) a (2) b (3) c (4) d (5) e",
      options: ["1", "2", "3", "4", "5"],
    };
    const parsed = parseQuestion(q);
    expect(parsed.options).toHaveLength(5);
    expect(parsed.options[0]).toEqual({ value: "1", label: "1", text: "a" });
    expect(parsed.options[1]).toEqual({ value: "2", label: "2", text: "b" });
    expect(parsed.stem).not.toContain("(1)");
    expect(parsed.stem).toBe("1. 設 a = cos1 ， b = cos 2 ， c = cos3 ， d = sin 4 ， e = sin 5 ，則這五個數的中位數為");
  });
});

test('explicit bound passage is displayed with a separate structured stem',()=>{
 const q={kind:'single',number:'50',passage_text:'依圖判讀。\n承接前題：A 區在 a1，B 區在 b2。',
  body:'依圖判讀。\n承接前題：A 區在 a1，B 區在 b2。\n50. 哪一區較強？\n(A)A 區\n(B)B 區',
  stem:'哪一區較強？',options:['A','B'],option_a:'A 區',option_b:'B 區'};
 const parsed=parseQuestion(q);
 expect(parsed.passage).toBe(q.passage_text);
 expect(parsed.stem).toBe('哪一區較強？');
 expect(parsed.options.map(o=>o.text)).toEqual(['A 區','B 區']);
});

test('explicit passage is removed from fallback body exactly once across CRLF',()=>{
 const parsed=parseQuestion({kind:'single',number:3,passage_text:'第一行。\n第二行。',
  body:'第一行。\r\n第二行。\r\n3. 何者符合圖示？\r\n(A)是\r\n(B)否',options:['A','B']});
 expect(parsed.passage).toBe('第一行。\n第二行。');
 expect(parsed.stem).toContain('何者符合圖示');
 expect(parsed.stem).not.toContain('第一行');
 expect(parsed.options.map(o=>o.text)).toEqual(['是','否']);
});

test('written questions retain explicit shared context without duplicating it in the prompt',()=>{
 const parsed=parseQuestion({kind:'written',passage_text:'請依資料作答。',body:'請依資料作答。\n解釋此現象。',options:[]});
 expect(parsed.passage).toBe('請依資料作答。');
 expect(parsed.stem).toBe('解釋此現象。');
});

test('formats APCS code questions into multi-line IDE code blocks with clear line breaks and indentation', () => {
  expect(expandPythonStatements('x = 3; y = 5; x, y = y, x + y')).toBe('x = 3\ny = 5\nx, y = y, x + y');
  expect(expandPythonStatements('while n > 0: n //= 2; count += 1')).toBe('while n > 0:\n    n //= 2\n    count += 1');
  expect(expandPythonStatements('for i in range(n): for j in range(i): work()')).toBe(
    'for i in range(n):\n    for j in range(i):\n        work()'
  );

  const qWhile = parseQuestion({
    subject: 'APCS',
    source_id: 'apcs-study-v1-03',
    kind: 'single',
    body: '若 n=37，依序執行 while n > 0: n //= 2; count += 1（count 初值為 0），最後 count 為何？\n(A) 5\n(B) 6\n(C) 7\n(D) 37',
    options: ['A', 'B', 'C', 'D'],
  });
  expect(qWhile.displayStem).toContain('```python\nn = 37\ncount = 0\nwhile n > 0:\n    n //= 2\n    count += 1\n```');

  const qFor = parseQuestion({
    subject: 'APCS',
    source_id: 'apcs-study-v1-02',
    kind: 'single',
    body: '執行下列 Python 程式後，s 為何？\ns = 0\nfor i in range(1, 6):\n    s += i * i\n(A) 15\n(B) 30\n(C) 55\n(D) 91',
    options: ['A', 'B', 'C', 'D'],
  });
  expect(qFor.displayStem).toContain('```python\ns = 0\nfor i in range(1, 6):\n    s += i * i\n```');

  const qNested = formatStemWithIdeCode(
    { subject: 'APCS', kind: 'single', body: '' },
    '兩層迴圈：for i in range(n): for j in range(i): work()。work() 為 O(1)，總複雜度為何？'
  );
  expect(qNested).toContain('```python\nfor i in range(n):\n    for j in range(i):\n        work()\n```');
});
