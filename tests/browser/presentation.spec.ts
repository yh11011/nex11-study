import { test, expect } from "@playwright/test";
import {
  determineInteractionKind,
  normalizeUnderlinesAndQuotes,
  extractPassage,
  parseQuestion,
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
