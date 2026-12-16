# Canonical Paper Package JSON Schema

Every exam paper imported via `scripts/bank_cli.py` uses this normalized JSON structure so that `exam_papers`, `question_passages`, `question_catalog`, `question_versions`, `taxonomy_tags`, and `question_fts` stay consistent across all tracks (`term`, `gsat`, `apcs`, `motorcycle`).

## Top-Level Structure

```json
{
  "paper": {
    "id": "gsat-114-math-a",
    "track": "gsat",
    "title": "114 學年度學科能力測驗 · 數學 A",
    "subject": "數學 A",
    "year": 114,
    "semester": 0,
    "exam_no": 0,
    "variant": "",
    "language": "",
    "visibility": "public",
    "owner_user_id": "1",
    "source_filename": "試題內容.pdf",
    "source_sha256": "<64-hex-sha256>"
  },
  "passages": [
    {
      "id": "gsat-114-math-a-p18-20",
      "header": "第 18 至 20 題為題組",
      "content_md": "坐標空間中有三點 $A(1,0,0)$、$B(0,2,0)$、$C(0,0,3)$…",
      "figures": []
    }
  ],
  "questions": [
    {
      "source_id": "gsat-114-math-a-1",
      "paper_order": 1,
      "slot_key": "q-01",
      "display_number": "1",
      "section_title": "第壹部分、選擇（填）題 · 單選題",
      "question_type": "單選題",
      "interaction_kind": "single",
      "stem": "不透明袋中有藍、綠色球各若干顆…試問 $k$ 值為何？",
      "choices": [
        { "label": "1", "value": "1", "text": "$2$" },
        { "label": "2", "value": "2", "text": "$3$" },
        { "label": "3", "value": "3", "text": "$4$" },
        { "label": "4", "value": "4", "text": "$5$" },
        { "label": "5", "value": "5", "text": "$6$" }
      ],
      "correct": ["5"],
      "answer": "5",
      "explanation": "",
      "grading": "auto",
      "difficulty": 2,
      "concept": "排列組合與機率",
      "passage_id": null,
      "images": [],
      "visual_materials": [],
      "status": "ready"
    }
  ]
}
```

## Field Rules by `interaction_kind`

| `interaction_kind` | `question_type` | `grading` | `choices` | `correct` | `answer` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `"single"` | `"單選題"` | `"auto"` | 2–5 items (`A..E` or `1..5`) | `["C"]` (len 1) | `"C"` |
| `"multiple"` | `"多選題"` | `"auto"` | 4–5 items (`A..E` or `1..5`) | `["B", "D"]` | `"BD"` |
| `"fill"` | `"選填題"` | `"auto"` or `"self"` | `[]` | `[]` | Exact string, e.g. `"-3"` or `"910"` |
| `"essay"` | `"非選題"` | `"self"` | `[]` | `[]` | Official rubric / reference solution |

## Figure Attachment Proof (`visual_materials`)

When `images` is non-empty (only for questions requiring a pure diagram/chart/graph):
- Files must reside in `data/rendered/` as flat PNG filenames (`figure-<24hex>.png`).
- `visual_materials` must contain matching crop provenance:
  ```json
  {
    "file": "figure-a1b2c3d4e5f6a1b2c3d4e5f6.png",
    "sha256": "<64-hex-png-sha256>",
    "source_sha256": "<64-hex-pdf-sha256>",
    "regions": [[2, 320.0, 256.0, 536.0, 385.0]],
    "verification": "source_crop"
  }
  ```
