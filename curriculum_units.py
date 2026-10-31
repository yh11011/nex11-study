"""Content-based curriculum overlay, independent of question versions and order.

IDs are permanent identifiers, never textbook lesson numbers. Rules inspect only
question/passage text (not answers, concepts, year, or exam). Unmatched items stay
unclassified. Reference URLs describe naming, not evidence that every hit is a
particular publisher's lesson. Per-question match evidence stays in SQLite.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter

CHINESE_REFERENCE = 'https://cerclearning.tp.edu.tw/online/index/0'
CURRICULUM_REFERENCE = 'https://www.naer.edu.tw/PageSyllabus?fid=52'
MATH_REFERENCE = 'https://public.ehanlin.com.tw/pre-exam/gsat/104%E6%95%B8%E5%AD%B8%E8%A7%A3%E6%9E%90.pdf'
SUBJECTS = ('國語文', '英語文', '數學 A', '數學 B', '物理', '化學', '地科', '歷史', '地理', '公民', '國寫')


def rule(id, subject, name, pattern, aliases=(), reference=CURRICULUM_REFERENCE):
    return dict(id=id, subject=subject, name=name, pattern=pattern,
                aliases=list(aliases), reference=reference)


# Short quotation fingerprints recognize untitled excerpts; aliases identify
# the same work, never an edition's position in a book.
ARTICLES = [
    (1001, '燭之武退秦師', r'燭之武退秦師|若亡鄭而有益於君|越國以鄙遠', ()),
    (1002, '大同與小康', r'大同與小康|大道之行也|禮義以為紀', ()),
    (1003, '諫逐客書', r'諫逐客書|臣聞吏議逐客|泰山不讓土壤', ()),
    (1004, '鴻門宴', r'鴻門宴|項莊舞劍|沛公軍霸上', ()),
    (1005, '出師表', r'出師表|先帝創業未半|臣本布衣|親賢臣.{0,8}遠小人', ()),
    (1006, '桃花源記', r'桃花源記|晉太元中|阡陌交通.{0,8}雞犬相聞', ()),
    (1007, '師說', r'〈師說〉|《師說》|韓愈.{0,6}師說|師者.{0,4}所以傳道|古之學者必有師', ()),
    (1008, '始得西山宴遊記', r'始得西山宴遊記|自余為僇人|心凝形釋', ()),
    (1009, '虬髯客傳', r'虬髯客傳|虯髯客傳|虬髯客|虯髯客', ('虯髯客傳',)),
    (1010, '赤壁賦', r'(?<!後)赤壁賦|寄蜉蝣於天地|壬戌之秋|清風徐來.{0,6}水波不興', ('前赤壁賦',)),
    (1011, '項脊軒志', r'項脊軒志|項脊軒.{0,5}舊南閣子|庭有枇杷樹', ()),
    (1012, '晚遊六橋待月記', r'晚遊六橋待月記|西湖最盛.{0,4}為春為月', ()),
    (1013, '勸和論', r'勸和論|鄭用錫.{0,12}和', ()),
    (1014, '鹿港乘桴記', r'鹿港乘桴記', ()),
    (1015, '畫菊自序', r'畫菊自序', ()),
    (1016, '臺灣通史序', r'[臺台]灣通史序|[臺台]灣固無史也', ('台灣通史序',)),
    (1017, '庖丁解牛', r'庖丁解牛|臣之所好者道也|依乎天理.{0,8}批大郤', ()),
    (1018, '蘭亭集序', r'蘭亭集序|永和九年|群賢畢至.{0,8}少長咸集', ()),
    (1019, '醉翁亭記', r'醉翁亭記|環滁皆山也|醉翁之意不在酒', ()),
    (1020, '岳陽樓記', r'岳陽樓記|先天下之憂而憂|慶曆四年春', ()),
    (1021, '左忠毅公逸事', r'左忠毅公逸事|先君子嘗言.{0,8}左忠毅', ()),
    (1022, '馮諼客孟嘗君', r'馮諼客孟嘗君|長鋏歸來乎|狡兔有三窟', ()),
    (1023, '琵琶行', r'琵琶行|潯陽江頭夜送客|同是天涯淪落人', ()),
    (1024, '論語選', r'論語|子曰|孔子曰', ('論語選讀',)),
    (1025, '孟子選', r'《孟子》|〈孟子|孟子曰|生於憂患.{0,6}死於安樂', ('孟子選讀',)),
    (1030, '一桿稱仔', r'一桿[「『]?稱仔|秦得參', ('一桿「稱仔」',)),
    (1031, '狼之獨步', r'狼之獨步|我乃曠野裡獨來獨往的一匹狼', ()),
    (1032, '玉山去來', r'玉山去來', ()),
    (1033, '散戲', r'〈散戲〉|《散戲》|洪醒夫.{0,6}散戲', ()),
    (1034, '兩個孔明的文化玄機', r'兩個孔明的文化玄機', ()),
    (1035, '如果有人要送我一座山', r'如果有人要送我一座山', ()),
    (1036, '飛魚季', r'〈飛魚季〉|《飛魚季》|夏曼.{0,10}飛魚季', ()),
    (1037, '髻', r'〈髻〉|《髻》|琦君.{0,4}髻', ()),
    (1038, '天才夢', r'天才夢', ()),
    (1039, '第九味', r'第九味', ()),
    (1040, '指喻', r'〈指喻〉|《指喻》|方孝孺.{0,5}指喻', ()),
    (1041, '讀孟嘗君傳', r'讀孟嘗君傳', ()),
    (1042, '馮諼論', r'馮諼論', ()),
    (1043, '韓非子選讀', r'韓非子|扁鵲見蔡桓公', ()),
    (1044, '墨子選讀', r'墨子|公輸盤為楚造雲梯', ()),
    (1045, '紅樓夢選讀', r'紅樓夢|劉姥姥|賈寶玉|林黛玉', ()),
    (1046, '三國演義選讀', r'三國演義', ()),
    (1047, '聊齋志異選讀', r'聊齋[志誌]異|勞山道士', ('聊齋誌異選讀',)),
    (1048, '世說新語選讀', r'世說新語', ()),
    (1049, '詩經選讀', r'詩經|〈蒹葭〉|〈關雎〉', ()),
    (1050, '左傳選讀', r'左傳', ()),
    (1051, '牡丹亭選讀', r'牡丹亭', ()),
    (1052, '儒林外史選讀', r'儒林外史', ()),
    (1053, '離騷', r'〈離騷〉|《離騷》', ()),
    (1054, '壯遊', r'〈壯遊〉|《壯遊》', ()),
    (1055, '戰士，乾杯！', r'戰士[，,]乾杯', ()),
    (1056, '池上日記', r'池上日記', ()),
    (1057, '石壕吏', r'石壕吏', ()),
    (1058, '賣炭翁', r'賣炭翁', ()),
    (1059, '和好的藝術', r'和好的藝術', ()),
    (1060, '出走與回家', r'出走與回家', ()),
    (1061, '重回玉山', r'重回玉山', ()),
    (1062, '外送員不思議', r'外送員不思議', ()),
]
UNITS = [rule(i, '國語文', name, pattern, aliases, CHINESE_REFERENCE)
         for i, name, pattern, aliases in ARTICLES]


def add(subject, start, rows):
    for offset, (name, pattern) in enumerate(rows):
        UNITS.append(rule(start + offset, subject, name, pattern,
                          reference=MATH_REFERENCE if subject.startswith('數學') else CURRICULUM_REFERENCE))


add('國語文', 1100, [
    ('字音與字形', r'字音|讀音|注音|字形|錯別字|別字'),
    ('字義、詞語與成語', r'字義|詞義|詞語.{0,10}(?:填入|使用|運用)|填入.{0,10}(?:字詞|詞語)|成語'),
    ('文法與修辭', r'修辭|譬喻|借代|轉品|倒裝|意動用法|使動用法|詞性'),
    ('應用文與文化常識', r'應用文|書信|題辭|柬帖|對聯|稱謂|謙稱|敬稱|六書'),
])
add('英語文', 2000, [
    ('字彙與慣用語', r'字彙|詞彙|慣用語|慣用搭配|vocabulary|idioms?'),
    ('文法與句型', r'文法|句型|關係子句|分詞構句|假設語氣|grammar|conditional clauses?'),
    ('克漏字與文意選填', r'克漏字|文意選填|cloze|fill in (?:each |the )?blanks?'),
    ('篇章結構與段落銜接', r'篇章結構|段落銜接|sentence (?:insertion|order)|paragraph (?:order|organization)'),
    ('閱讀理解', r'閱讀下[列文]|閱讀測驗|reading (?:comprehension|passage)|according to the (?:passage|article)|(?:main idea|best title) of (?:the|this)'),
    ('翻譯與寫作', r'中譯英|英譯中|翻譯|作文|寫作|translate|translation|write (?:an? |a short )?(?:essay|composition)'),
    ('聽力理解', r'聽力|聽[完到]|聽語音|語音播出|錄音|listening|listen to'),
    ('字彙與句型綜合運用', r'字彙與句型|詞彙與句型'),
])
MATH = [
    ('數與式、多項式', r'多項式|餘式定理|因式定理|實數|絕對值'),
    ('指數與對數', r'指數|對數|log\b|log_|\\log|複利'),
    ('三角比與三角函數', r'三角|弧度|扇形|正弦|餘弦|正切|sin(?=\d|\s|\b)|cos(?=\d|\s|\b)|tan(?=\d|\s|\b)|\\sin|\\cos|\\tan'),
    ('直線與圓', r'圓方程式|圓的方程式|圓心|切線|直線方程式|直線的方程式'),
    ('平面向量', r'平面向量|二階行列式|平行四邊形|正射影|向量.{0,30}(?:內積|夾角|線性組合)|\\vec\{[a-z]\}'),
    ('空間向量與空間幾何', r'空間向量|空間中|空間坐標|空間座標|三垂線|四面體|正方體|長方體|三階行列式|外積|歪斜線'),
    ('空間中的平面與直線', r'平面方程式|平面的方程式|法向量|歪斜線|點到平面|點與平面|直線與平面'),
    ('矩陣與線性變換', r'矩陣|反方陣|線性變換|線性轉換|\\(?:p|b)?matrix|\\begin\{(?:p|b)?matrix\}'),
    ('排列組合與機率', r'排列|組合|機率|條件概率|抽出|擲.{0,5}(?:骰|硬幣)'),
    ('數據分析', r'標準差|相關係數|迴歸|回歸直線|散布圖|四分位|中位數'),
    ('數列與級數', r'數列|級數|等差|等比'),
    ('二次曲線', r'橢圓|雙曲線|拋物線.{0,12}(?:焦點|準線)|二次曲線'),
    ('極限與微積分', r'極限|微分|導函數|積分'),
]
add('數學 A', 3000, MATH)
add('數學 B', 3100, MATH)
add('物理', 4000, [
    ('直線運動與運動圖表', r'直線運動|等加速度|平均速度|瞬時速度|位移|位置.{0,4}時間|速度.{0,4}時間'),
    ('平面運動與拋體', r'拋體|拋射|斜拋|平拋|水平拋|鉛直上拋|垂直上拋|自由落體|相對速度|相對運動'),
    ('牛頓運動定律與力', r'牛頓|摩擦|受力|張力|滑輪|彈簧|虎克|胡克|視重|失重|斜面'),
    ('圓周運動與萬有引力', r'圓周運動|向心|萬有引力|克卜勒|克普勒|衛星|行星.{0,10}軌道'),
    ('動量、衝量與碰撞', r'動量|衝量|碰撞|反衝|爆裂'),
    ('功、能與能量守恆', r'動能|位能|力學能|功率|作功|做功|能量守恆'),
    ('靜力平衡與力矩', r'靜力|力矩|合力為零|力的平衡|受力平衡|轉動平衡'),
    ('波動、聲音與光', r'波長|頻率|繞射|干涉|折射|透鏡|聲波|都卜勒'),
    ('電與磁', r'電場|磁場|電流|電壓|電阻|電磁|電容|庫侖'),
    ('熱學與氣體', r'熱力學|比熱|熱容量|理想氣體|內能|氣體壓力|方均根速率'),
    ('近代物理', r'光電效應|能階|原子光譜|量子|相對論|核反應'),
])
add('化學', 5000, [
    ('物質組成與分離', r'混合物|純物質|蒸餾|過濾|層析|分離|物質狀態'),
    ('化學反應與計量', r'莫耳|化學計量|反應式.{0,8}平衡|限量試劑|質量守恆'),
    ('氧化還原', r'氧化還原|氧化數|氧化劑|還原劑|電池|電解'),
    ('氣體', r'氣體|分壓|波以耳|查理定律|給呂薩克'),
    ('溶液與溶解度', r'溶解度|溶液|蒸氣壓|拉午耳|滲透壓|依數性|沸點上升|凝固點下降|濃度'),
    ('原子結構與元素週期表', r'原子|同位素|電子組態|量子數|能階|游離能|週期表'),
    ('化學鍵與分子結構', r'化學鍵|共價鍵|離子鍵|金屬鍵|分子形狀|極性|氫鍵|凡得瓦|八隅體|路易斯結構'),
    ('反應熱與能量', r'反應熱|赫斯|反應焓|生成熱|燃燒熱|吸熱|放熱'),
    ('反應速率', r'反應速率|反應級數|活化能|催化|觸媒'),
    ('化學平衡', r'化學平衡|平衡常數|勒沙特列|沉澱平衡|溶解度積|Ksp|Kc|Kp'),
    ('酸鹼反應', r'酸鹼|滴定|緩衝溶液|pH\b|pOH\b|氫離子濃度'),
    ('有機化合物', r'有機化合物|烷類|烯類|炔類|醇類|酯類|官能基|聚合反應'),
])
add('地科', 6000, [
    ('地球構造與板塊運動', r'岩石圈|軟流圈|板塊|地殼|地函|地核|地震|火山|斷層'),
    ('地質作用與地球歷史', r'地層|地質年代|化石|古生代|中生代|新生代|沉積岩|變質岩|火成岩'),
    ('大氣與天氣', r'大氣|氣壓|地轉風|濕度|溼度|露點|氣團|氣塊|雲圖|颱風|鋒面|降雨|降水|成雲|天氣|探空'),
    ('海洋與海氣交互作用', r'海水|洋流|潮汐|海浪|溫鹽|聖嬰|反聖嬰|湧升流'),
    ('氣候變遷與永續環境', r'氣候|全球暖化|碳循環|溫室效應|永續|綠能|碳排'),
    ('天體觀測與天球', r'天球|星座|周日運動|視運動|望遠鏡|視差|星等|月相|日食|月食'),
    ('恆星與宇宙', r'恆星|赫羅圖|光譜型|哈伯|大霹靂|星系|超新星|宇宙|太陽活動|太空天氣'),
])
add('歷史', 7000, [
    ('古代文明的形成', r'兩河|美索不達米亞|蘇美|巴比倫|古埃及|尼羅河|古印度|古文明|死者之書|莎草紙|種姓|先秦|商周|諸子百家'),
    ('希臘與羅馬文明', r'希臘|雅典|斯巴達|羅馬|亞歷山大|希臘化|ancient Greek|Thucydides|Athens|Sparta|柏拉圖|亞里斯多德|蘇格拉底'),
    ('宗教與中古世界', r'基督教|基督宗教|中古|中世紀|封建制度|莊園|伊斯蘭|穆斯林|十字軍|哈里發|阿拔斯|巴格達|經院哲學|教父|上帝|信仰與理性'),
    ('近代歐洲的興起', r'文藝復興|人文主義|宗教改革|科學革命|啟蒙|大航海|地理大發現|哥倫布|達伽馬|好望角|麥哲倫'),
    ('革命與現代國家的形成', r'法國大革命|法國革命|工業革命|美國獨立|拿破崙|資本主義'),
    ('帝國主義與殖民擴張', r'帝國主義|殖民|開港|鴉片戰爭|瓜分|民族主義|克里米亞|鄂圖曼|奧斯曼'),
    ('世界大戰與戰間期', r'第一次世界大戰|一戰|第二次世界大戰|二戰|法西斯|納粹|希特勒|凡爾賽|經濟大恐慌'),
    ('冷戰與戰後世界', r'冷戰|蘇聯|美蘇|北約|華沙公約|代理人戰爭|非殖民|第三世界|不結盟運動|越戰|韓戰|柏林圍牆'),
    ('全球化與當代世界', r'全球化|全球秩序|人權|多元文化|歐盟|蘇聯解體|APEC|世界貿易組織'),
    ('臺灣歷史', r'[臺台]灣|日治|鄭成功|二二八|美麗島|戒嚴'),
    ('東亞歷史變遷', r'明治|幕府|德川|維新|清朝|清帝國|朝鮮|中國|中華民國|中華人民共和國|秦朝|漢朝|唐朝|宋朝|宋代|明朝|元朝|蒙古汗國|忽必烈'),
])
add('地理', 8000, [
    ('農業活動與糧食議題', r'農業|農作|糧食|大米|熱帶栽培|綠色革命|耕作|畜牧|稻作'),
    ('工業區位與產業發展', r'工業|產業|韋伯|群聚|園區|供應鏈|國際分工'),
    ('都市與鄉村', r'都市|都會|城鄉|中地理論|克里斯多勒|都市化'),
    ('人口與遷移', r'人口|移民|遷移|勞動力|少子化|高齡化'),
    ('全球化與區域發展', r'全球化|世界體系|區域發展|南北差距|布蘭登線|布朗特|低度發展|核心.{0,8}邊陲|自由貿易|東協|歐盟|區域整合|產地規則|關稅'),
    ('環境變遷與永續發展', r'環境變遷|永續|氣候變遷|全球暖化|碳排|生態足跡'),
    ('地形與自然環境', r'地形|河川|河流|季風|降水|氣候|板塊|地震|土壤'),
    ('地圖與地理資訊', r'地圖|比例尺|等高線|地理資訊|GIS\b|GPS\b|經緯度|遙測'),
])
add('公民', 9000, [
    ('人權與憲法', r'人權|基本權|憲法|言論自由|法律明確性|人身自由|結社自由|比例原則|合憲'),
    ('民主政治與政府體制', r'總統|內閣|雙首長|權力分立|立法院|行政院|司法院|監察院|考試院|民主|選舉|公投|中央政府|地方政府'),
    ('刑法與刑事程序', r'刑法|刑事|偵查|起訴|檢察官|罪刑法定|阻卻違法|罪責|刑罰|少年事件處理'),
    ('民法與生活', r'民法|契約|消滅時效|婚姻|繼承|行為能力|權利能力|法定代理|侵權|損害賠償|所有權|物權'),
    ('市場供需與價格', r'供給|需求|供需|市場均衡|均衡價格|價格管制|經濟剩餘|無謂損失|消費者剩餘'),
    ('市場失靈與政府政策', r'外部效果|外部成本|外部利益|公共財|市場失靈|資訊不對稱'),
    ('總體經濟與經濟福祉', r'GDP\b|國內生產毛額|國民所得|通貨膨脹|失業率|經濟成長'),
    ('國際貿易與匯率', r'比較利益|國際貿易|自由貿易|貿易障礙|匯率|外匯|關稅|WTO\b'),
    ('社會文化與公民參與', r'社會運動|公民參與|多元文化|性別|社會階層|社會福利|媒體識讀'),
])
add('國寫', 9500, [
    ('知性寫作', r'知性|分析.{0,10}論述|圖表.{0,15}(?:說明|分析)'),
    ('情意寫作', r'情意|抒情|自身.{0,10}經驗|個人.{0,10}經驗'),
])
# Additional curriculum units use a separate range to keep every existing ID.
add('公民', 9100, [
    ('行政法與行政救濟', r'行政法|行政程序|行政處分|行政訴訟|訴願|依法行政|警察.{0,25}(?:取締|執法|罰單)'),
    ('勞動權益與保障', r'勞動基準法|勞基法|勞工|勞動權|最低工資|基本工資|工時'),
    ('經濟選擇與資源分配', r'稀少性|稀缺|資源分配|機會成本|邊際效益|經濟學分析'),
    ('市場競爭與公平交易', r'公平交易法|企業併購|獨占|寡占|壟斷|聯合行為'),
])
add('地理', 8100, [
    ('東南亞', r'東南亞|泰國|越南|菲律賓|印尼|印度尼西亞|馬來西亞|新加坡|緬甸|柬埔寨|寮國|南海|麻六甲'),
    ('南亞', r'南亞|印度(?!尼|洋)|巴基斯坦|孟加拉|斯里蘭卡|尼泊爾'),
    ('東北亞與中國', r'東北亞|中國|日本|韓國|南韓|北韓|朝鮮|蒙古'),
    ('西亞與北非', r'西亞|北非|中東|沙烏地|伊朗|伊拉克|土耳其|埃及|以色列'),
    ('歐洲', r'歐洲|西歐|東歐|北歐|英國|法國|德國|義大利|西班牙|波蘭|俄羅斯'),
    ('美洲', r'美洲|美國|加拿大|墨西哥|巴西|阿根廷|智利|秘魯|加勒比海'),
    ('大洋洲', r'大洋洲|澳洲|澳大利亞|紐西蘭|太平洋島國'),
    ('臺灣', r'[臺台]灣|[臺台]北|[臺台]中|高雄|桃園|[臺台]南'),
    ('非洲', r'非洲|撒哈拉|衣索比亞|奈及利亞|肯亞|南非'),
])
COMPILED = [(unit, re.compile(unit['pattern'], re.I)) for unit in UNITS]
assert len({unit['id'] for unit in UNITS}) == len(UNITS)


def text_of(q):
    # Strip extracted inline options to avoid classifying distractor titles.
    stem = str(q.get('stem') or q.get('body') or '')
    stem = re.split(r'[（(][A-EＡ-Ｅ][）)]', stem)[0]
    return unicodedata.normalize('NFKC', str(q.get('passage_text') or '') + '\n' + stem).strip()


def classify(q):
    text = text_of(q)
    compact = re.sub(r'\s+', '', text) if q.get('subject') == '國語文' else text
    hits = []
    for unit, pattern in COMPILED:
        if unit['subject'] != q.get('subject'):
            continue
        match = pattern.search(compact)
        if match:
            hits.append((unit['id'], match.group(0)))
    # Reading is a content unit for non-textbook passages; named works have
    # their own IDs. Require a substantive passage, not a missing-context prompt.
    if q.get('subject') == '國語文' and not any(i < 1100 for i, _ in hits):
        if len(compact) >= 120 and re.search(r'下文|引文|甲文|乙文|閱讀|文意|作者|文章', compact):
            hits.append((1199, '具備閱讀文章與文意提問'))
    if q.get('subject') == '英語文':
        # The source identifier retains the original paper's explicit section
        # label. This is useful for audio-only items and never infers from year.
        section = str(q.get('source_id', ''))
        if re.search(r'-(?:[^-]*_)?(?:字彙題|詞彙題|字彙測驗)-', section):
            if not any(i == 2000 for i, _ in hits):
                hits.append((2000, '原卷字彙大題'))
        if (not hits and 5 <= len(re.findall(r'\b[a-zA-Z]{2,}\b', text)) <= 80
                and re.search(r'_{2,}', text) and not re.search(r'第.{0,10}題.{0,5}題組|上文|passage|article', text, re.I)):
            hits.append((2007, '獨立英文句子的字詞／句型填空'))
        if re.search(r'-(?:圖片聽解|看圖辨義|對答|短文聽解|長篇聽解|聽力[^-]*)-', section):
            if not any(i == 2006 for i, _ in hits):
                hits.append((2006, '原卷聽解大題'))
        if re.search(r'-(?:翻譯題|中譯英|英文作文)-', section):
            if not any(i == 2005 for i, _ in hits):
                hits.append((2005, '原卷翻譯／寫作大題'))
        if re.search(r'-(?:文意選填|綜合測驗|克漏字)-', section) or (
                len(re.findall(r'\b[a-zA-Z]{2,}\b', text)) >= 40 and re.search(r'_{2,}\s*\d+\s*_{2,}', text)):
            if not any(i == 2002 for i, _ in hits):
                hits.append((2002, '具備原卷克漏字大題或篇章填空'))
        if re.search(r'-(?:閱讀測驗|閱讀理解)-', section):
            if not any(i == 2004 for i, _ in hits):
                hits.append((2004, '原卷閱讀測驗大題'))
    return hits


UNITS.append(rule(1199, '國語文', '課外閱讀與跨文本閱讀', '', reference=CHINESE_REFERENCE))


def init_schema(c):
    # execute, not executescript: callers own the surrounding transaction.
    c.execute('''CREATE TABLE IF NOT EXISTS curriculum_units (
        id INTEGER PRIMARY KEY, subject TEXT NOT NULL, name TEXT NOT NULL,
        aliases TEXT NOT NULL, reference_url TEXT NOT NULL)''')
    c.execute('''CREATE TABLE IF NOT EXISTS question_units (
        source_id TEXT NOT NULL, unit_id INTEGER NOT NULL REFERENCES curriculum_units(id),
        content_digest TEXT NOT NULL, evidence TEXT NOT NULL,
        PRIMARY KEY (source_id, unit_id))''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_question_units_unit ON question_units(unit_id, source_id)')


def sync_units(c, questions):
    """Idempotent overlay refresh within the caller's catalog transaction.

    Inactive sources keep their associations for history. Active sources are
    re-evaluated to avoid carrying stale classification across content changes.
    """
    init_schema(c)
    c.executemany('''INSERT INTO curriculum_units VALUES(?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET subject=excluded.subject,name=excluded.name,
        aliases=excluded.aliases,reference_url=excluded.reference_url''',
        [(u['id'], u['subject'], u['name'], json.dumps(u['aliases'], ensure_ascii=False), u['reference']) for u in UNITS])
    for q in questions:
        source_id = q['source_id']
        c.execute('DELETE FROM question_units WHERE source_id=?', (source_id,))
        if q.get('subject') not in SUBJECTS:
            continue
        digest = hashlib.sha256(text_of(q).encode()).hexdigest()
        c.executemany('INSERT INTO question_units VALUES(?,?,?,?)',
                      [(source_id, unit, digest, evidence) for unit, evidence in classify(q)])


def unit_sources(c, unit_id, subject=''):
    """None denotes no filter; an empty set must never mean all questions."""
    if not unit_id:
        return None
    unit = c.execute('SELECT subject FROM curriculum_units WHERE id=?', (unit_id,)).fetchone()
    if unit is None or (subject and unit[0] != subject):
        raise ValueError('單元不存在或不屬於所選科目')
    return {row[0] for row in c.execute('SELECT source_id FROM question_units WHERE unit_id=?', (unit_id,))}


def unit_catalog(c, ready):
    """Count distinct currently eligible questions, not joined associations."""
    eligible = {q['source_id'] for q in ready}
    counts = Counter()
    classified = set()
    for source_id, unit_id in c.execute('SELECT source_id,unit_id FROM question_units'):
        if source_id in eligible:
            counts[unit_id] += 1
            classified.add(source_id)
    units = [dict(id=row[0], subject=row[1], name=row[2], ready=counts[row[0]])
             for row in c.execute('SELECT id,subject,name FROM curriculum_units ORDER BY id') if counts[row[0]]]
    return units, classified
