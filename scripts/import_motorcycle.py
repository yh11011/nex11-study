"""Extract the official 115.1 PDF into a private, reviewable candidate bank.

Never imports a database or replaces a live catalog. Source files stay private.
Run: python -m scripts.import_motorcycle --pdf ... --output ... --rendered ...
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from scripts.question_quality import fingerprint
from scripts.audit_question_db import audit_question

SOURCE_URL = 'https://ws.thb.gov.tw/001/Upload/436/relfile/12823/289760/64b54896-fe07-46b5-b75d-f9fb1de0135f.pdf'
# Rules classify official questions, never substitute a generated answer key.
CONCEPTS = [
 ('標誌標線', '標誌辨識', r'標誌|標線|號誌|閃光|紅燈|綠燈|黃燈', '先辨識圖形、顏色與線型，再判斷禁止、警告或指示；不同燈號不能套用同一種通行方式。'),
 ('路權停讓', '行人停讓', r'行人|行穿線|行穿道', '注意行人的位置與通行意圖，不能只看自己是否綠燈；依本題情境確認停讓義務。'),
 ('路權停讓', '路口優先順序', r'路口|幹線|支線|直行車|轉彎車|右方車|左方車', '先看號誌與指揮，再看幹支線及轉彎、直行關係；先到路口不代表一定有優先權。'),
 ('危險感知', '大型車死角與內輪差', r'內輪差|死角|大型車|大貨車|大客車|聯結車', '大型車轉彎有內輪差與視野死角，保持距離，不在車側搶行或並行。'),
 ('危險感知', '天候與路面風險', r'雨|濕|霧|颱風|積水|落石|碎石|打滑|結冰', '能見度、抓地力變差時須減速並增加安全距離；避免突然煞車或急轉。'),
 ('安全駕駛', '車距與煞車', r'車距|煞車|制動|停止距離|停車距離|反應距離', '車速、反應時間與路面狀況都影響停止距離；不能只計算煞車距離。'),
 ('安全駕駛', '轉彎與變換車道', r'轉彎|左轉|右轉|迴轉|待轉|變換車道|轉向', '先確認允許的行進方式，再打方向燈、觀察並禮讓；打燈不代表可以立即切入。'),
 ('安全駕駛', '超車與會車', r'超車|會車|並行|跟車', '先確認視線、路段限制與安全距離，不因前車慢就冒險超越。'),
 ('安全駕駛', '燈光使用', r'頭燈|近光|遠光|方向燈|燈光|霧燈|夜間', '燈光是照明與提醒工具；區分照明不足、跟車與會車情境，避免眩光。'),
 ('安全駕駛', '設備與行前檢查', r'輪胎|胎壓|機油|電瓶|引擎|檢查|後視鏡|照後鏡|電動機車', '行前確認輪胎、煞車、燈光與後視鏡；設備正常不代表可以省略路況觀察。'),
 ('交通規則', '酒駕與藥物', r'酒|藥物|毒品|麻醉', '飲酒或使用影響反應的藥物後不要駕車；數值、罰則與適用對象須分開記。'),
 ('交通規則', '分心與危險駕駛', r'手機|行動電話|競駛|蛇行|疲勞|睡眠|危險駕駛', '分心與疲勞會延長反應時間；不要以騎得慢或路程短作為冒險理由。'),
 ('交通規則', '載人與載物', r'附載|載物|貨物|乘客|裝載|載運', '分清車種、載人與載物限制；長、寬、高和重量是不同規定，不能互相替代。'),
 ('交通規則', '停車與臨停', r'停車|臨停|臨時停車', '停車與臨時停車的限制不同；禁止臨時停車的地方也不能停車。'),
 ('交通規則', '平交道', r'平交道|鐵路', '接近平交道須注意警示及來車，不能搶越；受困時先確保人員安全並求援。'),
 ('交通規則', '駕照與車輛管理', r'駕照|駕駛執照|牌照|號牌|考驗|檢驗|過戶|登記|車籍', '區分駕駛資格、車輛牌照與檢驗義務；吊扣、吊銷與註銷的效果不同。'),
 ('交通規則', '保險責任', r'保險|強制險', '強制險與其他保險用途不同；依官方題目確認保障對象與投保期限。'),
 ('安全駕駛', '事故處理與救護', r'事故|肇事|傷患|傷者|急救|骨折|呼吸|心肺|CPR|哈姆立克|胸外|休克', '先確保現場安全並求援；區分有無傷亡及車輛是否能移動，不任意搬動疑似脊椎受傷者。'),
 ('安全駕駛', '速度與風險', r'速度|車速|速限|時速|公里', '速度越快，反應與停止所需距離越長，事故後果也更嚴重；速限不是所有路況的安全速度。'),
 ('安全駕駛', '安全裝備', r'安全帽|護具', '使用合格且合身的安全裝備並正確固定，不能只戴上卻不扣緊。'),
]


def classify(text, heading, has_image):
    if has_image and not text.strip():return '標誌標線', '標誌辨識', CONCEPTS[0][3]
    for topic, concept, pattern, tip in CONCEPTS:
        if re.search(pattern, text):return topic, concept, tip
    return '交通規則', heading, '先確認本題的車種、對象與條件，尤其留意「正確／不正確」及例外情況；以官方答案逐項比對。'


def extract(pdf, rendered):
    import fitz
    source_hash = hashlib.sha256(pdf.read_bytes()).hexdigest()
    document = fitz.open(pdf)
    records, headings, current = [], [], None
    for pi, page in enumerate(document):
        for block in page.get_text('dict')['blocks']:
            for line in block.get('lines', []):
                text = ''.join(s['text'] for s in line['spans']).strip()
                if line['bbox'][0] < 40 and line['bbox'][1] > 40 and text and not text.isdigit() and '━' not in text and '索引' not in text:
                    headings.append((pi, line['bbox'][1], text))
        for table in page.find_tables().tables:
            for row, values in zip(table.rows, table.extract()):
                if len(values) != 3:raise ValueError('Unexpected table shape')
                number, answer, text = [(v or '').strip() for v in values]
                if number == '題號':continue
                if number.isdigit():
                    current = {'number': int(number), 'answers': [], 'texts': [], 'regions': []}
                    records.append(current)
                if current is None:continue
                if answer:current['answers'].append(answer)
                if text:current['texts'].append(text)
                if row.cells[2]:current['regions'].append((pi, list(row.cells[2])))
    numbers = [r['number'] for r in records]
    if numbers != list(range(1, max(numbers)+1)):raise ValueError('Missing/duplicate/out-of-order source numbers')
    rendered.mkdir(parents=True, exist_ok=True)
    questions, representatives = [], []
    for record in records:
        n = record['number']
        if len(record['answers']) != 1 or record['answers'][0] not in ('1', '2', '3'):
            raise ValueError(f'Invalid answer for {n}')
        answer = record['answers'][0]
        raw = ''.join(record['texts'])
        # Join PDF wrapping without inserting spaces inside Chinese words.
        raw = re.sub(r'\s+', '', raw).replace('（', '(').replace('）', ')')
        matches = list(re.finditer(r'\(([123])\)', raw))
        if [m[1] for m in matches] != ['1','2','3']:raise ValueError(f'Invalid options for {n}: {raw}')
        stem = raw[:matches[0].start()]
        options = [raw[m.end(): matches[i+1].start() if i<2 else len(raw)] for i,m in enumerate(matches)]
        images, evidence = [], []
        for pi, box in record['regions']:
            page = document[pi];rect = fitz.Rect(box)
            for image in page.get_image_info():
                bbox = fitz.Rect(image['bbox'])
                if (bbox & rect).get_area() < bbox.get_area() * .95:continue
                # Crop only the actual figure. The answer column is outside x>=101.
                pix = page.get_pixmap(matrix=fitz.Matrix(3,3), clip=bbox, alpha=False)
                content = pix.tobytes('png');sha = hashlib.sha256(content).hexdigest()
                name = f'motorcycle-{source_hash[:12]}-{n}-{sha[:12]}.png'
                if name in images:continue
                (rendered/name).write_bytes(content);images.append(name)
                evidence.append({'file': name, 'sha256': sha, 'source_sha256': source_hash,
                                 'verification': 'source_crop', 'regions': [{'page': pi+1, 'bbox': list(bbox)}]})
        if not stem:
            if not images:raise ValueError(f'Empty stem without figure: {n}')
            stem = '如圖所示，請選出正確的意義。'
        if len(stem) < 5:stem = '請選出符合題意的選項：'+stem
        heading = next((h[2] for h in reversed(headings) if (h[0],h[1]) < (record['regions'][0][0],record['regions'][0][1][1])), '交通規則')
        topic, concept, tip = classify(raw[:matches[0].start()], heading, bool(images))
        # Similar textual prompts share a family; image-only signs remain distinct.
        normalized = re.sub(r'[\W\d_]', '', stem)
        family = f'motorcycle-{n}'
        if not images:
            for prior, old_family in representatives:
                if SequenceMatcher(None, normalized, prior).ratio() >= .72:
                    family = old_family;break
            else:representatives.append((normalized, family))
        negative = bool(re.search(r'不正確|錯誤|何者非|何者不', stem))
        explanation = f'依官方答案，選項 {answer}：{options[int(answer)-1]}\n' + ('本題要找不正確／不符合的敘述，選中的內容不能當成正確規則。\n' if negative else '') + tip
        q = {'source_id': f'motorcycle-115-{n:04d}', 'subject': '機車筆試', 'year': 115, 'number': str(n),
             'kind': 'single', 'question_type': '單選題', 'grading': 'auto', 'status': 'ready',
             'stem': stem, 'body': stem+'\n'+'\n'.join(f'({i+1}){o}' for i,o in enumerate(options)),
             'options': ['1','2','3'], 'correct': [answer], 'answer': f'({answer}){options[int(answer)-1]}',
             'option_a': options[0], 'option_b': options[1], 'option_c': options[2],
             'choices': [{'value':str(i+1),'label':str(i+1),'text':o} for i,o in enumerate(options)],
             'concept': concept, 'motorcycle_topic': topic, 'motorcycle_family': family,
             'explanation': explanation, 'images': images, 'answer_images': [], 'visual_materials': evidence,
             'source': '公路局機車駕照筆試題庫 115.1', 'source_url': SOURCE_URL, 'source_sha256': source_hash,
             'page': record['regions'][0][0]+1, 'source_regions': record['regions'],
             'content_origin': 'original', 'source_summary': f'公路局 115.1 題庫，第 {n} 題；解說為本站整理。',
             'difficulty': '1'}
        q['quality_review'] = {'status':'verified', 'fingerprint':fingerprint(q), 'method':'official-table-answer-and-source-crop'}
        questions.append(q)
    # Cross-check each extracted key against source words in its answer column.
    source_keys = []
    for page in document:
        source_keys.extend(w[4] for w in page.get_text('words') if 72 < w[0] < 95 and w[4] in ('1','2','3'))
    if source_keys != [q['correct'][0] for q in questions]:raise ValueError('Independent answer-column check failed')
    return {'questions':questions, 'source_sha256':source_hash, 'source_url':SOURCE_URL,
            'version':'115.1', 'count':len(questions)}


def merge(catalog, bank):
    old = {q['source_id'] for q in catalog['questions'] if q['subject']=='機車筆試'}
    new = {q['source_id'] for q in bank['questions']}
    if not old <= new:raise ValueError('Updated bank would drop existing motorcycle questions')
    return {**catalog, 'questions':[q for q in catalog['questions'] if q['subject']!='機車筆試']+bank['questions']}


def preserve_for_rebuild(root, stage):
    """Carry the existing reviewed bank and immutable figures into a candidate."""
    import shutil
    from scripts.visual_materials import visual_problem
    catalog=json.loads((root/'data/catalog.json').read_text())
    questions=[q for q in catalog['questions'] if q['subject']=='機車筆試']
    if not questions:return
    dest=stage/'data/private/motorcycle-preserved.json'
    dest.parent.mkdir(parents=True,exist_ok=True)
    for q in questions:
        problem=visual_problem(q,root/'data/rendered')
        if problem:raise ValueError(problem)
        for name in q.get('images',[]):
            target=stage/'data/rendered'/name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/'data/rendered'/name,target)
    dest.write_text(json.dumps({'questions':questions},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pdf',type=Path)
    parser.add_argument('--merge-bank',type=Path)
    parser.add_argument('--catalog',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--rendered',type=Path)
    args=parser.parse_args()
    if args.merge_bank:
        if not args.catalog:parser.error('--catalog required for merge')
        result=merge(json.loads(args.catalog.read_text()),json.loads(args.merge_bank.read_text()))
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2));return
    if not args.pdf or not args.rendered:parser.error('--pdf and --rendered required')
    bank=extract(args.pdf,args.rendered)
    import os
    os.environ['STUDY_RENDERED']=str(args.rendered.resolve())
    errors={q['number']:audit_question(q) for q in bank['questions'] if audit_question(q)}
    if errors:raise ValueError(errors)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(bank,ensure_ascii=False,indent=2))
    print(json.dumps({'questions':len(bank['questions']),'images':sum(len(q['images']) for q in bank['questions']),
                      'concepts':dict(Counter(q['concept'] for q in bank['questions']))},ensure_ascii=False))

if __name__=='__main__':main()
