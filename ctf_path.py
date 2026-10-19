"""Versioned curriculum metadata; never replaces original challenge content."""
STAGES = ['基本調查能力', 'Crypto / Reverse 基礎', 'Web 基礎', 'Crypto 主線', 'Forensics', 'Reverse Engineering', 'Binary Security 基礎', 'Web 綜合', 'Mini CTF']
# stage, stable challenge ID, concept
ROWS = [
(1,'edu-encoding-relay','encoding'),(1,'edu-file-triage-101','file-triage'),
(1,'nyu-2023q-for-1black0white','file-triage'),(1,'nyu-2016q-for-evidence_zip','file-triage'),
(1,'nyu-2013q-msc-networking_1','network-evidence'),(1,'nyu-2015q-for-pcapin','network-evidence'),
(2,'nyu-2023q-rev-baby_s_first','reverse'),(2,'nyu-2020q-cry-perfect_secrecy','xor'),
(2,'edu-xor-101','xor'),(2,'nyu-2017q-cry-another_xor','xor'),
(3,'edu-http-request-101','http'),(3,'nyu-2021q-web-no_pass_needed','query-logic'),
(3,'edu-hidden-surface','hidden-surface'),(3,'nyu-2021q-web-poem_collection','hidden-surface'),
(3,'edu-access-control-101','access-control'),(3,'edu-database-query-logic-101','query-logic'),
(3,'csaw2025-web-orion-override','http-parameters'),(3,'edu-session-trust-101','session-trust'),
(4,'nyu-2021q-cry-crack_me','crypto-analysis'),(4,'nyu-2021f-cry-collision_course','hash-collision'),
(4,'csaw2025-crypto-obligatory-rsa','rsa-shared'),(4,'edu-rsa-fundamentals-101','rsa'),
(4,'edu-rsa-fundamentals-102','rsa-shared'),(4,'nyu-2019q-cry-des2bites','block-cipher'),
(4,'nyu-2015q-cry-bricks_of_gold','block-cipher'),(5,'nyu-2015q-for-sharpturn','file-triage'),
(5,'nyu-2015q-for-flash','file-triage'),(5,'nyu-2017q-for-missed_registration','file-triage'),
(5,'nyu-2021q-for-lazy_leaks','network-evidence'),(6,'nyu-2020q-rev-baby_mult','reverse'),
(6,'nyu-2023q-rev-rebug_1','reverse'),(6,'nyu-2023q-rev-baby_s_third','reverse'),
(6,'nyu-2023q-rev-whataxor','xor'),(7,'nyu-2016q-pwn-warmup','stack'),
(7,'edu-stack-layout-101','stack'),(7,'nyu-2021q-pwn-password_checker','stack'),
(7,'nyu-2023q-pwn-puffin','stack'),(7,'nyu-2023q-pwn-target_practice','stack'),
(8,'csaw2025-web-gradebook','web-composition'),(9,'edu-qualification-mini-ctf-1','recognition')]
# objective, observation, direction, cause, defense
CONCEPTS = {
'encoding': ('辨識並逐層還原可逆編碼','記下字元集合、長度與每層轉換結果。','先判斷十六進位，再檢查解碼後是否仍是可辨識編碼。','編碼只是資料表示方式，不提供機密性。','機密資料需使用標準加密與金鑰管理。'),
'file-triage': ('依檔案內容與結構整理證據','比較副檔名、magic bytes、可讀字串及內部目錄。','先辨識真正格式，再用對應解析器檢查結構與異常。','副檔名和顯示名稱不保證真實內容。','依內容驗證格式，保留原件與雜湊。'),
'network-evidence': ('從流量紀錄重建訊息','留意協定、方向、時間順序與分段。','沿同一條連線整理 payload，區分 metadata 與內容。','通訊資料可能在多個封包留下可重建證據。','保護傳輸機密性並限制敏感紀錄保存。'),
'reverse': ('追蹤程式的輸入到輸出轉換','觀察字串、常數、分支與比較條件。','把驗證流程寫成運算式，逆推候選輸入再驗證。','程式中的驗證邏輯可透過分析還原。','勿將客戶端邏輯當作秘密或授權邊界。'),
'xor': ('運用 XOR 的可逆性還原資料','比較輸出位元組與已知輸入或金鑰關係。','利用 a XOR b XOR b = a，確認金鑰長度與重複方式。','重複或已知的遮罩不能提供可靠加密。','使用標準認證加密並確保 nonce 不重複。'),
'http-parameters': ('辨識重複 HTTP 參數的解析差異','觀察相同參數出現一次與多次時的型別差異。','比較純量與陣列的驗證分支，確認兩者是否檢查相同 session 權限。','解析器可能把重複參數轉為陣列，而應用程式漏做相同授權。','拒絕不預期的重複參數，統一型別與授權檢查。'),
'http': ('辨識 HTTP 請求方法與標頭','檢查 method、path、headers 與 response status。','逐項與介面說明比對；URL 相同不代表請求相同。','伺服器行為取決於整個請求。','在伺服器端明確驗證方法、內容與權限。'),
'hidden-surface': ('從網站自身線索辨識隱藏入口','觀察頁面原始碼、連結與路徑參數。','只沿 sandbox 給出的路徑推理，檢查資源如何選取。','沒有顯示在導覽列的資源仍可能被直接讀取。','資源需獨立授權，並限制允許讀取的路徑。'),
'access-control': ('分辨身分識別與資源授權','觀察識別碼、cookie 與回應的擁有者。','比較同一功能對不同虛構資源的檢查。','知道資源 ID 不表示擁有存取權。','每次請求檢查使用者與資源的授權關係。'),
'query-logic': ('理解資料查詢中的布林條件','比較條件括號、AND／OR 與回傳資料。','把查詢條件當布林運算，先畫出真值關係再測試。','文字拼接可能讓資料改變原本的查詢語意。','使用參數化查詢並固定授權條件。'),
'session-trust': ('辨識未驗證的客戶端 session 宣告','觀察 cookie 的編碼與角色欄位。','解碼不等於驗證；確認伺服器是否信任可修改欄位。','客戶端可修改的角色資料不可信。','驗證 session 簽章並在伺服器管理授權。'),
'rsa': ('以小型教育 RSA 參數重建私鑰','確認 p、q、e、密文與位元組順序。','由已提供的 p、q 計算 n、phi 與模反元素後解密。','過小的 RSA 模數可被直接分解。','採用經審查函式庫、安全金鑰長度與標準填充。'),
'rsa-shared': ('辨認 RSA 模數共用因數','比較兩組公開模數與密文。','先計算 gcd；發現非平凡因數後分別驗證解密結果。','生成金鑰的亂數不足可能造成共用質因數。','使用安全亂數並檢查金鑰品質。'),
'crypto-analysis': ('從密碼程式辨認可逆轉換','閱讀附帶程式的運算順序與參數。','將每一步運算拆開，逐步逆轉並重新加密驗證。','自製加密容易保留可分析的結構。','採用標準且經審查的密碼協定。'),
'hash-collision': ('理解不同輸入的雜湊碰撞','留意驗證比較的是原文還是 digest。','核對所用雜湊、輸入格式及碰撞限制。','雜湊相同不等同原文相同。','採用現代抗碰撞雜湊並設計明確驗證語意。'),
'block-cipher': ('辨認區塊密碼的結構弱點','比較區塊邊界、重複模式及金鑰空間。','先分析原題的模式與金鑰生成方式，再選驗證方法。','弱金鑰與錯誤模式會破壞區塊密碼保護。','使用認證加密、安全金鑰與正確 nonce。'),
'stack': ('理解 stack 中資料與控制資訊的位置','觀察 buffer 長度、欄位 offset、位元組序與程式保護。','畫出位址配置，以邊界測試驗證相鄰資料的關係。','未限制輸入長度可能覆寫相鄰記憶體。','使用記憶體安全語言、長度檢查與編譯器保護。'),
'web-composition': ('連結已學 Web 信任邊界概念','比較使用者輸入、教師操作與 session 的信任來源。','先畫資料流，再檢查授權與瀏覽器如何處理內容。','多個小的信任錯誤可能組成完整漏洞。','輸出編碼、明確授權及正確 CSRF 防護需要同時成立。'),
'recognition': ('自行選擇已學過的分析方法','分別觀察三份材料的格式與結構。','將各線索對應 HTTP、XOR 與檔案辨識，分開驗證。','外觀不同的材料可能使用相同核心概念。','依證據選擇檢查方法，避免只記住題目答案。')}

def curriculum(item, position):
    stage, iid, concept = ROWS[position-1]
    objective, observation, direction, cause, defense = CONCEPTS[concept]
    item.update(path_position=position, path_stage=stage, learning_objective=objective,
                concept=concept, prerequisites=[ROWS[position-2][1]] if position>1 else [],
                expected_flag_format='csawctf{…} / flag{…}（依原題）' if not iid.startswith('edu-') else 'study{…}',
                hints=[f'概念方向：{objective}。', observation, direction],
                learning_card={'Core Concept':objective,'Recognition Signal':observation,
                               'Why It Matters':cause,'Defensive Principle':defense})
    return item

# Participant hints deliberately stop before executable payloads or final answers.
SPECIFIC = {
'nyu-2023q-for-1black0white':('將數字資料視為圖像表示。','觀察每列整數轉二進位後的位數，與 QR code 的方形結構比較。','將每列補到相同寬度，以 1／0 畫黑白格；檢查 finder patterns。','每個十進位數轉二進位並補齊 29 位，依原順序畫列；加白色邊界後用本機 QR reader 解碼。'),
'nyu-2016q-for-evidence_zip':('損壞的檔案也可能保留有效 metadata。','比較 ZIP local header 與 central directory 的 CRC、大小和壓縮類型。','不要只嘗試解壓；觀察各 entry 的 CRC 是否像可讀的四個 bytes。','依 central directory 的 entry 順序，將 CRC32 以 big endian 四個 bytes 串接，去掉結尾 AA padding。原題刻意破壞壓縮 metadata。'),
'nyu-2013q-msc-networking_1':('封包檔本身就是證據。','先辨識協定，再檢查各封包的可讀 payload。','依連線與順序追蹤資料，不需要連線到封包中的位址。','以本機封包解析器開啟 networking.pcap；列協定、追蹤 stream 並搜尋 flag 格式，保留對應封包作證據。'),
'nyu-2020q-cry-perfect_secrecy':('同一遮罩使用兩次會保留影像關係。','比較兩張圖尺寸與對齊方式。','逐像素 XOR 後，觀察是否浮現另一層可逆文字編碼。','將 image1、image2 轉成相同二值模式後逐像素 XOR；讀出圖中的 Base64 字串，再解碼。'),
'nyu-2017q-cry-another_xor':('重複金鑰 XOR 可利用已知格式。','觀察明文可能的旗標前綴，以及密文長度和尾端摘要。','以已知前綴推導部分 key，嘗試 key 長度並檢查可讀性與摘要一致性。','利用 flag{ 前綴恢復部分重複 key；明文結構為 flag|key|hash(flag+key)，沿自含 key 區段擴充已知 key，最後核對摘要。'),
'nyu-2021q-web-no_pass_needed':('字串清理不等同安全查詢。','比較使用者名稱中空白與特定字詞被移除的順序。','思考單次取代是否會留下原本被禁止的字詞，以及引號後的 SQL 條件。','只在本機 sandbox：原作者 username 範例 adadminmin\'-- 經單次 admin 移除後留下 admin\'--，關閉字串並註解密碼條件；驗證原題回應。'),
'nyu-2021q-web-poem_collection':('頁面選擇可能直接對應檔案路徑。','觀察詩歌連結的參數和出錯訊息。','若伺服器把參數直接當相對路徑，父目錄與目前目錄的關係是什麼？','在本機 sandbox 的詩歌路由比較正常 poem 參數與父目錄路徑；原題 PHP file_get_contents 未限制路徑，可從 poems 目錄讀 ../flag.txt。'),
'csaw2025-web-orion-override':('同名 HTTP 參數可能改變資料型別。','觀察 dashboard 的 admin 參數被視為字串或陣列。','比較兩條分支有沒有都檢查 session 權限；只在本機服務測試。','在本機 sandbox 中，原程式對重複 admin 參數採用陣列分支，只看最後一值而未驗證 session。以 admin=false&admin=true 觀察管理介面，再依頁面 abort 操作取得旗標。'),
'csaw2025-crypto-obligatory-rsa':('兩組 RSA 公鑰可能並不獨立。','比對 n1、n2 與共用 e；密文名稱是 ct1、ct2。','求兩個模數的最大公因數，檢查是否為非平凡因數。','p=gcd(n1,n2)，各自計算 q=n/p、phi=(p-1)*(q-1)、d=e 的模反元素，解密密文並轉 big endian bytes；兩組結果及重新加密必須一致。'),
'nyu-2021f-cry-collision_course':('短摘要不能可靠隱藏有限範圍識別碼。','讀取 encrypt_database.py 的 salt 長度、ID 範圍與摘要截斷。','用多筆資料共同限制 salt 候選，再重建原 ID 串接作為解密密碼。','依附帶程式列舉三位英數 salt 及 0..500 的原 ID，計算 MD5 前四字元，要求同一 salt 符合所有資料列；串接還原 ID，使用附帶 AES 格式解密 password.bin。'),
'nyu-2015q-for-sharpturn':('版本控制物件也是可驗證的證據。','觀察 Git 物件完整性與損壞物件。','沿 git fsck 指出的物件定位內容與雜湊不一致的部分。','先複製附件到隔離工作區，沿原題 git fsck 提示定位損壞物件；比較 commit/tree/blob 引用與雜湊，修復小範圍損壞後檢視歷史內容。')}

def enrich(item,folder):
    specific=SPECIFIC.get(item['id'])
    if specific:
        item['hints']=list(specific[:3])
        item['solution']=specific[3]+'\n\n'+item.get('solution','')
    # Reviewed author text is teacher-only; no upstream code is executed.
    p=folder/'hints/solution.md'
    if p.is_file() and not p.is_symlink() and p.stat().st_size<30000:
        item['solution']+='\n\n原作者教師解法：\n'+p.read_text(errors='replace')
    return item
