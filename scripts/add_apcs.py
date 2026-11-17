#!/usr/bin/env python3
"""Add original, deterministic APCS-style exercises to Study's catalog."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/catalog.json"

QUESTIONS = [
    ("程式識讀", "執行 Python：x = 3; y = 5; x, y = y, x + y。最後 x 與 y 分別為何？",
     ["x=3，y=8", "x=5，y=8", "x=5，y=5", "x=8，y=5"], 1,
     "多重指定會先計算右側舊值，因此 x=5、y=3+5=8。"),
    ("程式識讀", "執行下列 Python 程式後，s 為何？\ns = 0\nfor i in range(1, 6):\n    s += i * i",
     ["15", "30", "55", "91"], 2, "1²+2²+3²+4²+5²=55。"),
    ("條件與迴圈", "若 n=37，依序執行 while n > 0: n //= 2; count += 1（count 初值為 0），最後 count 為何？",
     ["5", "6", "7", "37"], 1, "37→18→9→4→2→1→0，共執行 6 次。"),
    ("條件與迴圈", "程式要判斷整數 n 是否為閏年。下列哪個條件正確？",
     ["n % 4 == 0", "n % 400 == 0 or (n % 4 == 0 and n % 100 != 0)", "n % 100 != 0", "n % 4 == 0 and n % 400 == 0"], 1,
     "公元年可被 400 整除，或可被 4 整除但不可被 100 整除時為閏年。"),
    ("陣列與字串", "陣列 a=[4,1,7,1,9]。執行 a[1:4] = reversed(a[1:4]) 後，a 為何？",
     ["[4,7,1,1,9]", "[9,1,7,1,4]", "[4,1,7,1,9]", "[4,9,1,7,1]"], 2,
     "索引 1 到 3 的 [1,7,1] 反轉後相同；此題答案仍是 [4,1,7,1,9]。"),
    ("陣列與字串", "字串 s='APCS2026'。s[1::2] 的結果為何？",
     ["'PS06'", "'AS22'", "'PCS2026'", "'APCS'"], 0, "由索引 1 起每隔一個字元，取得 P、S、0、6。"),
    ("陣列與字串", "要在線性時間內找出長度 n 陣列的最大值與最小值，最合適的作法是？",
     ["先完整排序", "走訪一次並同時維護最大與最小值", "對每個元素再走訪全陣列", "列舉所有子陣列"], 1,
     "單次走訪為 O(n)，不需要 O(n log n) 的排序。"),
    ("排序與搜尋", "在含 1024 個相異整數的升冪陣列中搜尋既有元素。使用閉區間 [lo, hi]，初值為 [0, 1023]，每輪取 mid=(lo+hi)//2，檢查中間元素後排除 mid，直到找到目標。最壞情況需檢查幾個中間元素？",
     ["11", "32", "512", "1024"], 0, "搜尋最大元素時依序檢查索引 511、767、895、959、991、1007、1015、1019、1021、1022、1023，共 11 次。"),
    ("排序與搜尋", "下列排序中，哪一種在一般實作下可保證最壞時間複雜度 O(n log n)？",
     ["氣泡排序", "選擇排序", "合併排序", "插入排序"], 2, "合併排序每層合併 O(n)，共有 O(log n) 層。"),
    ("排序與搜尋", "要在排序陣列 [1,2,2,2,5] 找到第一個不小於 2 的位置，結果索引（從 0 起）為何？",
     ["0", "1", "2", "3"], 1, "lower_bound 回傳第一個值 >= 2 的位置，即索引 1。"),
    ("堆疊與佇列", "依序對空堆疊執行 push(2)、push(5)、pop()、push(7)、pop()。兩次 pop 的值依序為何？",
     ["2、5", "5、7", "5、2", "7、5"], 1, "堆疊後進先出，先彈出 5，再彈出 7。"),
    ("堆疊與佇列", "廣度優先搜尋（BFS）為了依距離逐層處理節點，主要使用哪種資料結構？",
     ["堆疊", "佇列", "最小堆", "雜湊集合"], 1, "FIFO 佇列讓先發現的節點先被展開。"),
    ("堆疊與佇列", "檢查只含 ()[]{} 的括號字串是否合法，最適合使用哪種資料結構？",
     ["堆疊", "佇列", "聯集集合", "鄰接矩陣"], 0, "遇左括號入堆疊，右括號需與堆疊頂端配對。"),
    ("遞迴與函式", "函式 f(n)：若 n<=1 回傳 1，否則回傳 n*f(n-1)。f(5) 為何？",
     ["15", "24", "120", "720"], 2, "此遞迴定義為階乘，5!=120。"),
    ("遞迴與函式", "二分搜尋遞迴版每次把問題規模減半，其遞迴深度的數量級為何？",
     ["O(1)", "O(log n)", "O(n)", "O(n²)"], 1, "連續除以 2，約 log₂n 次後到達基本情況。"),
    ("圖論", "無權圖中要找起點到所有節點的最少邊數，應優先使用哪個演算法？",
     ["深度優先搜尋", "廣度優先搜尋", "拓樸排序", "最小生成樹"], 1, "BFS 逐層探索，可得到無權圖最短邊數。"),
    ("圖論", "一個有 n 個頂點、n-1 條邊的無向圖，還需滿足何條件才能確定是一棵樹？",
     ["每點度數相同", "圖是連通的", "存在負權邊", "每點都有自環"], 1, "無向圖連通且邊數為 n-1，等價於樹。"),
    ("圖論", "有向無環圖（DAG）一定可以進行哪一種排列？",
     ["拓樸排序", "歐拉迴路", "負環偵測", "完全匹配"], 0, "DAG 必存在拓樸序；有環時則不存在。"),
    ("貪心演算法", "給定長度皆大於零、無權重的半開區間 [開始, 結束)，要選最多個互不重疊區間。每步只考慮與已選區間相容的候選者，標準貪心策略選哪個？",
     ["開始最早", "長度最短", "結束最早", "權重最大"], 2, "選結束最早者，能保留最多後續可用時間。"),
    ("動態規劃", "0/1 背包以一維 dp[w] 更新時，容量 w 應採何種順序？",
     ["由小到大", "由大到小", "隨機", "只更新偶數"], 1, "由大到小可避免同一物品在同一輪被重複使用。"),
    ("動態規劃", "費氏數列 F(0)=0、F(1)=1、F(n)=F(n-1)+F(n-2)。F(8) 為何？",
     ["13", "21", "34", "55"], 1, "序列為 0,1,1,2,3,5,8,13,21。"),
    ("時間複雜度", "兩層迴圈：for i in range(n): for j in range(i): work()。work() 為 O(1)，總複雜度為何？",
     ["O(log n)", "O(n)", "O(n log n)", "O(n²)"], 3, "執行次數為 0+1+…+(n-1)=n(n-1)/2。"),
    ("時間複雜度", "若演算法的工作量恰為 T(n)=c n log₂n，其中 c 為固定正數、n≥1024，當 n 加倍時，工作量的描述何者正確？",
     ["維持不變", "約略超過兩倍", "固定變成四倍", "固定變成八倍"], 1,
     "比值為 2n log(2n)/(n log n)=2(1+1/log₂n)，略高於兩倍。"),
    ("前綴和", "陣列 [3,1,4,1,5] 的前綴和 P[0]=0，P[i+1]=P[i]+a[i]。索引 1 到 3（含）的區間和為何？",
     ["5", "6", "8", "9"], 1, "a[1]+a[2]+a[3]=1+4+1=6，也可算 P[4]-P[1]。"),
]


def main():
    catalog = json.loads(CATALOG.read_text())
    catalog["questions"] = [q for q in catalog["questions"] if not q.get("source_id", "").startswith("apcs-study-v1-")]
    catalog["papers"] = [p for p in catalog["papers"] if p.get("paper") != "apcs-study-original-v1"]
    additions = []
    for index, item in enumerate(QUESTIONS, 1):
        concept, body, options, correct_index, answer = item
        fingerprint = hashlib.sha256((concept + body + "|".join(options)).encode()).hexdigest()
        additions.append({
            "source_id": f"apcs-study-v1-{index:02d}", "subject": "APCS", "year": 0,
            "number": str(index), "kind": "single", "concept": concept,
            "body": body, "options": options, "correct": [options[correct_index]],
            "answer": answer, "images": [], "answer_images": [], "page": 0,
            "source": "Study 原創 APCS 類型練習 v1", "source_commit": "study-authored-v1",
            "source_sha256": fingerprint, "answer_page": [], "status": "ready", "issue": "",
            "review": {"content": "人工編寫與核對", "answer": "固定答案規則判分", "concept": concept},
        })
    catalog["questions"].extend(additions)
    catalog["papers"].append({"paper": "apcs-study-original-v1", "source": "Study 原創 APCS 類型練習 v1",
                              "pdf_pages": 0, "answer_page": [], "questions": len(additions)})
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2))
    print(json.dumps({"added": len(additions), "total": len(catalog["questions"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
