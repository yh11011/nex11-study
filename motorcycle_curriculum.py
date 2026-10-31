"""Reviewed study units for the official 115.1 bank; no source questions stored here.

Core coverage is distinct from a narrower remediation skill. Rules explain the
actual decision being tested, rather than supplying one generic tip per topic.
"""
import hashlib
import re

VERSION = 'motorcycle-curriculum-v2'
# code, label, representative source numbers, decision rule (original teaching copy)
UNIT_ROWS = [
 ('load','載物尺寸與重量',[1,2,3,4,14,291],'先辨別車種，再分開判斷尺寸與重量：載物高度不超過肩部、寬度不超過把手外緣各10公分；車尾伸出自後輪軸起不超過半公尺。普通重型80公斤、普通輕型50公斤。'),
 ('passenger','載人資格與坐姿',[7,8,121,131,278,617],'小型輕型不能載人；普通輕型、重型有固定後座時限載1人，應正面跨坐。載人後不能再載妨礙安全的物品。不要把普通輕型與小型輕型混為一談。'),
 ('accident','事故現場處置',[30,31,74,75,76],'先區分有無傷亡：有人受傷要救護並報警；無人傷亡且車能行駛，先標繪或拍照，再移到不妨礙交通處，仍須報警。不能把移車當成離開現場。'),
 ('firstaid','傷患處置與求援',[18,37,45,47,51,65],'事故後先注意現場安全並求援；題目若涉及骨折或疑似脊椎受傷，不要任意搬動傷處。有大量出血時應處理出血，而不是為了擺姿勢先移動傷患。'),
 ('alcohol','酒精與藥物影響',[81,87,89,125,146],'飲酒會縮小視野、影響判斷。分清行政禁止駕車的吐氣值0.15毫克／公升與刑責題中的0.25毫克／公升，不可混記；服藥影響反應也應避免駕駛。'),
 ('alcohol_penalty','酒駕初犯、再犯與拒測',[94,103,108,139,142,143],'先圈出初犯、10年內再犯、拒測或肇事，再對應處分；初犯的吊扣不能套用到拒測的吊銷。機車再犯9萬元、拒測18萬元，不能與四輪汽車的金額互換。'),
 ('fatigue','疲勞與身體狀況',[80,124,126,132],'精神不濟就到安全地點停車休息，恢復後再騎；不能以目的地近、放慢速度或勉強提神代替休息。'),
 ('phone','手機與分心',[86,96,122,127],'行車及停等紅燈時都不要使用手機；需使用時先停靠安全處。停紅燈仍在交通流程中，不等於已安全停車。'),
 ('license','駕照資格與車種',[260,285,294,462,464,467],'先核對駕照種類與車輛排氣量：普通重型逾50至250cc，大型重型逾250cc。一般機車考照須滿18歲；不要把汽車駕照直接當成機車駕照。'),
 ('registration','牌照、過戶與檢驗',[162,163,164,293,337,340],'車輛牌照與駕駛人的駕照是兩件事。買賣須過戶、報廢須繳回牌照；機車出廠滿5年過戶須臨時檢驗，不能借用別台車的號牌。'),
 ('penalty','違規記點與駕照處分',[273,274,295,296,457,465],'區分吊扣（暫時停止使用）、吊銷及註銷；處分期間不能照常駕車。記點題留意期間與累計門檻：1年12點吊扣2個月，不能只背一個數字。'),
 ('insurance','強制險保障與投保',[307,324,390,392,395,396],'強制險主要處理事故中人的傷亡，不是車損保險；依題目分清駕駛人、乘客與對方。保單期滿要續保，異動登記或過戶時有效期間至少須滿30日。'),
 ('rail','平交道停看聽',[343,344,376,383,384,387],'警鈴、閃光或柵欄開始作動就不能搶越。設備沒有警示也仍須停看聽、確認沒有火車；與前車保持距離，避免停在軌道上。'),
 ('tire','胎壓、胎紋與爆胎',[181,183,187,191,208,232],'胎壓過低易磨兩側，過高易磨中央；行車前冷胎量測，磨耗到指示點就更換。爆胎先放鬆油門、穩住車身，不要急煞。'),
 ('brake','煞車操作與機件',[147,168,213,214,222,249],'速克達通常右手前煞、左手後煞，操作須配合路面與車況；緊急煞車先放油門再配合前後煞車，避免猛拉鎖死。異音須檢修。'),
 ('maintenance','行前檢查與保養',[173,174,221,223,229,230],'出發前檢查燈光、煞車、輪胎及後視鏡。機油要在平坦處、熄火靜置後依手冊量測；僅有汽油不代表車況安全。'),
 ('helmet','安全帽選購與使用',[199,200,224,225,226,243],'選合格安全帽並正戴、扣緊帽帶；受強烈撞擊後即使外觀完整也不宜繼續使用，保護結構可能已受損。'),
 ('lighting','頭燈、近光與霧燈',[779,781,782,795,796,799],'夜間會車與跟車使用近光燈以免眩目。隧道、濃霧或大雨視線不清要開頭燈；霧燈有適用情境，不是天色稍暗就可任意使用。'),
 ('start','起駛與變換車道',[149,150,305,649,657,780,801],'先打方向燈、看後視鏡並擺頭確認死角，再讓行進中的車與人優先；打方向燈只是在告知意圖，不會自動取得路權。'),
 ('turn','轉彎、待轉與迴轉',[577,599,600,601,603,604,605,606],'先依標誌、標線確認是否須兩段式轉彎，再決定位置與燈號。需待轉時不能因深夜車少省略；禁止左轉的路段也不能迴轉。一般轉彎前30公尺顯示方向燈。'),
 ('overtake','超車限制與方向',[618,629,643,644,650,753,755,766],'先判斷能不能超車，再判斷怎麼超。彎道、隧道、路口、平交道等禁止超車處，或對向有來車時，應放棄超車；允許超車時由左側超越。'),
 ('speed','無速限標示時的速度',[115,620,621,625,776,777,778],'有速限先依標示；無標示時分三種條件：一般道路50、快慢車道分隔線的慢車道40、未劃車道線或行車分向線的道路30公里／小時。'),
 ('distance','前後車距與左右間隔',[622,628,631,634,751,756,760,768,774],'前後距離要能隨時煞停；一般會車或左右相鄰間隔至少半公尺。靠路邊停車車輛要留至少1公尺，防範車門突然打開，不能把這兩種間隔混用。'),
 ('slippery','濕滑路面與積水',[239,246,251,362,363,364,403],'積水、標線、人孔蓋及鐵板會降低抓地力，先減速，避免在上方急煞急轉；通過積水後留意煞車效果，不因路程短而加速。'),
 ('weather','濃霧、落石與施工',[25,286,287,288,368,477,478,608],'視線受阻時減速、開適當燈光並拉長距離；落石、土石流或施工路段需觀察周圍與管制指示，不能隨意停在危險區。'),
 ('pedestrian','行人停讓',[487,492,497,549,553,556,559],'接近行人穿越道先減速，有人穿越就停讓；自己綠燈、對方違規或路口沒畫穿越道，都不是忽略行人的理由。'),
 ('priority','無號誌路口與圓環路權',[490,494,499,548,554,578],'先看指揮、標誌及幹支線，再看車道數與轉彎關係；同為直行、車道數相同時左方車讓右方車，圓環外車讓環內車。'),
 ('large_vehicle','大型車死角與內輪差',[123,245,560,562,566,567,572],'轉彎時後輪軌跡比前輪靠內，車長越長需要的空間越大；不要與大型車並行或鑽右側，看到右轉燈應減速留在後方。'),
 ('anticipation','預判風險與車速後果',[241,404,476,607,616,758,805,806],'防禦駕駛要預先想「誰可能突然出現」：球滾出可能跟著小孩，路側有人車就先減速準備煞停。守法也不能假設別人一定守法。'),
 ('parking','停車與臨時停車',[100,102,275,277,453,488,489,655],'臨時停車不超過3分鐘且保持能立即駛離；禁臨停也禁停車。路口10公尺內與行人穿越道不可臨停，不能因只停一下就忽略。'),
 ('lanes','機車車道與匯流',[619,623,627,633,635,641,642,752,762,763],'先依標誌標線選車道；沒有規定時依道路型態判斷，不得上人行道。兩車道縮成一車道先讓直行車道，無直行車道時外側讓內側。'),
 ('lines','標線顏色與虛實',[425,426,524,525,526,589,759,769,770],'先分清同向與對向、實線與虛線，再看用途。雙黃實線禁止跨越，不因對向暫時無車就可超車；停止線與行人穿越道不是停車格。'),
 ('signals','燈號與停止線',[482,500,501,502,544,550,555,558,595],'閃紅要先停再開、閃黃減速注意；紅燈應停在停止線後，不能先進待轉區。綠燈仍須確認行人及路口有無壅塞。'),
 ('police','交通指揮與手勢',[527,528,529,530,531,532,533,534,557],'交通指揮人員手勢與燈號不一致時，以人員指揮為準。看圖時分清警察面向、手掌方向及對哪一方來車指示，不可只看手臂高低。'),
 ('warning_sign','警告標誌辨識',[67,68,69,70,71,509,510,513,514,515],'警告標誌是在預告前方風險；辨認圖案的方向、道路形狀與人物，不要把外觀相近但方向相反的圖案當成同一標誌。'),
 ('prohibition_sign','禁制標誌與適用車種',[9,217,218,407,408,409,410,411,438,441,583,584],'禁制標誌要同時讀出禁止／限制的動作及車種；注意「大型重型以外」這類排除條件。數字標誌另需辨認重量、寬度或長度的單位。'),
 ('direction_sign','指示、路線與專用標誌',[412,413,414,415,416,419,420,430,431,432,437,439,440,587,588],'指示標誌要辨認道路編號、場所或專用車道；車種圖示表示適用對象，轉向箭頭表示行向，兩者不能互相替代。'),
 ('eco','環保駕駛與加油',[172,358,359,360,398,399,400,401,402],'穩定速度、正常胎壓與適當載重可減少耗油。加油要熄火、不使用手機；不要把高辛烷值或長時間暖車當成必然比較好。'),
 ('emergency','緊急任務車輛避讓',[264,279,561,568,569,570,571,646],'聽到執行任務的緊急車輛警號就應避讓，不可跟在後面搶快；任務結束後仍須依一般速限。不是所有公務車都有緊急通行優先權。'),
 ('modification','改裝與車輛設備',[148,160,161,209,227,228,321],'改裝不能破壞辨識與安全功能：燈具不任意噴色遮蔽，排氣管不任意改位置或拆消音、觸媒；需變更登記事項應向監理機關辦理。'),
]
UNITS={code:{'id':code,'label':label,'anchors':numbers,'rule':rule} for code,label,numbers,rule in UNIT_ROWS}
ANCHORS={n:code for code,_,numbers,_ in UNIT_ROWS for n in numbers}
# Narrow rules take precedence over broad topic words. Match the full decision,
# including the correct option for elliptical prompts, never the distractors.
MATCHES=[
 ('insurance',r'強制.*保險|強制險|保險金|理賠'),
 ('alcohol_penalty',r'酒駕|酒後|酒精|酒醉|酒測|拒測'),
 ('phone',r'手機|行動電話|電訊設備'),('fatigue',r'疲勞|疲倦|睡意|精神不濟|睡眠'),
 ('passenger',r'乘客|後座|載人|載坐|附載人員|附載成員|側坐'),('load',r'載物|貨物|載運|附載物'),
 ('helmet',r'安全帽'),('tire',r'輪胎|胎壓|爆胎|胎紋|車胎'),
 ('emergency',r'消防車|救護車|警備車|救險車|緊急任務'),
 ('firstaid',r'急救|CPR|心肺|心跳|傷患|傷者|患者|骨折|呼吸|出血|燒傷|昏迷|哈姆立克|一氧化碳'),
 ('accident',r'事故|肇事|車禍|逃逸|目擊證人'),
 ('rail',r'平交道|遮斷|軌道|輕軌|捷運系統車輛'),
 ('large_vehicle',r'內輪差|內外輪差|大型車|大貨車|聯結車|大客車'),
 ('parking',r'臨時停車|停車位|併排停車|不得停車|停放'),
 ('overtake',r'超車|超越前|超越同|超越後'),
 ('speed',r'速限|最高時速|最低時速|行車時速|時速不得'),
 ('lines',r'雙黃|雙白|實黃線|分向限制線|分隔線|標線是|何種標線'),
 ('police',r'指揮.*手勢|交通指揮|交通勤務警察.*指揮|左臂|手掌'),
 ('signals',r'紅燈|黃燈|綠燈|閃紅|閃黃|停止線|行車管制號誌'),
 ('pedestrian',r'行人|行穿線|行穿道'),
 ('priority',r'幹線|支線|圓環|優先權|右方車|左方車|轉彎車.*直行|左轉彎車輛先行'),
 ('turn',r'待轉|兩段|轉彎|左轉|右轉|迴車|迴轉|彎道|彎路'),
 ('start',r'變換車道|起駛|起步'),('distance',r'車距|跟車|跟隨前|間隔|前後兩車|停車距離'),
 ('slippery',r'積水|濕滑|泥濘|打滑|人孔蓋|鐵板|油污'),
 ('lighting',r'近光|遠光|燈光|頭燈|霧燈|燈色|車燈|煞車燈|方向燈|喇叭'),
 ('weather',r'濃霧|落石|颱風|山崩|土石流|封路|封橋|降雨|下雨|砂石|施工|煙塵'),
 ('eco',r'環保|耗油|加油|辛烷值|排氣顏色|溫室效應'),
 ('brake',r'煞車|制動'),('modification',r'改裝|消音|觸媒|擋泥|排氣管|設備.*變更'),
 ('registration',r'號牌|牌照|過戶|報廢|車籍|登記|檢驗|行照|行車執照'),
 ('penalty',r'記點|點數|吊扣|吊銷|註銷|裁決|罰鍰|舉發|處分|處罰|講習'),
 ('license',r'駕照|駕駛執照|考驗|視力|排氣量|立方公分|慢車'),
 ('lanes',r'車道|人行道|單行道|行駛位置'),
 ('maintenance',r'機油|引擎|電瓶|濾清|保養|檢查|照後鏡|後視鏡|儀表|儀錶|駐車架|懸吊|電動機車'),
]
# Finer skill IDs limit repetition and match actual error types.
SKILLS={
 'load':[('height','載物高度',r'高度|肩|頭部'),('width','載物寬度',r'寬度|把手外緣'),('length','載物長度',r'長度|後輪軸|車尾|向前'),('weight','載物重量',r'重量|公斤')],
 'tire':[('pressure','胎壓與磨耗',r'氣壓|胎壓|中央|兩側'),('tread','胎紋與更換',r'胎紋|磨耗|磨損|深度'),('burst','爆胎應對',r'爆胎')],
 'signals':[('flash','閃紅與閃黃',r'閃光|閃紅|閃黃'),('red','紅燈與越線',r'紅燈|闖紅'),('green','綠燈與壅塞',r'綠燈|擁塞'),('yellow','黃燈處理',r'黃燈')],
 'turn':[('two_stage','兩段轉彎與待轉',r'待轉|兩段'),('uturn','迴轉限制',r'迴轉|迴車'),('signal_distance','轉彎預告距離',r'公尺|方向燈|手勢'),('curve','彎道操作',r'彎道|彎路')],
 'distance':[('side','橫向間隔與車門',r'公尺|公分|車門|間隔'),('following','跟車與停車距離',r'前車|跟車|跟隨|煞停|停車距離')],
 'alcohol_penalty':[('refusal','拒絕酒測',r'拒絕|拒測'),('repeat','酒駕再犯',r'再犯|第2次|2次以上'),('injury','酒駕肇事',r'傷|死亡'),('first','酒駕初犯',r'初犯|第1次|第一次|未肇事')],
 'priority':[('roundabout','圓環優先權',r'圓環'),('major','幹支線與車道數',r'幹線|支線|少線|多線'),('right','同條件右方優先',r'右方|左方'),('turn','轉彎與直行優先',r'轉彎|直行')],
 'lighting':[('beam','會車跟車近光燈',r'近光|遠光|眩'),('fog','特殊路況開燈',r'霧|隧道|涵洞|大雨'),('color','燈色與設備',r'燈色|顏色'),('horn','喇叭使用',r'喇叭')],
 'license':[('age','考照年齡資格',r'年齡|年滿|18歲|視力'),('class','駕照與車種',r'重型|輕型|排氣|250|50cc')],
 'registration':[('plate','號牌使用',r'號牌|車牌'),('inspection','車輛檢驗',r'檢驗'),('change','車籍異動',r'過戶|報廢|停駛|失竊|變更')],
 'parking':[('temporary','臨時停車限制',r'臨時|3分鐘'),('location','禁止停車地點',r'路口|穿越道|出入口|禁')],
 'brake':[('operation','煞車操作',r'前輪|後輪|鎖死|緊急'),('inspection','煞車檢查',r'間隙|異常|檢')],
 'insurance':[('coverage','強制險保障對象',r'給付|理賠|申請|乘客|保險金'),('renewal','投保與期限',r'期|投保|契約')],
}


def classify_question(q):
    n=int(q['number']);stem=q['stem'];answer=q['answer']
    text=stem+' '+answer
    if n in ANCHORS:unit=ANCHORS[n]
    elif q.get('images') and (stem.startswith('如圖所示') or len(stem)<25):
        if re.search(r'來車|全部車輛停止',answer):unit='police'
        elif re.search(r'線|標線',answer) and not re.search(r'路線|雙線|單線',answer):unit='lines'
        elif '號誌' in answer:unit='signals'
        elif re.search(r'禁止|限制|停車檢查|道路封閉',answer):unit='prohibition_sign'
        elif re.search(r'當心|注意|危險|路滑|落石|斷崖|岔路|坡|狹|彎|堤岸|會車|隧道|平交道',answer):unit='warning_sign'
        else:unit='direction_sign'
    else:
        unit=next((code for code,pattern in MATCHES if re.search(pattern,text)), 'anticipation')
        if unit=='alcohol_penalty' and not re.search(r'罰|吊|拒|再犯|第.次|刑|保管|講習',text):unit='alcohol'
    skill=unit;label=UNITS[unit]['label']
    for suffix,name,pattern in SKILLS.get(unit,[]):
        if re.search(pattern,text):skill=unit+'/'+suffix;label=name;break
    if unit in ('warning_sign','prohibition_sign','direction_sign','police') and q.get('images'):
        # A visual mistake is matched by its exact meaning, not by any of 220 signs.
        meaning=re.sub(r'^\([123]\)|[。．\s]+$', '',answer).strip()
        skill=unit+'/'+hashlib.sha256(meaning.encode()).hexdigest()[:12]
        label=UNITS[unit]['label']+'：'+meaning
    return unit,skill,label


def teach(q, unit):
    options=[q['option_a'],q['option_b'],q['option_c']]
    index=int(q['correct'][0])-1
    chosen=options[index]
    negative=bool(re.search(r'不正確|錯誤|何者非|何者不|不屬於|不適當|不是|不包括|不須|不需要',q['stem']))
    all_yes=bool(re.search(r'以上皆是|以上均可|以上皆有',chosen))
    all_no='以上皆非' in chosen
    parts=['判斷規則：'+UNITS[unit]['rule']]
    if all_yes:
        parts.append('本題選「以上皆是／皆可」：前兩個選項都符合本題條件，應一起理解：')
        parts.extend(f'• {value}' for i,value in enumerate(options) if i!=index)
    elif all_no:
        parts.append('本題前兩個選項都不能成立，因此選「以上皆非」。不要把任一前項記成規則。')
    elif negative:
        parts.append('本題問的是錯誤／不符合的敘述。應選：'+chosen+'；這句不能當成正確規則背誦。')
        parts.append('對照原題另外兩個選項：'+'；'.join(value for i,value in enumerate(options) if i!=index))
    else:
        parts.append('套回本題「'+q['stem']+'」：'+chosen)
        parts.append('容易混淆的選項：'+'；'.join(value for i,value in enumerate(options) if i!=index)+'。這些不是本題條件下的答案。')
    if q.get('images'):parts.append('請對照附圖的方向、符號及適用對象，不能只背答案位置。')
    return '\n'.join(parts)


def enrich(q):
    unit,skill,label=classify_question(q)
    q.update(concept=UNITS[unit]['label'],motorcycle_core=unit,motorcycle_skill=skill,motorcycle_skill_label=label,
             motorcycle_curriculum=VERSION,motorcycle_anchor=int(q['number']) in UNITS[unit]['anchors'],
             explanation=teach(q,unit))
    # Images with the same meaning and nearly identical stems count as one family.
    if q.get('images') and unit.endswith('_sign'):q['motorcycle_family']=skill
    return q
