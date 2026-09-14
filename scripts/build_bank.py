"""Reproducible, non-AI PDF bank with explicit answer keys and reviewed crop boundaries.

Source PDFs are immutable. Crops retain original equations and figures. Each child
has its own identity and answer; common stems are intentionally repeated.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
import fitz

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'data'
SUBJECTS={'math':('數學','數學高二數A'),'physics':('物理','物理高二'),'chemistry':('化學','化學高二')}
KEYS={
 'math-112':['4','3','1345','35'],
 'math-113':['3','1','235','235','23','125','1245'],
 'math-114':['3','2','345','125','234','14'],
 'physics-112':list('DBDCECBBBAADADBCEBBE'),
 'physics-113':list('BDBACBBABACD')+['D','BDE','CE','BE'],
 'physics-114':['CDE','AB','ABCE','AC','ACE','ABD']+list('BCEADDDABEEECC'),
 'chemistry-112':list('ECDBC AEAEB DCDA'.replace(' ',''))+['BE','ABC','BD','ACE','BCDE','BE','ABE','CE','ADE','BE'],
 'chemistry-113':list('EE CBDDD EDDDE BCC'.replace(' ',''))+['ADE','CD','BCD','ACE','DE','ADE','ACDE'],
 'chemistry-114':list('DCECADBEDCCC')+['DE','CDE','BC','BCE','ACD','ABD','BE','D','BE','BD'],
}
# Stable, deliberately broad concepts reviewed from the question content, not original tags.
CONCEPTS={
 'math-112':'三角函數值與大小|三角函數圖形與週期|三角函數圖形與週期|三角函數圖形與週期',
 'math-113':'弧度量與扇形|三角函數值與大小|三角比與恆等式|三角比與恆等式|三角函數圖形與週期|三角函數圖形與週期|三角函數圖形與週期',
 'math-114':'三角函數值與大小|三角方程式|三角比與恆等式|三角函數圖形與週期|三角函數圖形與週期|三角函數圖形與週期',
 'physics-112':'鉛直拋體|直線運動與運動圖表|速度與加速度向量|平面拋體|平面拋體|彈簧與胡克定律|力的平衡|直線運動與運動圖表|平面拋體|平面拋體|平面拋體|平面拋體|平面拋體|平面拋體|相對運動|鉛直拋體|直線運動與運動圖表|直線運動與運動圖表|相對運動|彈簧與胡克定律',
 'physics-113':'直線運動與運動圖表|直線運動與運動圖表|直線運動與運動圖表|鉛直拋體|平面拋體|相對運動|相對運動|平面拋體|彈簧與胡克定律|彈簧與胡克定律|彈簧與胡克定律|力的平衡|力與加速度|力的平衡|直線運動與運動圖表|直線運動與運動圖表',
 'physics-114':'直線運動與運動圖表|直線運動與運動圖表|速度與加速度向量|平面拋體|平面拋體|直線運動與運動圖表|鉛直拋體|直線運動與運動圖表|相對運動|鉛直拋體|相對運動|平面拋體|相對運動|平面拋體|平面拋體|平面拋體|鉛直拋體|相對運動|彈簧與胡克定律|力的平衡',
 'chemistry-112':'氧化還原與反應式平衡|沉澱與離子分析|物質狀態與分離|物質狀態與分離|氧化還原與反應式平衡|化學計量|反應熱與赫斯定律|化學計量|反應熱與赫斯定律|氧化還原與反應式平衡|氧化還原與反應式平衡|氧化還原與反應式平衡|反應熱與赫斯定律|沉澱與離子分析|反應熱與赫斯定律|氧化還原與反應式平衡|物質狀態與分離|氧化還原與反應式平衡|反應熱與赫斯定律|沉澱與離子分析|沉澱與離子分析|氧化還原與反應式平衡|化學計量|反應熱與赫斯定律',
 'chemistry-113':'物質狀態與分離|物質狀態與分離|沉澱與離子分析|沉澱與離子分析|氧化還原與反應式平衡|氧化還原與反應式平衡|氧化還原與反應式平衡|氧化還原與反應式平衡|化學計量|氧化還原與反應式平衡|化學計量|反應熱與赫斯定律|反應熱與赫斯定律|反應熱與赫斯定律|反應熱與赫斯定律|物質狀態與分離|氧化還原與反應式平衡|反應熱與赫斯定律|反應熱與赫斯定律|反應熱與赫斯定律|反應熱與赫斯定律|化學計量',
 'chemistry-114':'沉澱與離子分析|沉澱與離子分析|氧化還原與反應式平衡|物質狀態與分離|沉澱與離子分析|物質狀態與分離|沉澱與離子分析|反應熱與赫斯定律|氧化還原與反應式平衡|化學計量|反應熱與赫斯定律|反應熱與赫斯定律|氧化還原與反應式平衡|沉澱與離子分析|反應熱與赫斯定律|反應熱與赫斯定律|沉澱與離子分析|反應熱與赫斯定律|化學計量|反應熱與赫斯定律|化學計量|氧化還原與反應式平衡',
}
FILL={
 'math-112':[r'2',r'24',r'(4,232)',r'16',r'24',r'\frac14',r'14',r'4',r'\frac{25}4'],
 'math-113':[r'\frac12',r'-1',r'5',r'25+12\sqrt3',r'\frac{14}3',r'25',r'\frac{39}5',r'\frac5{22}'],
 'math-114':[r'-\frac{\sqrt3}2',r'\frac{21\pi+18\sqrt3-72}4',r'(2,3,-\frac{11\pi}{18},-1)',r'\frac{4\pi}9',r'\frac{9\pi}2',r'298',r'-\frac{7\sqrt{130}}{130}',r'\pi(\sqrt{10}+\sqrt5)',r'3',r'\frac{44\pi}3']
}
FILL_CONCEPTS={
 'math-112':'弧度量與扇形|三角方程式|三角比與恆等式|三角函數圖形與週期|三角函數圖形與週期|三角函數圖形與週期|三角比與幾何|三角方程式|三角比與恆等式',
 'math-113':'三角比與恆等式|三角方程式|三角方程式|三角比與幾何|三角函數圖形與週期|三角比與幾何|三角比與幾何|三角比與恆等式',
 'math-114':'三角方程式|弧度量與扇形|三角函數圖形與週期|弧度量與扇形|三角比與幾何|三角比與幾何|三角比與恆等式|三角比與幾何|三角函數圖形與週期|三角函數圖形與週期'
}
# Question-page boundaries exclude answer sheets and answer keys.
PAGES={'math-112':3,'math-113':4,'math-114':3,'physics-112':4,'physics-113':3,'physics-114':3,'chemistry-112':4,'chemistry-113':5,'chemistry-114':3}
ANSWER_PAGE={'math-112':4,'math-113':5,'math-114':4,'physics-112':5,'physics-113':7,'physics-114':5,'chemistry-112':6,'chemistry-113':7,'chemistry-114':5}
# Per page/column end after the last choice. Explicitly excludes later written questions.
CHOICE_END={'math-112':{1:930},'math-113':{1:790,2:690},'math-114':{1:752,2:250},
 'physics-112':{1:700,2:705,3:690,4:300},'physics-113':{1:990,2:980,3:515},
 'physics-114':{(1,0):645,(1,1):660,(2,0):635,(2,1):655,(3,0):430},
 'chemistry-112':{1:940,2:930,3:935,4:215},'chemistry-113':{1:945,2:950,3:925,4:925},'chemistry-114':{1:950,2:970,3:290}}


def build(source):
    OUT.mkdir(exist_ok=True); (OUT/'rendered').mkdir(exist_ok=True)
    commit=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    allq=[]; inventory=[]
    for key,answers in KEYS.items():
        code,ys=key.split('-'); year=int(ys); subject,full=SUBJECTS[code]
        path=source/'高二歷屆md版/原始PDF'/f'「{year}11{full}.pdf」的副本.pdf'
        doc=fitz.open(path); lines=[]
        for pi in range(PAGES[key]):
            for b in doc[pi].get_text('dict')['blocks']:
                for line in b.get('lines',[]):
                    # Embedded equation fonts may claim a 68pt bbox for a 12pt glyph.
                    # Anchor on the first (question number) span, never the whole line.
                    first=next((s for s in line['spans'] if s['text'].strip()),line['spans'][0])
                    lines.append((pi+1,first['bbox'],''.join(s['text'] for s in line['spans']).strip()))
        concepts=CONCEPTS[key].split('|'); assert len(concepts)==len(answers),(key,len(concepts),len(answers))
        anchors={}
        for p,box,t in lines:
            m=re.match(r'^(\d{1,2})\.',t)
            col=1 if key=='physics-114' and box[0]>500 else 0
            left=(box[0]<85 if col==0 else 515<box[0]<540)
            if m and left and 1<=int(m[1])<=len(answers):
                anchors.setdefault(int(m[1]),(p,col,box[1]))
        assert len(anchors)==len(answers),(key,anchors)
        def crop(rects,ident):
            files=[]
            for j,(p,x0,y0,x1,y1) in enumerate(rects):
                page=doc[p-1]; rect=fitz.Rect(x0,max(0,y0),min(page.rect.width,x1),min(page.rect.height,y1))
                assert rect.width>0 and rect.height>0,(ident,rect)
                # Content-derived names preserve old version media across reimports.
                digest=hashlib.sha256((commit+key+str(rects)+str(j)).encode()).hexdigest()[:16]
                name=f'{key}-{ident}-{digest}.png'
                page.get_pixmap(matrix=fitz.Matrix(2,2),clip=rect,alpha=False).save(OUT/'rendered'/name)
                files.append(name)
            return files
        def add(number,kind,concept,answer,rects,correct=None,body='',status='ready',reason='',answer_rects=None):
            ident=f'{key}-{number}'
            q={'source_id':ident,'subject':subject,'year':year,'number':number,'kind':kind,'concept':concept,
               'answer':answer,'correct':correct or [],'options':list('12345' if code=='math' else 'ABCDE') if kind in ('single','multiple') else [],
               'body':body or f'請依原題作答。此題為第 {number} 題。','images':crop(rects,number),
               'answer_images':crop(answer_rects,number+'-answer') if answer_rects else [],
               'page':rects[0][0],'source':path.name,'source_commit':commit,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
               'answer_page':ANSWER_PAGE[key],'crop_rects':rects,'status':status,'issue':reason,
               'review':{'content':'PDF 原頁裁切','answer':'逐卷答案頁視覺核對','concept':'依題意重新分類'}}
            allq.append(q)
        for n,correct in enumerate(answers,1):
            p,col,y=anchors[n]; endmap=CHOICE_END[key]; end=endmap.get((p,col),endmap.get(p,doc[p-1].rect.height-60))
            later=[v[2] for k,v in anchors.items() if k>n and v[0]==p and v[1]==col]
            if later: end=min(end,min(later)-7)
            # Do not include section instructions between questions.
            headings=[box[1] for lp,box,t in lines if lp==p and y+20<box[1]<end and re.match(r'^[一二三四壹貳叁參]、',t) and (box[0]>500)==bool(col)]
            if headings:end=min(end,min(headings)-5)
            x0=520 if col else 20; x1=doc[p-1].rect.width-25
            if key=='physics-114' and not col:x1=510
            rects=[(p,x0,y-(10 if code=='math' else 2),x1,end)]
            if key=='physics-112' and n==18:rects=[(3,20,582,335,677),(3,338,559,491,683)]
            if key=='physics-113' and n==11:rects=[(2,20,265,doc[1].rect.width-20,445)]
            if key=='physics-114' and n==8:rects=[(1,520,525,doc[0].rect.width-15,692)]
            if key=='physics-112' and n==7:rects=[(2,20,35,303,132),(2,305,58,491,183)]
            if key=='physics-112' and n==8:rects=[(2,20,133,305,225)]
            if key=='physics-112' and n==11:rects=[(2,20,475,309,601),(2,310,474,491,611)]
            if key=='physics-113' and n in (9,10):rects=[(2,20,18,doc[1].rect.width-20,225)]
            if key=='physics-112' and n==12:rects=[(2,20,475,309,601),(2,310,474,491,611),(2,20,603,491,680)]
            if key=='chemistry-114' and n in (1,2):rects.insert(0,(1,25,113,doc[0].rect.width-25,181))
            if code=='math':kind='single' if n<=2 else 'multiple'
            elif key=='physics-114':kind='multiple' if n<=6 else 'single'
            elif code=='physics':kind='single' if year==112 or n<=12 else 'multiple'
            else:kind='single' if n<={112:14,113:15,114:12}[year] else 'multiple'
            status='ready';reason=''
            if key=='physics-112' and n==10:status='disputed';reason='原卷 A 與 E 選項文字相同，簡答只列 A，暫停單選評量。'
            add(str(n),kind,concepts[n-1],f'正確選項：{"、".join(correct)}',rects,list(correct),status=status,reason=reason)

        if code=='math':
            fillanchors={}
            for p,box,t in lines:
                m=re.match(r'^([A-J])\.',t)
                if m and box[0]<80:fillanchors[m[1]]=(p,box[1])
            if key=='math-112':fillanchors['E']=(2,569)
            fend={'math-112':{2:930,3:250},'math-113':{3:735,4:715},'math-114':{2:765,3:205}}[key]
            for i,ans in enumerate(FILL[key]):
                label=chr(65+i);p,y=fillanchors[label]
                later=[v[1] for k,v in fillanchors.items() if k>label and v[0]==p]
                end=min(later)-12 if later else fend[p]
                rects=[(p,25,y-10,doc[p-1].rect.width-25,end)]
                if key=='math-112' and label=='G':rects=[(2,25,848,560,910),(2,563,800,704,929)]
                if key=='math-112' and label=='F':rects=[(2,25,710,doc[1].rect.width-25,797)]
                if key=='math-113' and label=='G':rects=[(4,25,423,doc[3].rect.width-25,540)]
                if key=='math-113' and label=='H':rects=[(4,25,555,doc[3].rect.width-25,665)]
                if key=='math-114':
                    overrides={
                      'A':[(2,25,280,438,315)],
                      'B':[(2,25,313,444,375),(2,444,282,580,375)],
                      'C':[(2,25,378,445,455),(2,447,373,580,523)],
                      'D':[(2,25,467,447,519)],
                      'H':[(2,25,675,580,810)]}
                    rects=overrides.get(label,rects)
                add(label,'written',FILL_CONCEPTS[key].split('|')[i],f'${ans}$',rects)
            if year==112:
                stem=(3,25,290,doc[2].rect.width-25,490)
                add('混合1','single','三角比與幾何','正確選項：1',[stem,(3,25,490,doc[2].rect.width-25,595)],['1'])
                add('混合2','written','三角比與幾何',r'$6+2\sqrt3$',[stem,(3,25,607,doc[2].rect.width-25,675)])
                add('混合3','written','三角比與幾何',r'$4\sqrt3$',[stem,(3,25,707,doc[2].rect.width-25,765)])
            if year==114:
                rects=[(3,25,220,doc[2].rect.width-25,380)]
                add('計算1','written','三角比與幾何',r'$4\sin\theta\cos\theta+4\sin^2\theta$',rects,body='共用題幹如下。本次只作答第 (1) 小題。')
                add('計算2','written','三角比與幾何',r'最大值 $2+2\sqrt2$，於 $\theta=\frac{3\pi}{8}$ 發生。',rects,body='共用題幹如下。本次只作答第 (2) 小題。')
        elif code=='physics':
            written={
              112:[('21',(4,20,357,doc[3].rect.width-20,450),'直線運動與運動圖表',['12 分鐘']),('22',(4,20,448,doc[3].rect.width-20,620),'力的平衡',[r'$\frac12 W$'])],
              113:[('17',(3,20,548,doc[2].rect.width-20,675),'力與加速度',[r'$\frac23$',r'$\frac94$']),('18',(3,20,686,doc[2].rect.width-20,823),'平面拋體',[r'$\sqrt{2gR}$',r'$\frac1{32}$']),('19',(3,20,825,doc[2].rect.width-20,945),'速度與加速度向量',['16 公尺／秒',r'$(x-\frac34y)^2+36y=0$'])],
              114:[('21',(3,25,479,510,620),'平面拋體',[r'$y=x-\frac{gx^2}{2v_0^2}$',r'$\frac{2\sqrt2 v_0}{g}$']),('22',(3,520,30,doc[2].rect.width-20,155),'力的平衡',['重力 W 鉛直向下；甲板正向力向右上、與水平夾角 30°；乙板正向力向左上、與負 x 軸夾角 45°。',r'$(\sqrt3-1)W$'])]
            }[year]
            for n,rect,concept,anses in written:
                for i,ans in enumerate(anses,1):
                    label=n if len(anses)==1 else f'{n}-{i}'
                    add(label,'written',concept,ans,[rect],body=f'請作答第 {n} 題'+(f'的第 ({i}) 小題；其餘為共用題幹。' if len(anses)>1 else '。'),
                        answer_rects=[(5,75,362,300,488)] if year==114 and label=='22-1' else None)
        else:
            written={
              112:[('非選一',(4,40,248,doc[3].rect.width-25,465),'化學計量',['39.2 公升','30%']),('非選二',(4,40,465,doc[3].rect.width-25,786),'沉澱與離子分析',[r'白色，$\mathrm{BaSO_4}$',r'$\mathrm{Al(OH)_3}$']),('非選三',(4,40,786,doc[3].rect.width-25,910),'反應熱與赫斯定律',['−2218 kJ/mol','103.6 kJ'])],
              113:[('非選1',(5,40,78,doc[4].rect.width-25,357),'沉澱與離子分析',[r'A：$\mathrm{CuS}$，黑色；B：$\mathrm{Fe(OH)_3}$，黃褐色；C：$\mathrm{PbCrO_4}$，黃色。']),('非選2',(5,40,357,doc[4].rect.width-25,425),'氧化還原與反應式平衡',[r'$\mathrm{H_2O_2\rightarrow 2H^++2e^-+O_2}$',r'$\mathrm{MnO_4^-+5e^-+8H^+\rightarrow Mn^{2+}+4H_2O}$',r'$\mathrm{2MnO_4^-+5H_2O_2+6H^+\rightarrow 2Mn^{2+}+5O_2+8H_2O}$']),('非選3',(5,40,425,doc[4].rect.width-25,576),'反應熱與赫斯定律',[r'$\frac{a-6b+2c}3$']),('非選4',(5,40,576,doc[4].rect.width-25,815),'反應熱與赫斯定律',['−684 kcal/mol','11.9 kcal/g'])],
              114:[('非選1',(3,25,322,doc[2].rect.width-25,458),'氧化還原與反應式平衡',[r'$\mathrm{2Al+2OH^-+6H_2O\rightarrow 2Al(OH)_4^-+3H_2}$','不會反應','原始答案的反應係數疑似未平衡，待確認。']),('非選2',(3,25,456,doc[2].rect.width-25,727),'沉澱與離子分析',[r'A：$\mathrm{AgCl、PbCl_2}$',r'B：$\mathrm{Cu(OH)_2}$',r'C：$\mathrm{BaSO_4、Zn(OH)_2}$',r'E：$\mathrm{Zn(OH)_4^{2-}、Ba^{2+}、K^+}$',r'F：$\mathrm{K^+}$']),('非選3',(3,25,724,doc[2].rect.width-25,835),'化學計量',['13.2 克',r'$\mathrm{7CH_4+12O_2\rightarrow4CO+3CO_2+14H_2O}$'])]
            }[year]
            for n,rect,concept,anses in written:
                for i,ans in enumerate(anses,1):
                    label=n if len(anses)==1 else f'{n}-{i}'
                    target=f'本次作答 {n}'+(f' 的第 ({i}) 小題。' if len(anses)>1 else '，請依序填寫全部要求。')
                    if year==114 and n=='非選2':target=f'共用題幹如下。本次只回答 {"ABCEF"[i-1]} 的離子／沉澱物。'
                    disputed=year==114 and label=='非選1-3'
                    add(label,'written',concept,ans,[rect],body=target,status='disputed' if disputed else 'ready',reason='原卷參考反應式未通過原子與電荷守恆檢查。' if disputed else '')
        inventory.append({'paper':key,'source':path.name,'pdf_pages':len(doc),'answer_page':ANSWER_PAGE[key],'questions':sum(q['source_id'].startswith(key+'-') for q in allq)})
        doc.close()
    # Every source markdown gets a disposition; unmatched/redundant files stay visible in report.
    md_report=[]
    for code,(subject,_) in SUBJECTS.items():
        for path in sorted((source/'高二歷屆md版'/subject/'1-高二上_第1次段考').glob('*/*.md')):
            content=path.read_text(); year=int(path.parent.name[:3]); key=f'{code}-{year}'
            disposition='原始 PDF 逐題重建，請依清冊對照'
            match=re.search(r'第([0-9A-J]+)題',path.name)
            number=match[1].lstrip('0') if match else ''
            if '混合' in path.name:number='混合'+number
            elif code=='chemistry' and '高三' not in path.name and ('非選' in path.name or path.name.startswith('手_')):
                number='非選'+('一二三'[int(number)-1] if year==112 else number)
            mapped=[q['source_id'] for q in allq if q['source_id']==key+'-'+number or q['source_id'].startswith(key+'-'+number+'-')]
            if '高三' in path.name:
                disposition='排除：高三試卷';mapped=[]
            elif re.search(r'_\d+\.md$',path.name):disposition='重複候選：已按 PDF 題號重建，未重複匯入'
            else:disposition='已對照 PDF 重建'+('並拆分小題' if len(mapped)>1 else '')
            assert mapped or '高三' in path.name,('unmapped source',path)
            md_report.append({'path':str(path.relative_to(source)),'paper':key,'disposition':disposition,'question_ids':mapped})
    catalog={'source_commit':commit,'papers':inventory,'questions':allq}
    (OUT/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2))
    report={'source_commit':commit,'papers':inventory,'ready':sum(q['status']=='ready' for q in allq),'pending':[{k:q[k] for k in ('source_id','issue')} for q in allq if q['status']!='ready'],'markdown_files':md_report}
    (OUT/'import-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    covered={qid for item in md_report for qid in item['question_ids']}
    report['added_from_pdf']=[q['source_id'] for q in allq if q['source_id'] not in covered]
    (OUT/'import-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    md=['# Study 題庫核對報告','',f'來源 commit：`{commit}`','',f'共 {len(allq)} 個作答項目（含子題），{report["ready"]} 個可練習，{len(report["pending"])} 個有疑義。','',
        '## 原卷清冊','','| 試卷 | PDF 頁數 | 答案所在頁 | 作答項目數 |','|---|---:|---:|---:|']
    md += [f'| {p["paper"]} | {p["pdf_pages"]} | {p["answer_page"]} | {p["questions"]} |' for p in inventory]
    md += ['','## 暫停評量的題目','']+[f'- `{q["source_id"]}`：{q["issue"]}' for q in report['pending']]
    md += ['','## 從 PDF 補建的項目','']+[f'- `{qid}`' for qid in report['added_from_pdf']]
    md += ['','## 核對方法','','依題號建立清冊，以原卷圖片保留公式、圖表與共用題幹；答案逐卷對照簡答頁。所有裁切以聯絡表逐項檢視，修正跨題圖、題號緊接數字及特殊公式字型 bbox 問題。知識點重新依題意分類，不沿用錯誤的化學平衡分類。','',
           '本版使用原卷圖文裁切，不將破碎的 PDF 文字抽取結果展示成正式題幹。每個作答項目的原始頁碼、裁切座標、答案、狀態及版本依據保存在 catalog.json。','',
           'Markdown 逐檔處理結果與對應題號見 import-report.json。原始 PDF 與 Markdown 未被修改。']
    (OUT/'IMPORT_REPORT.md').write_text('\n'.join(md)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='markdown_files'},ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,default=Path('/home/ubuntu/study-source'))
    build(parser.parse_args().source)
