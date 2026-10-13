"""Execute trusted, hand-written checks, never code extracted from the question bank."""
import math
from bisect import bisect_left
from scripts.add_apcs import QUESTIONS


def answer(n):
    row = QUESTIONS[n-1]
    return row[2][row[3]]


def test_authored_computations():
    x,y=3,5
    x,y=y,x+y
    assert answer(1)==f'x={x}，y={y}'
    assert answer(2)==str(sum(i*i for i in range(1,6)))
    n,count=37,0
    while n>0:n//=2;count+=1
    assert answer(3)==str(count)
    a=[4,1,7,1,9];a[1:4]=reversed(a[1:4])
    assert answer(5)==str(a).replace(' ','')
    assert answer(6)==repr('APCS2026'[1::2])
    assert answer(10)==str(bisect_left([1,2,2,2,5],2))
    stack=[];stack.append(2);stack.append(5);first=stack.pop();stack.append(7)
    assert answer(11)==f'{first}、{stack.pop()}'
    assert answer(14)==str(math.factorial(5))
    a,b=0,1
    for _ in range(8):a,b=b,a+b
    assert answer(21)==str(a)
    assert answer(24)==str(sum([3,1,4,1,5][1:4]))


def test_binary_search_exact_bound():
    counts=[]
    for target in range(1024):
        lo,hi,n=0,1023,0
        while lo<=hi:
            mid=(lo+hi)//2;n+=1
            if mid==target:break
            if mid<target:lo=mid+1
            else:hi=mid-1
        counts.append(n)
    assert answer(8)==str(max(counts))=='11'


def test_complexity_statement_is_exact_not_merely_an_upper_bound():
    assert 'T(n)=' in QUESTIONS[22][1]
    for n in (1024,2048,4096,65536):
        assert 2 < (2*n*math.log2(2*n))/(n*math.log2(n)) <= 2.2
    assert len({row[0]+row[1] for row in QUESTIONS})==24
    for _,_,options,index,_ in QUESTIONS:
        assert len(set(options))==len(options) and 0<=index<len(options)
