"""Self-contained fictional educational fixtures, with fresh data for reinforcement."""
import base64
import hashlib
import json
import math
import secrets
from pathlib import Path
from ctf_path import ROWS, curriculum

TITLES = ['Encoding Relay','File Triage 101','XOR 101','HTTP Request 101','Hidden Surface','Access Control 101','Database Query Logic 101','Session Trust 101','RSA Fundamentals 101','RSA Fundamentals 102','Stack Layout 101','Qualification Mini-CTF #1']
IDS = [iid for _,iid,_ in ROWS if iid.startswith('edu-')]
SERVICES = {'edu-http-request-101':'http','edu-hidden-surface':'hidden','edu-access-control-101':'access','edu-database-query-logic-101':'query','edu-session-trust-101':'session'}

def generate(private, iid, variant=None):
    base = iid
    index = IDS.index(base)
    token = variant or secrets.token_hex(6)
    ident = iid + ('-practice-'+token if variant else '')
    folder = Path(private)/'education'/ident
    folder.mkdir(parents=True,exist_ok=True)
    flag = 'study{'+secrets.token_hex(12)+'}'
    files = {}
    solution = ''
    description = ''
    if index == 0:
        files['relay-'+token+'.txt'] = base64.b64encode(flag.encode()).hex().encode()
        description = '虛構資料站使用兩層常見編碼保存一則訊息。辨識附件字元集合，逐層還原訊息。每層轉換都能驗證輸出格式。'
        solution = '將附件以 bytes.fromhex 解碼，再用 base64.b64decode 還原 UTF-8 訊息。'
    elif index == 1:
        files['sample-'+token+'.jpg'] = b'PK\x03\x04' # replaced with a valid ZIP below
        import io,zipfile
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            z.writestr('archive-'+token+'/receipt.txt',flag)
            z.writestr('archive-'+token+'/readme.txt','Fictional laboratory evidence; preserve original bytes.')
        files['sample-'+token+'.jpg']=out.getvalue()
        description = '虛構實驗室收到一個副檔名可能不正確的檔案。辨識真正格式，從內部收據找回驗證字串。無需密碼或猜測檔名。'
        solution = 'magic bytes PK 表示 ZIP；用 ZIP 解析器列出 entries，讀取 receipt.txt。'
    elif index == 2:
        key=secrets.randbelow(254)+1
        files['signal-'+token+'.json']=json.dumps({'operation':'each byte XOR key','key':key,'ciphertext_hex':bytes(b^key for b in flag.encode()).hex()}).encode()
        description = '虛構感測器以單一 byte 遮罩傳輸資料。附件提供運算規則與遮罩，請還原訊息並重新套用遮罩驗證。'
        solution = '將 ciphertext_hex 轉 bytes，每個 byte XOR key，解碼 UTF-8。再次 XOR 應回到原密文。'
    elif index in range(3,8):
        kind=SERVICES[base]
        description = {
        'http':'虛構訊息站需要 POST /dispatch，並附上 X-Lab-Route: '+token+'。觀察首頁的介面契約，建立正確 HTTP 請求取回驗證訊息。只對下方 localhost 服務操作。',
        'hidden':'虛構博物館首頁沒有列出全部頁面。從首頁自身可見的原始碼線索，找到封存頁面並讀取驗證訊息。只沿本機頁面線索查找。',
        'access':'虛構資料館以 X-Lab-User: trainee 識別練習身分，首頁列出兩份虛構收據與歸屬。觀察 /record?id=… 的擁有者檢查，辨認可越過的資源邊界並讀出驗證訊息。',
        'query':'虛構查詢教室提供固定條件選擇器。比較 AND 與 OR 的真值結果；讓 protected=true、active=false 的那列被選取。無需輸入 SQL，所有資料都在本機記憶體。',
        'session':'虛構展覽使用未簽章 JSON session cookie。首頁提供 cookie 編碼規則和 guest 樣本；觀察角色是否由伺服器驗證，讀出 curator 頁面的驗證訊息。'}[kind]
        fixture={'kind':kind,'flag':flag,'route':token,'archive':'archive-'+token,'record':secrets.randbelow(8000)+1000}
        (folder/'service.json').write_text(json.dumps(fixture))
        solution={
        'http':'根據首頁契約，向 /dispatch 發送 POST，加入指定 X-Lab-Route 標頭；GET 回傳 405，缺標頭回傳 400。',
        'hidden':'檢視首頁 HTML 註解，沿 /archive-識別碼 取得封存頁。隱藏導覽不構成授權。',
        'access':'列出收據的 owner；用 trainee 標頭讀取另一名虛構角色的收據，發現伺服器沒有核對 owner。',
        'query':'選擇 OR；protected OR active 在 protected=true 且 active=false 的情況為真，AND 則為假。',
        'session':'解碼首頁提供的 base64 JSON；將 role 設為 curator，重新編碼並以 lab_session cookie 請求 /session。'}[kind]
    elif index in (8,9):
        # Educational probable primes; independent RSA round-trip checks follow in audit.
        def getPrime(bits):
            while True:
                n=secrets.randbits(bits)|(1<<(bits-1))|1
                if any(n%d==0 for d in (3,5,7,11,13,17,19,23,29,31,37)):continue
                d=n-1;s=0
                while d%2==0:d//=2;s+=1
                for _ in range(32):
                    a=secrets.randbelow(n-3)+2;x=pow(a,d,n)
                    if x in (1,n-1):continue
                    for _ in range(s-1):
                        x=pow(x,2,n)
                        if x==n-1:break
                    else:break
                else:return n
        p,q=getPrime(160),getPrime(160);e=65537
        while math.gcd(e,(p-1)*(q-1))!=1:p,q=getPrime(160),getPrime(160)
        m=int.from_bytes(flag.encode(),'big')
        if index==8:
            # Explicitly disclosed educational factors: objective is RSA arithmetic.
            params={'p':p,'q':q,'e':e,'ct':pow(m,e,p*q),'encoding':'UTF-8, big endian'}
            description='虛構 RSA 算術實驗提供教育用質因數 p、q 與 e、ct。計算私鑰並還原訊息。這些參數只作教學，不保護任何真實資料。'
            solution='計算 n=p*q、phi=(p-1)*(q-1)、d=pow(e,-1,phi)，再 m=pow(ct,d,n)，以 big endian 轉 UTF-8。'
        else:
            r=getPrime(160)
            while math.gcd(e,(p-1)*(r-1))!=1:r=getPrime(160)
            params={'n1':p*q,'n2':p*r,'e':e,'ct1':pow(m,e,p*q),'ct2':pow(m,e,p*r),'encoding':'UTF-8, big endian'}
            description='虛構金鑰工廠產生兩組 RSA 公鑰，卻重用了同一個質因數。使用兩組模數找出關係，還原同一則訊息並重新加密驗證。'
            solution='gcd(n1,n2) 得到共用因數；分別計算 phi、d，解密 ct1/ct2，確認訊息相同且重新加密吻合。'
        files['parameters-'+token+'.json']=json.dumps(params,indent=2).encode()
    elif index==10:
        offset=secrets.choice([24,32,40]);value=secrets.randbelow(2**24)+2**24
        files['layout-'+token+'.json']=json.dumps({'model':'fictional stack, no native code execution','buffer_offset':0,'buffer_size':offset,'marker_offset':offset,'marker_size':4,'endianness':'little','target_marker':value,'memory_hex':('00'*(offset+4)),'task':'Find the offset and four marker bytes. Submit study{offset_hexbytes}, with decimal offset and lowercase hex bytes.'},indent=2).encode()
        flag='study{'+str(offset)+'_'+value.to_bytes(4,'little').hex()+'}'
        description='純資料 stack 模型，沒有原生程式或 shellcode。根據配置找出 marker 的 offset 與 little endian 四個 bytes，提交 study{十進位offset_小寫hexbytes}。例如格式 study{8_01000000}（非本題答案）。'
        solution='marker_offset 即 offset；target_marker.to_bytes(4,"little").hex() 得到四個 bytes，依題面格式組合。'
    else:
        # Independent components use only HTTP observation, XOR and format triage.
        parts=[secrets.token_hex(5) for _ in range(3)]
        files['terminal-'+token+'.http']=('HTTP/1.1 200 OK\r\nX-Lab-Receipt: '+parts[0]+'\r\nContent-Length: 0\r\n\r\n').encode()
        key=secrets.randbelow(254)+1
        files['message-'+token+'.json']=json.dumps({'key':key,'ciphertext_hex':bytes(b^key for b in parts[1].encode()).hex(),'operation':'byte XOR'}).encode()
        import io,zipfile
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:z.writestr('receipt-'+token+'.txt',parts[2])
        files['evidence-'+token+'.png']=out.getvalue()
        flag='study{'+'_'.join(parts)+'}'
        description='三個獨立的虛構實驗站：Web、Crypto、Forensics。每站找出一段 receipt；不需要新的知識。依 Web、Crypto、Forensics 順序，以 study{web_crypto_forensics} 合併提交。各站可獨立分析，不需連網。'
        solution='Web：從 HTTP response 標頭讀 X-Lab-Receipt。Crypto：對密文逐 byte XOR key。Forensics：辨識 ZIP magic、讀取內部 receipt。依指定順序合併。'
    assets=[]
    for name,body in files.items():
        path=folder/name;path.write_bytes(body)
        assets.append({'name':name,'path':str(path.relative_to(private)),'size':len(body),'sha256':hashlib.sha256(body).hexdigest(),'visibility':'owner'})
    item={'id':ident,'track':'ctf','title':TITLES[index]+(' · Reinforcement' if variant else ''),'subject':('web' if base in SERVICES else 'pwn' if index==10 else 'misc' if index==11 else 'forensics' if index==1 else 'crypto'),'year':2026,'collection':'Study Education','visibility':'owner','owner_user_id':'1','rights':'Study 自有教育素材；完全虛構資料。','source_url':'','source_path':str(folder.relative_to(private)),'description':description,'mode':'service' if base in SERVICES else 'offline','assets':assets,'flag_hashes':[hashlib.sha256(flag.encode()).hexdigest()],'solution':solution+'\n\n教師驗證旗標：'+flag,'difficulty':{'rank':1,'label':'入門','basis':'curriculum','explanation':'依單一教學目標設計。'},'readiness':'ready','readiness_label':'可開始練習','blockers':[]}
    curriculum(item,next(n for n,row in enumerate(ROWS,1) if row[1]==base))
    if base in SERVICES:item['service_fixture_sha256']=hashlib.sha256((folder/'service.json').read_bytes()).hexdigest()
    if base=='edu-stack-layout-101':item['expected_flag_format']='study{十進位offset_小寫hexbytes}'
    if variant:
        item.pop('path_position');item.pop('path_stage');item['reinforcement_of']=base
        item['description']='補強情境：虛構工作站 '+token+'。\n'+item['description']
    (folder/'manifest.json').write_text(json.dumps(item,ensure_ascii=False,indent=2))
    return item

def load(private):
    result=[]
    for iid in IDS:
        path=Path(private)/'education'/iid/'manifest.json'
        if path.exists():result.append(json.loads(path.read_text()))
    return result
