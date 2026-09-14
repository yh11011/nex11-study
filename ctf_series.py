"""Stable category series and transparent, source-based difficulty ordering."""
import json,re
SERIES={
 'crypto':('密碼學系列','從編碼與基礎密碼分析，逐步練習 RSA、對稱加密與密碼協定。'),
 'forensics':('數位鑑識系列','練習辨識檔案、尋找隱藏資訊與分析鑑識資料。'),
 'rev':('逆向工程系列','從程式觀察與靜態分析，逐步理解二進位程式的行為。'),
 'pwn':('二進位利用系列','練習記憶體、程式保護與漏洞利用；先確認隔離執行環境。'),
 'web':('Web 安全系列','從網站行為與請求分析，逐步理解 Web 漏洞。'),
 'osint':('公開情報系列','練習整理線索、交叉比對公開資訊與定位目標。'),
 'misc':('綜合解題系列','用程式、邏輯與不同工具處理跨領域題目。'),
}
LABELS={1:'入門',2:'基礎',3:'中階',4:'進階',5:'挑戰',99:'待評級'}
def difficulty(metadata=None,readme=''):
    metadata=metadata or {}
    raw=str(metadata.get('difficulty') or '')
    if not raw:
        match=re.search(r'(?im)^#{2,3}\s+Difficulty\s*:?\s*([^\n]*)\n?',readme)
        if match:
            raw=match[1].strip()
            if not raw:raw=readme[match.end():].splitlines()[0] if readme[match.end():] else ''
    # Never expose author explanations which may disclose the intended solution.
    ranks=[]
    for word,rank in [('beginner',1),('easy',2),('intermediate',3),('medium',3),('hard',4),('expert',5),('insane',5)]:
        if re.search(r'\b'+word+r'\b',raw.lower().split(':')[0]):ranks.append(rank)
    if ranks:
        low,high=min(ranks),max(ranks);rank=(low+high)/2
        label=LABELS[low] if low==high else LABELS[low]+'～'+LABELS[high]
        return {'rank':rank,'label':label,'basis':'author','explanation':'依原作者 Difficulty 標示排序；不代表本站實測難度。'}
    points=metadata.get('points')
    # Dynamic scores depend on solve counts and must not be treated as difficulty.
    if metadata.get('type')!='dynamic' and isinstance(points,(int,float)) and not isinstance(points,bool) and points>0:
        rank=1 if points<=100 else 2 if points<=200 else 3 if points<=300 else 4 if points<=400 else 5
        return {'rank':rank,'label':LABELS[rank],'basis':'points','explanation':f'依原賽事固定配分 {points:g} 分估計：≤100／200／300／400／其餘。不同年度配分不等於客觀難度。','points':points}
    return {'rank':99,'label':'待評級','basis':'unknown','explanation':'沒有可靠的原作者難度或固定配分，放在系列最後；不以動態配分推定難度。'}
def assign_series(items,private):
    for item in items:
        category=item['subject']
        if category not in SERIES:raise ValueError('Unknown CTF category: '+category)
        title,description=SERIES[category]
        item['series']={'id':category,'title':title,'description':description,'order':list(SERIES).index(category)}
        folder=private/item['source_path'];metadata={};readme=''
        if (folder/'challenge.json').is_file():metadata=json.loads((folder/'challenge.json').read_text())
        if (folder/'README.md').is_file():readme=(folder/'README.md').read_text(errors='replace')
        item['difficulty']=difficulty(metadata,readme)
    groups={category:[] for category in SERIES}
    for item in items:groups[item['subject']].append(item)
    for group in groups.values():
        group.sort(key=lambda i:(i['difficulty']['rank'],i['difficulty'].get('points',0),i['year'],i['title'].casefold(),i['id']))
        for index,item in enumerate(group,1):item['series_position']=index
    return items
