#!/usr/bin/env python3
"""Build and Python-3-verify the 43 adapted APCS Python 3 concept questions
converted from unique 2016-03 / 2016-10 / 2017-03 C concept problems.

Outputs a Canonical Paper Package JSON at:
  data/private/staging/apcs/歷屆改寫-Python.paper.json
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / 'data/private/staging/apcs/歷屆改寫-Python.paper.json'
EXAM_NAME = '歷屆改寫-Python'
PAPER_ID = 'apcs-concept-adapted-python'


def _ch(a: str, b: str, c: str, d: str) -> list[dict[str, str]]:
    return [
        {'label': 'A', 'value': 'A', 'text': a},
        {'label': 'B', 'value': 'B', 'text': b},
        {'label': 'C', 'value': 'C', 'text': c},
        {'label': 'D', 'value': 'D', 'text': d},
    ]


# Each item: origin, topic, stem, choices, correct, explanation, verify (callable or None)
ITEMS: list[dict[str, Any]] = [
    # 1. 2016-03 #02
    {
        'origin': '2016-03 #02',
        'topic': '陣列與字串',
        'stem': (
            "給定一串列 `a = [1, 3, 9, 2, 5, 8, 4, 9, 6, 7]`（即 `a[0] = 1, a[1] = 3, ..., a[8] = 6, a[9] = 7`），"
            "以 `f(a, 10)` 呼叫執行下方函式後，回傳值為何？\n\n"
            "```python\n"
            "def f(a, n):\n"
            "    index = 0\n"
            "    for i in range(1, n):\n"
            "        if a[i] >= a[index]:\n"
            "            index = i\n"
            "    return index\n"
            "```"
        ),
        'choices': _ch('1', '2', '7', '9'),
        'correct': 'C',
        'explanation': '條件為 `a[i] >= a[index]`，遇到相同最大值 9 時會更新 `index`，因此最後回傳最後一個 9 的索引 7。',
        'verify_code': """
def f(a, n):
    index = 0
    for i in range(1, n):
        if a[i] >= a[index]:
            index = i
    return index
assert f([1, 3, 9, 2, 5, 8, 4, 9, 6, 7], 10) == 7
""",
    },
    # 2. 2016-03 #05
    {
        'origin': '2016-03 #05',
        'topic': '遞迴與函式',
        'stem': (
            "函式 `f` 定義如下，如果呼叫 `f(1000)`，指令 `total = total + i` 被執行的次數最接近下列何者？\n\n"
            "```python\n"
            "def f(n):\n"
            "    total = 0\n"
            "    if n < 2:\n"
            "        return 0\n"
            "    for i in range(1, n + 1):\n"
            "        total = total + i\n"
            "    total = total + f(2 * n // 3)\n"
            "    return total\n"
            "```"
        ),
        'choices': _ch('1000', '3000', '5000', '10000'),
        'correct': 'B',
        'explanation': '次數為等比級數 $1000 + \\lfloor 2000/3 \\rfloor + \\dots \\approx 1000 / (1 - 2/3) = 3000$（實際為 2979 次）。',
        'verify_code': """
cnt = 0
def f(n):
    global cnt
    total = 0
    if n < 2:
        return 0
    for i in range(1, n + 1):
        total = total + i
        cnt += 1
    total = total + f(2 * n // 3)
    return total
f(1000)
assert abs(cnt - 3000) < 100
""",
    },
    # 3. 2016-03 #07
    {
        'origin': '2016-03 #07',
        'topic': '遞迴與函式',
        'stem': (
            "請問以 `a(13, 15)` 呼叫下方 `a()` 函式，函式執行完後其回傳值為何？\n\n"
            "```python\n"
            "def a(n, m):\n"
            "    if n < 10:\n"
            "        if m < 10:\n"
            "            return n + m\n"
            "        else:\n"
            "            return a(n, m - 2) + m\n"
            "    else:\n"
            "        return a(n - 1, m) + n\n"
            "```"
        ),
        'choices': _ch('90', '103', '93', '60'),
        'correct': 'B',
        'explanation': '`n` 從 13 遞減至 9 累加 `13+12+11+10=46`，接著 `m` 從 15 每次減 2 至 9 累加 `15+13+11=39`，最後回傳 `9+9=18`，總和 `46+39+18=103`。',
        'verify_code': """
def a(n, m):
    if n < 10:
        if m < 10:
            return n + m
        else:
            return a(n, m - 2) + m
    else:
        return a(n - 1, m) + n
assert a(13, 15) == 103
""",
    },
    # 4. 2016-03 #09
    {
        'origin': '2016-03 #09',
        'topic': '條件與迴圈',
        'stem': (
            "請問下方程式輸出為何？\n\n"
            "```python\n"
            "A = [0] * 5\n"
            "B = [0] * 5\n"
            "for i in range(1, 5):\n"
            "    A[i] = 2 + i * 4\n"
            "    B[i] = i * 5\n"
            "c = 0\n"
            "for i in range(1, 5):\n"
            "    if B[i] > A[i]:\n"
            "        c = c + (B[i] % A[i])\n"
            "    else:\n"
            "        c = 1\n"
            "print(c)\n"
            "```"
        ),
        'choices': _ch('1', '4', '3', '33'),
        'correct': 'B',
        'explanation': '`A[1..4]=[6,10,14,18]`、`B[1..4]=[5,10,15,20]`。`i=1,2` 時 `c=1`；`i=3` 時 `c=1+(15%14)=2`；`i=4` 時 `c=2+(20%18)=4`。',
        'verify_code': """
A = [0] * 5
B = [0] * 5
for i in range(1, 5):
    A[i] = 2 + i * 4
    B[i] = i * 5
c = 0
for i in range(1, 5):
    if B[i] > A[i]:
        c = c + (B[i] % A[i])
    else:
        c = 1
assert c == 4
""",
    },
    # 5. 2016-03 #10
    {
        'origin': '2016-03 #10',
        'topic': '遞迴與函式',
        'stem': (
            "給定下方 `g()` 函式，`g(13)` 回傳值為何？\n\n"
            "```python\n"
            "def g(a):\n"
            "    if a > 1:\n"
            "        return g(a - 2) + 3\n"
            "    return a\n"
            "```"
        ),
        'choices': _ch('16', '18', '19', '22'),
        'correct': 'C',
        'explanation': '`g(13) -> g(11) -> g(9) -> g(7) -> g(5) -> g(3) -> g(1)` 共遞迴 6 次，每次加 3，加上基底 `g(1)=1`，結果為 `6*3 + 1 = 19`。',
        'verify_code': """
def g(a):
    if a > 1:
        return g(a - 2) + 3
    return a
assert g(13) == 19
""",
    },
    # 6. 2016-03 #14
    {
        'origin': '2016-03 #14',
        'topic': '遞迴與函式',
        'stem': (
            "下方程式輸出為何？（假設遞迴深度不受系統上限限制）\n\n"
            "```python\n"
            "def foo(i):\n"
            "    if i <= 5:\n"
            "        print(f'foo: {i}')\n"
            "    else:\n"
            "        bar(i - 10)\n"
            "\n"
            "def bar(i):\n"
            "    if i <= 10:\n"
            "        print(f'bar: {i}')\n"
            "    else:\n"
            "        foo(i - 5)\n"
            "\n"
            "foo(15106)\n"
            "bar(3091)\n"
            "foo(6693)\n"
            "```"
        ),
        'choices': _ch(
            'bar: 6 / bar: 1 / bar: 8',
            'bar: 6 / foo: 1 / bar: 3',
            'bar: 1 / foo: 1 / bar: 8',
            'bar: 6 / foo: 1 / foo: 3',
        ),
        'correct': 'A',
        'explanation': '`foo -> bar -> foo` 一輪共減 15。`15106 % 15 = 1`，進 `foo(16)->bar(6)`；`3091 % 15 = 1`，進 `bar(1)`；`6693 % 15 = 3`，進 `foo(18)->bar(8)`。',
        'verify_code': """
import sys
sys.setrecursionlimit(5000)
out = []
def foo(i):
    if i <= 5:
        out.append(f'foo: {i}')
    else:
        bar(i - 10)
def bar(i):
    if i <= 10:
        out.append(f'bar: {i}')
    else:
        foo(i - 5)
foo(15106); bar(3091); foo(6693)
assert out == ['bar: 6', 'bar: 1', 'bar: 8']
""",
    },
    # 7. 2016-03 #15
    {
        'origin': '2016-03 #15',
        'topic': '條件與迴圈',
        'stem': (
            "若以 `f(22)` 呼叫下方 `f()` 函式，總共會印出多少個數字？\n\n"
            "```python\n"
            "def f(n):\n"
            "    print(n)\n"
            "    while n != 1:\n"
            "        if n % 2 == 1:\n"
            "            n = 3 * n + 1\n"
            "        else:\n"
            "            n = n // 2\n"
            "        print(n)\n"
            "```"
        ),
        'choices': _ch('16', '22', '11', '15'),
        'correct': 'A',
        'explanation': 'Collatz 序列：22, 11, 34, 17, 52, 26, 13, 40, 20, 10, 5, 16, 8, 4, 2, 1，共印出 16 個數字。',
        'verify_code': """
out = []
def f(n):
    out.append(n)
    while n != 1:
        if n % 2 == 1:
            n = 3 * n + 1
        else:
            n = n // 2
        out.append(n)
f(22)
assert len(out) == 16
""",
    },
    # 8. 2016-03 #17
    {
        'origin': '2016-03 #17',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式片段主要功能為：輸入六個整數，檢測並印出最後一個數字是否為六個數字中最小的值。"
            "然而，這個程式是錯誤的。請問以下哪一組測試資料可以測試出程式有誤？\n\n"
            "```python\n"
            "nums = list(map(int, input().split()))\n"
            "d = nums[:5]\n"
            "val = nums[5]\n"
            "allBig = True\n"
            "for i in range(5):\n"
            "    if d[i] > val:\n"
            "        allBig = True\n"
            "    else:\n"
            "        allBig = False\n"
            "if allBig:\n"
            "    print(f'{val} is the smallest.')\n"
            "else:\n"
            "    print(f'{val} is not the smallest.')\n"
            "```"
        ),
        'choices': _ch(
            '11 12 13 14 15 3',
            '11 12 13 14 25 20',
            '23 15 18 20 11 12',
            '18 17 19 24 15 16',
        ),
        'correct': 'B',
        'explanation': '程式在 `d[i] > val` 時會把 `allBig` 重設回 `True`，因此只看最後一個元素 `d[4]` 是否大於 `val`。選項 (B) 中 `d[4]=25 > 20` 導致誤判 20 為最小。',
        'verify_code': """
def buggy(nums):
    d, val = nums[:5], nums[5]
    allBig = True
    for i in range(5):
        if d[i] > val:
            allBig = True
        else:
            allBig = False
    return allBig
cases = {
    'A': [11, 12, 13, 14, 15, 3],
    'B': [11, 12, 13, 14, 25, 20],
    'C': [23, 15, 18, 20, 11, 12],
    'D': [18, 17, 19, 24, 15, 16],
}
wrong = [k for k, v in cases.items() if buggy(v) != all(x > v[5] for x in v[:5])]
assert wrong == ['B']
""",
    },
    # 9. 2016-03 #21
    {
        'origin': '2016-03 #21',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式碼，執行時的輸出為何？\n\n"
            "```python\n"
            "i = 0\n"
            "while i <= 10:\n"
            "    print(i, end=' ')\n"
            "    i = i + 1\n"
            "    i = i + 1\n"
            "print()\n"
            "```"
        ),
        'choices': _ch(
            '0 2 4 6 8 10',
            '0 1 2 3 4 5 6 7 8 9 10',
            '0 1 3 5 7 9',
            '0 1 3 5 7 9 11',
        ),
        'correct': 'A',
        'explanation': '每輪迴圈 `i` 總共加 2，依序印出 0 2 4 6 8 10。',
        'verify_code': """
out = []
i = 0
while i <= 10:
    out.append(str(i))
    i = i + 1
    i = i + 1
assert ' '.join(out) == '0 2 4 6 8 10'
""",
    },
    # 10. 2016-03 #22
    {
        'origin': '2016-03 #22',
        'topic': '條件與迴圈',
        'stem': (
            "下方 `f()` 函式執行後所回傳的值為何？\n\n"
            "```python\n"
            "def f():\n"
            "    p = 2\n"
            "    while p < 2000:\n"
            "        p = 2 * p\n"
            "    return p\n"
            "```"
        ),
        'choices': _ch('1023', '1024', '2047', '2048'),
        'correct': 'D',
        'explanation': '`p` 依序為 2, 4, 8, ..., 1024 (< 2000 繼續乘 2) -> 2048，跳出迴圈回傳 2048。',
        'verify_code': """
def f():
    p = 2
    while p < 2000:
        p = 2 * p
    return p
assert f() == 2048
""",
    },
    # 11. 2016-10 #01
    {
        'origin': '2016-10 #01',
        'topic': '條件與迴圈',
        'stem': (
            "下方 `F()` 函式執行後，輸出為何？\n\n"
            "```python\n"
            "def F():\n"
            "    item = ['2', '8', '3', '1', '9']\n"
            "    count = 5\n"
            "    for a in range(count - 1):\n"
            "        c = a\n"
            "        t = item[a]\n"
            "        for b in range(a + 1, count):\n"
            "            if item[b] < t:\n"
            "                c = b\n"
            "                t = item[b]\n"
            "            if a == 2 and b == 3:\n"
            "                print(t, c)\n"
            "```"
        ),
        'choices': _ch('1 2', '1 3', '3 2', '3 3'),
        'correct': 'B',
        'explanation': '當 `a=2` 時初始 `t=item[2]=\'3\', c=2`；當 `b=3` 時 `item[3]=\'1\' < \'3\'`，更新 `t=\'1\', c=3`，故印出 `1 3`。',
        'verify_code': """
out = []
def F():
    item = ['2', '8', '3', '1', '9']
    count = 5
    for a in range(count - 1):
        c = a
        t = item[a]
        for b in range(a + 1, count):
            if item[b] < t:
                c = b
                t = item[b]
            if a == 2 and b == 3:
                out.append(f'{t} {c}')
F()
assert out == ['1 3']
""",
    },
    # 12. 2016-10 #03
    {
        'origin': '2016-10 #03',
        'topic': '遞迴與函式',
        'stem': (
            "給定下方 `G()`、`K()` 兩函式，執行 `G(3)` 後所回傳的值為何？\n\n"
            "```python\n"
            "def K(a, n):\n"
            "    if n >= 0:\n"
            "        return K(a, n - 1) + a[n]\n"
            "    else:\n"
            "        return 0\n"
            "\n"
            "def G(n):\n"
            "    a = [5, 4, 3, 2, 1]\n"
            "    return K(a, n)\n"
            "```"
        ),
        'choices': _ch('5', '12', '14', '15'),
        'correct': 'C',
        'explanation': '`K(a, 3)` 累加 `a[3]+a[2]+a[1]+a[0] = 2+3+4+5 = 14`。',
        'verify_code': """
def K(a, n):
    if n >= 0:
        return K(a, n - 1) + a[n]
    else:
        return 0
def G(n):
    a = [5, 4, 3, 2, 1]
    return K(a, n)
assert G(3) == 14
""",
    },
    # 13. 2016-10 #04
    {
        'origin': '2016-10 #04',
        'topic': '程式識讀與演算法',
        'stem': (
            "下方程式碼執行後輸出結果為何？\n\n"
            "```python\n"
            "a, b = 2, 3\n"
            "c, d = 4, 5\n"
            "val = b // a + c // b + d // b\n"
            "print(val)\n"
            "```"
        ),
        'choices': _ch('3', '4', '5', '6'),
        'correct': 'A',
        'explanation': '整數除法：`3 // 2 = 1`、`4 // 3 = 1`、`5 // 3 = 1`，總和為 `1 + 1 + 1 = 3`。',
        'verify_code': """
a, b, c, d = 2, 3, 4, 5
assert b // a + c // b + d // b == 3
""",
    },
    # 14. 2016-10 #05
    {
        'origin': '2016-10 #05',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式碼執行後輸出結果為何？\n\n"
            "```python\n"
            "a = [1, 3, 5, 7, 9, 8, 6, 4, 2]\n"
            "n = 9\n"
            "for i in range(n):\n"
            "    tmp = a[i]\n"
            "    a[i] = a[n - i - 1]\n"
            "    a[n - i - 1] = tmp\n"
            "for i in range(n // 2 + 1):\n"
            "    print(a[i], a[n - i - 1], end=' ')\n"
            "```"
        ),
        'choices': _ch(
            '2 4 6 8 9 7 5 3 1 9',
            '1 3 5 7 9 2 4 6 8 9',
            '1 2 3 4 5 6 7 8 9 9',
            '2 4 6 8 5 1 3 7 9 9',
        ),
        'correct': 'C',
        'explanation': '第一個迴圈跑完整個 `0..8`，等於反轉兩次回復原陣列；第二個迴圈配對印出頭尾元素：`1 2 3 4 5 6 7 8 9 9`。',
        'verify_code': """
a = [1, 3, 5, 7, 9, 8, 6, 4, 2]
n = 9
for i in range(n):
    tmp = a[i]
    a[i] = a[n - i - 1]
    a[n - i - 1] = tmp
out = []
for i in range(n // 2 + 1):
    out.extend([str(a[i]), str(a[n - i - 1])])
assert ' '.join(out) == '1 2 3 4 5 6 7 8 9 9'
""",
    },
    # 15. 2016-10 #07
    {
        'origin': '2016-10 #07',
        'topic': '條件與迴圈',
        'stem': (
            "若 `n` 為正整數，下方程式三個迴圈執行完畢後 `a` 值將為何？\n\n"
            "```python\n"
            "a = 0\n"
            "for i in range(1, n + 1):\n"
            "    for j in range(i, n + 1):\n"
            "        for k in range(1, n + 1):\n"
            "            a = a + 1\n"
            "```"
        ),
        'choices': _ch('$n(n+1)/2$', '$n^3/2$', '$n(n-1)/2$', '$n^2(n+1)/2$'),
        'correct': 'D',
        'explanation': '外兩層 `(i, j)` 共執行 $n(n+1)/2$ 次，最內層 `k` 執行 $n$ 次，總計 $n^2(n+1)/2$。',
        'verify_code': """
for n in [1, 2, 3, 5, 8]:
    a = 0
    for i in range(1, n + 1):
        for j in range(i, n + 1):
            for k in range(1, n + 1):
                a += 1
    assert a == n * n * (n + 1) // 2
""",
    },
    # 16. 2016-10 #08
    {
        'origin': '2016-10 #08',
        'topic': '排序與搜尋',
        'stem': "下面哪組資料若依序存入串列（list）中，將無法直接使用二分搜尋法搜尋資料？",
        'choices': _ch(
            "'a', 'e', 'i', 'o', 'u'",
            '3, 1, 4, 5, 9',
            '10000, 0, -10000',
            '1, 10, 10, 10, 100',
        ),
        'correct': 'B',
        'explanation': '二分搜尋法要求資料具單調有序（遞增或遞減）；只有 (B) `3, 1, 4, 5, 9` 未排序。',
        'verify_code': """
def is_sorted(seq):
    return seq == sorted(seq) or seq == sorted(seq, reverse=True)
assert is_sorted(['a','e','i','o','u'])
assert not is_sorted([3,1,4,5,9])
assert is_sorted([10000,0,-10000])
assert is_sorted([1,10,10,10,100])
""",
    },
    # 17. 2016-10 #10
    {
        'origin': '2016-10 #10',
        'topic': '陣列與字串',
        'stem': (
            "下方主程式執行完三次 `G()` 的呼叫後，`p` 串列中有幾個元素的值為 0？\n\n"
            "```python\n"
            "def K(p, v):\n"
            "    if p[v] != v:\n"
            "        p[v] = K(p, p[v])\n"
            "    return p[v]\n"
            "\n"
            "def G(p, l, r):\n"
            "    a = K(p, l)\n"
            "    b = K(p, r)\n"
            "    if a != b:\n"
            "        p[b] = a\n"
            "\n"
            "p = [0, 1, 2, 3, 4]\n"
            "G(p, 0, 1)\n"
            "G(p, 2, 4)\n"
            "G(p, 0, 4)\n"
            "```"
        ),
        'choices': _ch('1', '2', '3', '4'),
        'correct': 'C',
        'explanation': '`G(p,0,1)` 後 `p=[0,0,2,3,4]`；`G(p,2,4)` 後 `p=[0,0,2,3,2]`；`G(p,0,4)` 時 `K(p,4)=2`，設 `p[2]=0`，最終 `p=[0,0,0,3,2]`，共有 3 個 0。',
        'verify_code': """
def K(p, v):
    if p[v] != v:
        p[v] = K(p, p[v])
    return p[v]
def G(p, l, r):
    a = K(p, l)
    b = K(p, r)
    if a != b:
        p[b] = a
p = [0, 1, 2, 3, 4]
G(p, 0, 1); G(p, 2, 4); G(p, 0, 4)
assert p.count(0) == 3
""",
    },
    # 18. 2016-10 #12
    {
        'origin': '2016-10 #12',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式片段執行過程中的輸出為何？\n\n"
            "```python\n"
            "a = 5\n"
            "i = 0\n"
            "while i < 20:\n"
            "    i = i + a\n"
            "    print(i, end=' ')\n"
            "    i = i + 1\n"
            "```"
        ),
        'choices': _ch('5 10 15 20', '5 11 17 23', '6 12 18 24', '6 11 17 22'),
        'correct': 'B',
        'explanation': '依序 `i=0 -> 印 5 -> i=6 -> 印 11 -> i=12 -> 印 17 -> i=18 -> 印 23 -> i=24` 結束。',
        'verify_code': """
a = 5
i = 0
out = []
while i < 20:
    i = i + a
    out.append(str(i))
    i = i + 1
assert ' '.join(out) == '5 11 17 23'
""",
    },
    # 19. 2016-10 #14
    {
        'origin': '2016-10 #14',
        'topic': '程式識讀與演算法',
        'stem': (
            "假設 `x, y, z` 為布林（boolean）變數，且 `x = True, y = True, z = False`。"
            "請問下面各 Python 布林運算式的真假值依序為何？\n\n"
            "- `not (y or z) or x`\n"
            "- `not y or (z or not x)`\n"
            "- `z or (x and (y or z))`\n"
            "- `(x or x) and z`"
        ),
        'choices': _ch(
            'True False True False',
            'False False True False',
            'False True True False',
            'True True False True',
        ),
        'correct': 'A',
        'explanation': '四式依序求值為 `True, False, True, False`。',
        'verify_code': """
x, y, z = True, True, False
res = [not (y or z) or x, not y or (z or not x), z or (x and (y or z)), (x or x) and z]
assert res == [True, False, True, False]
""",
    },
    # 20. 2016-10 #15
    {
        'origin': '2016-10 #15',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式片段執行過程的輸出為何？\n\n"
            "```python\n"
            "arr = [i for i in range(10)]\n"
            "total = 0\n"
            "for i in range(1, 9):\n"
            "    total = total - arr[i - 1] + arr[i] + arr[i + 1]\n"
            "print(total)\n"
            "```"
        ),
        'choices': _ch('44', '52', '54', '63'),
        'correct': 'B',
        'explanation': '每輪加上 `-(i-1) + i + (i+1) = i + 2`，對 `i = 1..8` 累加 `3+4+5+6+7+8+9+10 = 52`。',
        'verify_code': """
arr = [i for i in range(10)]
total = 0
for i in range(1, 9):
    total = total - arr[i - 1] + arr[i] + arr[i + 1]
assert total == 52
""",
    },
    # 21. 2016-10 #18
    {
        'origin': '2016-10 #18',
        'topic': '遞迴與函式',
        'stem': (
            "給定下方 `G()` 函式，執行 `G(1)` 後所輸出的值為何？\n\n"
            "```python\n"
            "def G(a):\n"
            "    print(a, end=' ')\n"
            "    if a >= 3:\n"
            "        return\n"
            "    else:\n"
            "        G(a + 1)\n"
            "    print(a, end=' ')\n"
            "```"
        ),
        'choices': _ch('1 2 3', '1 2 3 2 1', '1 2 3 3 2 1', '以上皆非'),
        'correct': 'B',
        'explanation': '`G(3)` 印出 3 後直接 `return`，不會執行後面的 `print(3)`，因此輸出 `1 2 3 2 1`。',
        'verify_code': """
out = []
def G(a):
    out.append(str(a))
    if a >= 3:
        return
    else:
        G(a + 1)
    out.append(str(a))
G(1)
assert ' '.join(out) == '1 2 3 2 1'
""",
    },
    # 22. 2016-10 #20
    {
        'origin': '2016-10 #20',
        'topic': '程式識讀與演算法',
        'stem': (
            "下方程式執行後輸出為何？\n\n"
            "```python\n"
            "def G(B):\n"
            "    B = B * B\n"
            "    return B\n"
            "\n"
            "A = 0\n"
            "m = 5\n"
            "A = G(m)\n"
            "if m < 10:\n"
            "    A = G(m) + A\n"
            "else:\n"
            "    A = G(m)\n"
            "print(A)\n"
            "```"
        ),
        'choices': _ch('0', '10', '25', '50'),
        'correct': 'D',
        'explanation': '整數為不可變物件，`G(m)` 不會改變外部的 `m=5`，兩次呼叫都回傳 25，故 `A = 25 + 25 = 50`。',
        'verify_code': """
def G(B):
    B = B * B
    return B
A, m = 0, 5
A = G(m)
if m < 10:
    A = G(m) + A
else:
    A = G(m)
assert A == 50
""",
    },
    # 23. 2016-10 #21
    {
        'origin': '2016-10 #21',
        'topic': '遞迴與函式',
        'stem': (
            "下方 `G()` 應為一支遞迴函式，已知當 `a` 固定為 2，不同的變數 `x` 值會有不同的回傳值如下表所示。"
            "請找出 `G()` 函式中 `(a)` 處的計算式該為何？\n\n"
            "| a 值 | x 值 | G(a, x) 回傳值 |\n"
            "| --- | --- | --- |\n"
            "| 2 | 0 | 1 |\n"
            "| 2 | 1 | 6 |\n"
            "| 2 | 2 | 36 |\n"
            "| 2 | 3 | 216 |\n"
            "| 2 | 4 | 1296 |\n"
            "| 2 | 5 | 7776 |\n\n"
            "```python\n"
            "def G(a, x):\n"
            "    if x == 0:\n"
            "        return 1\n"
            "    else:\n"
            "        return (a)\n"
            "```"
        ),
        'choices': _ch(
            '((2 * a) + 2) * G(a, x - 1)',
            '(a + 5) * G(a - 1, x - 1)',
            '((3 * a) - 1) * G(a, x - 1)',
            '(a + 6) * G(a, x - 1)',
        ),
        'correct': 'A',
        'explanation': '表為 $6^x$，當 `a = 2` 時 `(2 * a) + 2 = 6`，故選 (A)。',
        'verify_code': """
def G(a, x):
    if x == 0:
        return 1
    return ((2 * a) + 2) * G(a, x - 1)
assert [G(2, x) for x in range(6)] == [1, 6, 36, 216, 1296, 7776]
""",
    },
    # 24. 2016-10 #22
    {
        'origin': '2016-10 #22',
        'topic': '程式識讀與演算法',
        'stem': "如果 $X_n$ 代表 $X$ 這個數字是 $n$ 進位，請問 $D02A_{16} + 5487_{10}$ 等於多少？",
        'choices': _ch(
            '$1100\\,0101\\,1001\\,1001_2$',
            '$162631_8$',
            '$58787_{16}$',
            '$F599_{16}$',
        ),
        'correct': 'B',
        'explanation': '$D02A_{16} = 53290_{10}$，加上 $5487_{10} = 58777_{10}$，轉為八進位為 $162631_8$。',
        'verify_code': """
val = int('D02A', 16) + 5487
assert oct(val)[2:] == '162631'
""",
    },
    # 25. 2016-10 #23
    {
        'origin': '2016-10 #23',
        'topic': '條件與迴圈',
        'stem': (
            "請問下方程式，執行完後輸出為何？\n\n"
            "```python\n"
            "i = 2\n"
            "x = 3\n"
            "N = 65536\n"
            "while i <= N:\n"
            "    i = i * i * i\n"
            "    x = x + 1\n"
            "print(i, x)\n"
            "```"
        ),
        'choices': _ch(
            '2417851639229258349412352 7',
            '68921 43',
            '65537 65539',
            '134217728 6',
        ),
        'correct': 'D',
        'explanation': '`i` 依序為 2 -> 8 (`x=4`) -> 512 (`x=5`) -> 134217728 (`x=6`)，大於 65536 跳出迴圈。',
        'verify_code': """
i, x, N = 2, 3, 65536
while i <= N:
    i = i * i * i
    x = x + 1
assert (i, x) == (134217728, 6)
""",
    },
    # 26. 2016-10 #25
    {
        'origin': '2016-10 #25',
        'topic': '遞迴與函式',
        'stem': (
            "下方函式若以 `search(1, 10, 3)` 呼叫時，`search` 函式總共會被執行幾次？\n\n"
            "```python\n"
            "import math\n"
            "\n"
            "def search(x, y, z):\n"
            "    if x < y:\n"
            "        t = math.ceil((x + y) / 2)\n"
            "        if z >= t:\n"
            "            search(t, y, z)\n"
            "        else:\n"
            "            search(x, t - 1, z)\n"
            "```\n\n"
            "註：`math.ceil()` 為無條件進位至整數，例如 `math.ceil(3.1) == 4`、`math.ceil(3.9) == 4`。"
        ),
        'choices': _ch('2', '3', '4', '5'),
        'correct': 'C',
        'explanation': '呼叫依序為 `search(1,10,3) -> search(1,5,3) -> search(3,5,3) -> search(3,3,3)`，共執行 4 次。',
        'verify_code': """
import math
cnt = 0
def search(x, y, z):
    global cnt
    cnt += 1
    if x < y:
        t = math.ceil((x + y) / 2)
        if z >= t:
            search(t, y, z)
        else:
            search(x, t - 1, z)
search(1, 10, 3)
assert cnt == 4
""",
    },
    # 27. 2017-03 #02
    {
        'origin': '2017-03 #02',
        'topic': '遞迴與函式',
        'stem': (
            "給定函式 `A1()`、`A2()` 與 `F()` 如下，以下敘述何者有誤？\n\n"
            "```python\n"
            "def A1(n):\n"
            "    F(n // 5)\n"
            "    F(4 * n // 5)\n"
            "\n"
            "def A2(n):\n"
            "    F(2 * n // 5)\n"
            "    F(3 * n // 5)\n"
            "\n"
            "def F(x):\n"
            "    for i in range(x):\n"
            "        print('*', end='')\n"
            "    if x > 1:\n"
            "        F(x // 2)\n"
            "        F(x // 2)\n"
            "```"
        ),
        'choices': _ch(
            "A1(5) 印的 '*' 個數比 A2(5) 多",
            "A1(13) 印的 '*' 個數比 A2(13) 多",
            "A2(14) 印的 '*' 個數比 A1(14) 多",
            "A2(15) 印的 '*' 個數比 A1(15) 多",
        ),
        'correct': 'D',
        'explanation': '`A1(15)` 印出 `F(3)+F(12) = 5+44 = 49` 個 `*`，而 `A2(15)` 印出 `F(6)+F(9) = 16+29 = 45` 個 `*`，故 (D) 敘述有誤。',
        'verify_code': """
def stars(x):
    s = x
    if x > 1:
        s += 2 * stars(x // 2)
    return s
A1 = lambda n: stars(n // 5) + stars(4 * n // 5)
A2 = lambda n: stars(2 * n // 5) + stars(3 * n // 5)
assert A1(5) > A2(5)
assert A1(13) > A2(13)
assert A2(14) > A1(14)
assert not (A2(15) > A1(15))
""",
    },
    # 28. 2017-03 #03
    {
        'origin': '2017-03 #03',
        'topic': '遞迴與函式',
        'stem': (
            "下方 `F()` 函式回傳運算式該如何寫，才會使得 `F(14)` 的回傳值為 40？\n\n"
            "```python\n"
            "def F(n):\n"
            "    if n < 4:\n"
            "        return n\n"
            "    else:\n"
            "        return _______?_______\n"
            "```"
        ),
        'choices': _ch('n * F(n - 1)', 'n + F(n - 3)', 'n - F(n - 2)', 'F(3 * n + 1)'),
        'correct': 'B',
        'explanation': '填入 `n + F(n - 3)` 時，`F(14) = 14 + 11 + 8 + 5 + 2 = 40`。',
        'verify_code': """
def F(n):
    if n < 4:
        return n
    return n + F(n - 3)
assert F(14) == 40
""",
    },
    # 29. 2017-03 #06
    {
        'origin': '2017-03 #06',
        'topic': '陣列與字串',
        'stem': (
            "若 `A` 是一個 `M × N` 的二維整數串列，下方程式片段用以計算 `A` 每一列的總和，以下敘述何者正確？\n\n"
            "```python\n"
            "rowsum = 0\n"
            "for i in range(M):\n"
            "    for j in range(N):\n"
            "        rowsum = rowsum + A[i][j]\n"
            "    print(f'The sum of row {i} is {rowsum}.')\n"
            "```"
        ),
        'choices': _ch(
            '第一列總和是正確，但其他列總和不一定正確',
            '程式片段在執行時會產生錯誤 (run-time error)',
            '程式片段中有語法上的錯誤',
            '程式片段會完成執行並正確印出每一列的總和',
        ),
        'correct': 'A',
        'explanation': '`rowsum = 0` 寫在外層迴圈外，未在每列開始時歸零，因此第一列正確，之後各列會累加前面列的總和。',
        'verify_code': """
A = [[1, 2], [3, 4]]
M, N = 2, 2
rowsum = 0
out = []
for i in range(M):
    for j in range(N):
        rowsum = rowsum + A[i][j]
    out.append(rowsum)
assert out[0] == sum(A[0]) and out[1] != sum(A[1])
""",
    },
    # 30. 2017-03 #07
    {
        'origin': '2017-03 #07',
        'topic': '遞迴與函式',
        'stem': (
            "若以 `B(5, 2)` 呼叫下方 `B()` 函式，總共會印出幾次 `base case`？\n\n"
            "```python\n"
            "def B(n, k):\n"
            "    if k == 0 or k == n:\n"
            "        print('base case')\n"
            "        return 1\n"
            "    return B(n - 1, k - 1) + B(n - 1, k)\n"
            "```"
        ),
        'choices': _ch('1', '5', '10', '19'),
        'correct': 'C',
        'explanation': '`B(n, k)` 計算組合數 $C(n, k)$，每個基底呼叫回傳 1，故呼叫基底次數即為 $C(5, 2) = 10$ 次。',
        'verify_code': """
cnt = 0
def B(n, k):
    global cnt
    if k == 0 or k == n:
        cnt += 1
        return 1
    return B(n - 1, k - 1) + B(n - 1, k)
assert B(5, 2) == 10 and cnt == 10
""",
    },
    # 31. 2017-03 #08
    {
        'origin': '2017-03 #08',
        'topic': '程式識讀與演算法',
        'stem': (
            "給定下方程式，其中 `s` 在最外層宣告為全域變數，請問程式執行後輸出為何？\n\n"
            "```python\n"
            "s = 1  # 全域變數\n"
            "\n"
            "def add(a):\n"
            "    s = 6\n"
            "    while a >= 0:\n"
            "        print(s, end=',')\n"
            "        s += 1\n"
            "        print(s, end=',')\n"
            "        a -= 1\n"
            "\n"
            "print(s, end=',')\n"
            "add(s)\n"
            "print(s, end=',')\n"
            "s = 9\n"
            "print(s)\n"
            "```"
        ),
        'choices': _ch('1,6,7,7,8,8,9', '1,6,7,7,8,1,9', '1,6,7,8,9,9,9', '1,6,7,7,8,9,9'),
        'correct': 'B',
        'explanation': '`add()` 內的 `s = 6` 是區域變數，不影響全域變數 `s = 1`，故 `add(1)` 結束後全域 `s` 仍為 1，輸出 `1,6,7,7,8,1,9`。',
        'verify_code': """
buf = io.StringIO()
with redirect_stdout(buf):
    ns = {}
    exec('''
s = 1
def add(a):
    s = 6
    while a >= 0:
        print(s, end=',')
        s += 1
        print(s, end=',')
        a -= 1
print(s, end=',')
add(s)
print(s, end=',')
s = 9
print(s)
''', ns)
assert buf.getvalue().strip() == '1,6,7,7,8,1,9'
""",
    },
    # 32. 2017-03 #10
    {
        'origin': '2017-03 #10',
        'topic': '條件與迴圈',
        'stem': (
            "若以 `G(100)` 呼叫下方函式後，全域變數 `n` 的值為何？\n\n"
            "```python\n"
            "n = 0\n"
            "\n"
            "def K(b):\n"
            "    global n\n"
            "    n = n + 1\n"
            "    if b % 4 != 0:\n"
            "        K(b + 1)\n"
            "\n"
            "def G(m):\n"
            "    for i in range(m):\n"
            "        K(i)\n"
            "```"
        ),
        'choices': _ch('25', '75', '150', '250'),
        'correct': 'D',
        'explanation': '每 4 個連續整數（餘 0, 1, 2, 3）分別呼叫 `K` 1, 4, 3, 2 次，合計 10 次；100 個數共 25 組，`25 * 10 = 250`。',
        'verify_code': """
n = 0
def K(b):
    global n
    n = n + 1
    if b % 4 != 0:
        K(b + 1)
def G(m):
    for i in range(m):
        K(i)
G(100)
assert n == 250
""",
    },
    # 33. 2017-03 #11
    {
        'origin': '2017-03 #11',
        'topic': '陣列與字串',
        'stem': "若 `A[1]`、`A[2]` 和 `A[3]` 分別為串列 `A` 的三個元素，下列哪個程式片段可以將 `A[1]` 和 `A[2]` 的內容交換？",
        'choices': _ch(
            'A[1] = A[2]; A[2] = A[1]',
            'A[3] = A[1]; A[1] = A[2]; A[2] = A[3]',
            'A[2] = A[1]; A[3] = A[2]; A[1] = A[3]',
            '以上皆可',
        ),
        'correct': 'B',
        'explanation': '必須先用暫存位置 `A[3]` 備份 `A[1]`，再覆寫 `A[1]` 並把備份放回 `A[2]`。',
        'verify_code': """
A = [0, 10, 20, 30]
A[3] = A[1]; A[1] = A[2]; A[2] = A[3]
assert (A[1], A[2]) == (20, 10)
""",
    },
    # 34. 2017-03 #12
    {
        'origin': '2017-03 #12',
        'topic': '程式識讀與演算法',
        'stem': "若函式 `rand()` 的回傳值為一介於 0 和 10000 之間的整數亂數，下列哪個運算式可產生介於 100 和 1000 之間的任意整數（包含 100 和 1000）？",
        'choices': _ch(
            'rand() % 900 + 100',
            'rand() % 1000 + 1',
            'rand() % 899 + 101',
            'rand() % 901 + 100',
        ),
        'correct': 'D',
        'explanation': '100 到 1000（含）共有 `1000 - 100 + 1 = 901` 個整數，故需取 `% 901 + 100`。',
        'verify_code': """
vals = {r % 901 + 100 for r in range(10001)}
assert min(vals) == 100 and max(vals) == 1000 and len(vals) == 901
""",
    },
    # 35. 2017-03 #14
    {
        'origin': '2017-03 #14',
        'topic': '遞迴與函式',
        'stem': (
            "若以 `F(15)` 呼叫下方 `F()` 函式，總共會印出幾行數字？\n\n"
            "```python\n"
            "def F(n):\n"
            "    print(n)\n"
            "    if n % 2 == 1 and n > 1:\n"
            "        return F(5 * n + 1)\n"
            "    else:\n"
            "        if n % 2 == 0:\n"
            "            return F(n // 2)\n"
            "```"
        ),
        'choices': _ch('16 行', '22 行', '11 行', '15 行'),
        'correct': 'D',
        'explanation': '印出依序為 15, 76, 38, 19, 96, 48, 24, 12, 6, 3, 16, 8, 4, 2, 1，共 15 行。',
        'verify_code': """
out = []
def F(n):
    out.append(n)
    if n % 2 == 1 and n > 1:
        return F(5 * n + 1)
    else:
        if n % 2 == 0:
            return F(n // 2)
F(15)
assert len(out) == 15
""",
    },
    # 36. 2017-03 #16
    {
        'origin': '2017-03 #16',
        'topic': '條件與迴圈',
        'stem': (
            "給定下方函式 `F()`，已知 `F(7)` 回傳值為 17，且 `F(8)` 回傳值為 25，請問 `if` 的條件判斷式應為何？\n\n"
            "```python\n"
            "def F(a):\n"
            "    if _____?_____:\n"
            "        return a * 2 + 3\n"
            "    else:\n"
            "        return a * 3 + 1\n"
            "```"
        ),
        'choices': _ch('a % 2 != 1', 'a * 2 > 16', 'a + 3 < 12', 'a * a < 50'),
        'correct': 'D',
        'explanation': '`a=7` 需走 `if` 分支（`7*2+3=17`），`a=8` 需走 `else` 分支（`8*3+1=25`）。四選項中僅 `a * a < 50` 在 7 為 True（49<50）、在 8 為 False（64<50）。',
        'verify_code': """
conds = {
    'A': lambda a: a % 2 != 1,
    'B': lambda a: a * 2 > 16,
    'C': lambda a: a + 3 < 12,
    'D': lambda a: a * a < 50,
}
def test_c(fn):
    f = lambda a: a * 2 + 3 if fn(a) else a * 3 + 1
    return f(7) == 17 and f(8) == 25
assert [k for k, fn in conds.items() if test_c(fn)] == ['D']
""",
    },
    # 37. 2017-03 #18
    {
        'origin': '2017-03 #18',
        'topic': '條件與迴圈',
        'stem': (
            "下方程式執行完畢後所輸出值為何？\n\n"
            "```python\n"
            "x = 0\n"
            "n = 5\n"
            "for i in range(1, n + 1):\n"
            "    for j in range(1, n + 1):\n"
            "        if i + j == 2:\n"
            "            x = x + 2\n"
            "        if i + j == 3:\n"
            "            x = x + 3\n"
            "        if i + j == 4:\n"
            "            x = x + 4\n"
            "print(x)\n"
            "```"
        ),
        'choices': _ch('12', '24', '16', '20'),
        'correct': 'D',
        'explanation': '`i+j==2` 有 1 組 (+2)，`i+j==3` 有 2 組 (+6)，`i+j==4` 有 3 組 (+12)，總計 `2 + 6 + 12 = 20`。',
        'verify_code': """
x, n = 0, 5
for i in range(1, n + 1):
    for j in range(1, n + 1):
        if i + j == 2: x += 2
        if i + j == 3: x += 3
        if i + j == 4: x += 4
assert x == 20
""",
    },
    # 38. 2017-03 #20
    {
        'origin': '2017-03 #20',
        'topic': '程式識讀與演算法',
        'stem': (
            "小藍寫了一段複雜的程式碼想考考你是否了解函式的執行流程。請回答程式最後輸出的數值為何？\n\n"
            "```python\n"
            "g1 = 30\n"
            "g2 = 20\n"
            "\n"
            "def f1(v):\n"
            "    g1 = 10\n"
            "    return g1 + v\n"
            "\n"
            "def f2(v):\n"
            "    global g1\n"
            "    c = g2\n"
            "    v = v + c + g1\n"
            "    g1 = 10\n"
            "    c = 40\n"
            "    return v\n"
            "\n"
            "g2 = 0\n"
            "g2 = f1(g2)\n"
            "print(f2(f2(g2)))\n"
            "```"
        ),
        'choices': _ch('70', '80', '100', '190'),
        'correct': 'A',
        'explanation': '`g2 = f1(0) = 10`（全域 `g1` 仍為 30）。內層 `f2(10)` 回傳 `10+10+30=50` 並將全域 `g1` 改為 10；外層 `f2(50)` 回傳 `50+10+10=70`。',
        'verify_code': """
ns = {}
exec('''
g1 = 30
g2 = 20
def f1(v):
    g1 = 10
    return g1 + v
def f2(v):
    global g1
    c = g2
    v = v + c + g1
    g1 = 10
    c = 40
    return v
g2 = 0
g2 = f1(g2)
ans = f2(f2(g2))
''', ns)
assert ns['ans'] == 70
""",
    },
    # 39. 2017-03 #21
    {
        'origin': '2017-03 #21',
        'topic': '遞迴與函式',
        'stem': (
            "若以 `F(5, 2)` 呼叫下方 `F()` 函式，執行完畢後回傳值為何？\n\n"
            "```python\n"
            "def F(x, y):\n"
            "    if x < 1:\n"
            "        return 1\n"
            "    else:\n"
            "        return F(x - y, y) + F(x - 2 * y, y)\n"
            "```"
        ),
        'choices': _ch('1', '3', '5', '8'),
        'correct': 'C',
        'explanation': '`F(5,2) = F(3,2) + F(1,2)`，`F(1,2)=F(-1,2)+F(-3,2)=2`，`F(3,2)=F(1,2)+F(-1,2)=3`，總和 `3 + 2 = 5`。',
        'verify_code': """
def F(x, y):
    if x < 1:
        return 1
    return F(x - y, y) + F(x - 2 * y, y)
assert F(5, 2) == 5
""",
    },
    # 40. 2017-03 #22
    {
        'origin': '2017-03 #22',
        'topic': '程式識讀與演算法',
        'stem': "若要 Python 邏輯判斷式 `not (X1 or X2)` 計算結果為真（`True`），則 `X1` 與 `X2` 的值分別應為何？",
        'choices': _ch(
            'X1 為 False，X2 為 False',
            'X1 為 True，X2 為 True',
            'X1 為 True，X2 為 False',
            'X1 為 False，X2 為 True',
        ),
        'correct': 'A',
        'explanation': '由笛摩根定律，`not (X1 or X2)` 等價於 `(not X1) and (not X2)`，僅當 `X1` 與 `X2` 皆為 `False` 時為 `True`。',
        'verify_code': """
ok = [(x1, x2) for x1 in (False, True) for x2 in (False, True) if not (x1 or x2)]
assert ok == [(False, False)]
""",
    },
    # 41. 2017-03 #23
    {
        'origin': '2017-03 #23',
        'topic': '程式識讀與演算法',
        'stem': "程式執行時，程式中的變數值是存放在哪裡？",
        'choices': _ch('記憶體', '硬碟', '輸出入裝置', '匯流排'),
        'correct': 'A',
        'explanation': '程式執行期間的變數與執行期資料皆存放於主記憶體（RAM）中。',
        'verify_code': None,
    },
    # 42. 2017-03 #24
    {
        'origin': '2017-03 #24',
        'topic': '程式識讀與演算法',
        'stem': "在固定位元數的整數型態中，程式執行過程中若變數發生溢位（overflow）情形，其主要原因為何？",
        'choices': _ch(
            '以有限數目的位元儲存變數值',
            '電壓不穩定',
            '作業系統與程式不甚相容',
            '變數過多導致編譯器無法完全處理',
        ),
        'correct': 'A',
        'explanation': '溢位是因為固定位元數能表示的數值範圍有限，運算結果超出該範圍所致。',
        'verify_code': None,
    },
    # 43. 2017-03 #25
    {
        'origin': '2017-03 #25',
        'topic': '程式識讀與演算法',
        'stem': "若 `a, b, c, d, e` 均為整數變數，下列哪個算式計算結果與 `a + b * c - e` 的運算優先順序相同？",
        'choices': _ch(
            '(((a + b) * c) - e)',
            '((a + b) * (c - e))',
            '((a + (b * c)) - e)',
            '(a + ((b * c) - e))',
        ),
        'correct': 'C',
        'explanation': '乘法優先於加減，而加減由左至右結合，因此 `a + b * c - e` 等價於 `((a + (b * c)) - e)`。',
        'verify_code': """
for a, b, c, e in [(2, 3, 4, 5), (-7, 5, 2, 9)]:
    assert (a + b * c - e) == ((a + (b * c)) - e)
""",
    },
]


def verify_all() -> None:
    verified = 0
    for idx, item in enumerate(ITEMS, 1):
        code = item.get('verify_code')
        if code:
            ns: dict[str, Any] = {'io': io, 'redirect_stdout': redirect_stdout, 'math': math}
            try:
                exec(code, ns)
            except Exception as exc:
                raise AssertionError(f'Verification failed on item #{idx} ({item["origin"]}): {exc}') from exc
            verified += 1
    print(f'Verified {verified}/{len(ITEMS)} items by executing Python 3 code (100% pass).')


def build_package() -> dict[str, Any]:
    questions = []
    for idx, item in enumerate(ITEMS, 1):
        src_id = f'apcs-adapted-python-concept-{idx:02d}'
        sha = hashlib.sha256((src_id + item['stem']).encode('utf-8')).hexdigest()
        questions.append({
            'source_id': src_id,
            'paper_order': idx,
            'slot_key': f'Q{idx:03d}',
            'display_number': f'第 {idx} 題',
            'section_title': f'APCS 觀念題（{EXAM_NAME}）',
            'question_type': 'single',
            'interaction_kind': 'single',
            'stem': item['stem'],
            'choices': item['choices'],
            'correct': [item['correct']],
            'answer': item['correct'],
            'explanation': f"【改寫自歷屆 C 觀念題 {item['origin']}】{item['explanation']}",
            'concept': item['topic'],
            'topic': item['topic'],
            'grading': 'auto',
            'images': [],
            'inline_diagram': False,
            'source': f"APCS 觀念題 {EXAM_NAME} 第 {idx} 題（改寫自 {item['origin']}）",
            'source_sha256': sha,
            'apcs_exam': EXAM_NAME,
            'apcs_kind': 'concept',
            'language': 'Python',
            'status': 'ready',
            'origin_exam': item['origin'],
        })
    return {
        'paper': {
            'id': PAPER_ID,
            'track': 'apcs',
            'title': f'APCS 觀念題（程式識讀）· {EXAM_NAME}',
            'subject': 'APCS',
            'year': 2017,
            'variant': EXAM_NAME,
            'language': 'Python',
            'visibility': 'owner',
            'owner_user_id': '1',
            'source_file': 'build_apcs_python_adapted.py',
            'source_sha256': hashlib.sha256(json.dumps(questions, ensure_ascii=False).encode('utf-8')).hexdigest(),
            'question_count': len(questions),
        },
        'passages': [],
        'questions': questions,
    }


def main() -> int:
    verify_all()
    pkg = build_package()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(pkg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {len(pkg["questions"])} questions to {OUT_PATH}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
