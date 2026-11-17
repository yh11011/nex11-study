#!/usr/bin/env python3
"""Build a private, source-bound candidate; publish only with --publish.

Never execute downloaded code. Source HTML/PDF and generated assets stay private.
The APCS tables are separate from school catalog rebuilds and retain old versions.
"""
import argparse
from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from apcs import encoded, import_bank, init_schema, validate_bank


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + '.part')
        try:
            subprocess.run(['curl', '-fsSL', '--connect-timeout', '5', '--max-time', '25', '--max-filesize', '15000000', url, '-o', str(temp)], check=True, capture_output=True)
            temp.replace(path)
        finally: temp.unlink(missing_ok=True)
    return path


def topic(text):
    for words, label in [(['遞迴', '遞回'], '遞迴與函式'), (['二分', '搜尋', '排序'], '排序與搜尋'),
                         (['樹', '圖論', '最短路徑'], '圖論'), (['字串', '字元', '陣列', '列表', '矩陣'], '陣列與字串'),
                         (['迴圈', 'while', 'for '], '條件與迴圈')]:
        if any(w in text for w in words): return label
    return '程式識讀與演算法'


def concept_pdfs(private, owner):
    import fitz
    problems = []
    manifests = json.loads((private/'apcs/sources/pdf-sources.json').read_text())
    for source in manifests:
        name = source['name']
        if 'concept' not in name and '識讀' not in name: continue
        path = private/'apcs/sources'/name
        doc = fitz.open(path)
        lang = 'Python' if 'Python' in name else 'C'
        exam = {'1050305APCSconcept.pdf': '2016-03', '1051029APCSconcept.pdf': '2016-10',
                '1060304APCSconcept.pdf': '2017-03'}.get(name, '2025-範例-'+lang)
        starts = []; answers = []
        for pi, page in enumerate(doc):
            for block in page.get_text('dict')['blocks']:
                for line in block.get('lines', []):
                    text = ''.join(s['text'] for s in line['spans']).strip()
                    x, y = line['bbox'][:2]
                    match = re.match(r'^(\d{1,2})\.', text)
                    if x < 110 and match: starts.append((pi, y, int(match[1])))
                    red = ''.join(s['text'] for s in line['spans'] if ((s['color'] >> 16) & 255) > 150 and ((s['color'] >> 8) & 255) < 80)
                    match = re.search(r'\(([A-D])\)', red)
                    if match: answers.append((pi, y, match[1]))
        starts.sort()
        expected = 30 if '識讀' in name else 25
        if [x[2] for x in starts] != list(range(1, expected+1)):
            raise ValueError(f'Incomplete PDF numbering: {name}')
        # Normalize PDF drawing colors before rendering, removing red answer cues.
        # Also process Form XObjects, since Word-generated PDFs can nest text.
        numeric = rb'[-+]?(?:\d*\.\d+|\d+)'
        for xref in range(1, doc.xref_length()):
            if not doc.xref_is_stream(xref) or '/Subtype /Image' in doc.xref_object(xref): continue
            stream = doc.xref_stream(xref)
            pattern = rb'(?<!\S)('+numeric+rb')\s+('+numeric+rb')\s+('+numeric+rb')\s+(rg|RG|sc|SC|scn|SCN)\b'
            clean = re.sub(pattern, lambda m: b'0 0 0 '+m[4] if float(m[1])>0.5 and float(m[2])<0.4 and float(m[3])<0.4 else m[0], stream)
            if stream != clean: doc.update_stream(xref, clean)
        doc = fitz.open(stream=doc.tobytes(), filetype="pdf")
        assets = []
        for pi, page in enumerate(doc):
            # No source answer-colored spans may survive in the delivered image.
            for block in page.get_text('dict')['blocks']:
                for line in block.get('lines', []):
                    if any(((s['color']>>16)&255)>150 and ((s['color']>>8)&255)<80 for s in line['spans']):
                        raise ValueError(f'Answer color remains after normalization: {name} page {pi+1}')
            image = page.get_pixmap(matrix=fitz.Matrix(1.8, 1.8), alpha=False).tobytes('png')
            image_sha = hashlib.sha256(image).hexdigest()
            target = private/'apcs/assets'/(image_sha+'.png'); target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists(): target.write_bytes(image)
            assets.append({'path': str(target.relative_to(private)), 'sha256': image_sha, 'name': f'原卷第 {pi+1} 頁（答案顏色已移除）'})
        for i, (pi, y, number) in enumerate(starts):
            end = starts[i+1][:2] if i+1<len(starts) else (len(doc), 0)
            candidates = [a for a in answers if (pi,y) <= a[:2] < end]
            if len(candidates) != 1: raise ValueError(f'Answer ambiguity {name} #{number}: {candidates}')
            last = end[0] if end[0]<len(doc) and end[1]>100 else end[0]-1
            last = max(pi, last)
            pages = list(range(pi, last+1))
            raw = '\n'.join(doc[p].get_text() for p in pages)
            q_assets = []
            for p in pages:
                if sum(1 for s in starts if s[0] == p) > 1:
                    y0 = 262 if ('C題本' in name and number == 22 and p == pi) else (max(60, y - 14) if p == pi else 60)
                    y1 = 272 if ('C題本' in name and number == 21 and p == last) else (end[1] - 6 if i+1 < len(starts) and end[0] == p else doc[p].rect.height - 35)
                    rect = fitz.Rect(0, y0, doc[p].rect.width, max(y0 + 20, y1))
                    crop_img = doc[p].get_pixmap(matrix=fitz.Matrix(1.8, 1.8), clip=rect, alpha=False).tobytes('png')
                    crop_sha = hashlib.sha256(crop_img).hexdigest()
                    crop_target = private/'apcs/assets'/(crop_sha+'.png')
                    if not crop_target.exists(): crop_target.write_bytes(crop_img)
                    q_assets.append({'path': str(crop_target.relative_to(private)), 'sha256': crop_sha, 'name': f'第 {number} 題原卷裁切（答案顏色已移除）'})
                q_assets.append(assets[p])
            problems.append({'id': f'apcs-{exam}-concept-{number:02}', 'kind': 'concept', 'title': f'{exam} 程式識讀 第 {number} 題',
                'exam': exam, 'number': number, 'language': lang, 'topic': topic(raw),
                'body': f'請依下方原卷作答第 {number} 題。程式與圖表保留原卷版面；選項請選 A、B、C 或 D。',
                'options': list('ABCD'), 'correct': candidates[0][2], 'solution': '依來源題本的紅色正解標記核對。',
                'assets': q_assets, 'owner_user_id': owner, 'visibility': 'private',
                'sources': [{'url': source['url'], 'label': '官方題本公開鏡像（學校班級網站）', 'sha256': sha(path)}],
                'content_status': '原卷逐題索引；正解依題本標記', 'answer_evidence': {'page': candidates[0][0]+1, 'color': 'red'},
                'judge_ready': True, 'judge_label': '題本答案判分'})
    return problems


def coding_html(private, owner, cutoff):
    from bs4 import BeautifulSoup
    from markdownify import markdownify
    problems = []; missing = []
    files = sorted((private/'apcs/sources').glob('apcs*.html'))
    dates_file = private/'apcs/sources/exam-dates.json'
    dates = json.loads(dates_file.read_text()) if dates_file.exists() else {}
    for path in files:
        m = re.fullmatch(r'apcs(\d{4})(\d{2})(p|b|m|mh|h)(\d)\.html', path.name)
        if not m: continue
        year, month, level, number = m.groups()
        exam = f'{year}-{month}'
        # A month alone does not establish that a future November sitting occurred by Nov 4.
        if exam > cutoff[:7] or (exam == cutoff[:7] and dates.get(exam, {}).get('date', '9999') > cutoff):
            missing.append({'id': path.stem, 'reason': '場次日期待核對，未納入歷屆收錄'}); continue
        soup = BeautifulSoup(path.read_text(), 'html.parser'); node = soup.select_one('.content-description')
        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else 'https://apcs.aacpoj.com/problem/'+path.stem
        if not node:
            missing.append({'id': path.stem, 'reason': '缺完整題幹'}); continue
        samples_in = []; samples_out = []
        for heading in node.select('h1,h2,h3,h4,h5,strong'):
            title = heading.get_text(' ', strip=True)
            if re.search(r'(範例|Sample).*?(輸入|Input)', title, re.I):
                pre = heading.find_next('pre')
                if pre: samples_in.append(pre.get_text().strip('\n')+'\n')
            elif re.search(r'(範例|Sample).*?(輸出|Output)', title, re.I):
                pre = heading.find_next('pre')
                if pre: samples_out.append(pre.get_text().strip('\n')+'\n')
        assets = []
        for image in node.select('img'):
            image_url = urljoin(url, image.get('src', ''))
            if urlparse(image_url).scheme not in ('https', 'http'): raise ValueError('Unexpected image URL')
            import fitz
            file = private/'apcs/sources'/('image-'+hashlib.sha256(image_url.encode()).hexdigest())
            try:
                fetch(image_url, file)
                raw_image = file.read_bytes()
                if b'<svg' in raw_image[:1000]:
                    svg = fitz.open(stream=raw_image, filetype='svg')
                    pix = svg[0].get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                else:
                    pix = fitz.Pixmap(raw_image)
                data = pix.tobytes('png')
                checksum = hashlib.sha256(data).hexdigest()
                target = private/'apcs/assets'/(checksum+'.png'); target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists(): target.write_bytes(data)
                assets.append({'path': str(target.relative_to(private)), 'sha256': checksum, 'name': image.get('alt') or f'附圖 {len(assets)+1}'})
                image.replace_with(soup.new_string(f'\n〔附圖 {len(assets)}，見題目下方〕\n'))
            except Exception:
                missing.append({'id': path.stem, 'reason': '附圖下載或轉換失敗', 'url': image_url})
                break
        else:
            for el in node.select('script,style,iframe'): el.decompose()
            title = soup.select_one('h1').get_text(' ', strip=True)
            # Convert MathJax delimiters before Markdown conversion, which escapes backslashes.
            html = str(node).replace('\\(', '$').replace('\\)', '$').replace('\\[', '$$').replace('\\]', '$$')
            body = markdownify(html, heading_style='ATX', escape_misc=False, escape_underscores=False, escape_asterisks=False).strip()
            samples = [{'input': a, 'output': b} for a,b in zip(samples_in,samples_out)] if len(samples_in)==len(samples_out) else []
            if not samples: missing.append({'id': path.stem, 'reason': '無法核對範例配對；保留閱讀'})
            problems.append({'id': path.stem, 'kind': 'coding', 'title': title, 'exam': exam+('-'+level if level!='p' else ''),
                'number': int(number), 'topic': topic(body), 'language': 'Python 3', 'body': body, 'samples': samples,
                'assets': assets, 'sources': [{'url': url, 'label': 'AACPOJ 公開歷屆題敘', 'sha256': sha(path)}],
                'owner_user_id': owner, 'visibility': 'private', 'solution_url': url+'/editorial',
                'content_status': '考後回憶重建；可能與原題有差異' if '考後回憶' in body or '回憶整理' in body else '公開題敘；非官方原卷版本', 'judge_ready': False, 'judge_label': '僅範例試跑',
                'limits': {'cpu_seconds': 2, 'wall_seconds': 5, 'memory_mib': 256}, 'comparator': 'tokens'})
    return problems, missing


def prepare_zerojudge(private):
    from html import escape
    registry = private/'apcs/sources/zerojudge-sources.json'
    sources = {}
    if not registry.exists(): return sources
    for meta in json.loads(registry.read_text()):
        original = private/'apcs/sources'/('zj-'+meta['id']+'.json')
        raw = json.loads(original.read_text())
        data = raw.get('data', raw); data = data.get('result', data)
        if data.get('display') != 'open' or not data.get('content'): raise ValueError('Source is not a public problem')
        level = {'初級':'b', '中級':'m', '中高級':'mh', '高級':'h'}[meta['level']] if meta['exam']>='2025-10' else 'p'
        pid = 'apcs'+meta['exam'].replace('-','')+level+str(meta['number'])
        html = '<h1>'+escape(data['title'])+'</h1><div class="content-description">'+data['content']
        html += '<h4>輸入格式</h4>'+data['theinput']+'<h4>輸出格式</h4>'+data['theoutput']
        for i,(a,b) in enumerate(zip(data['sampleinputs'],data['sampleoutputs']),1):
            html += f'<h4>範例輸入 {i}</h4><pre>'+escape(a)+f'</pre><h4>範例輸出 {i}</h4><pre>'+escape(b)+'</pre>'
        html += '</div>'
        # Absolute source media paths are resolved against ZeroJudge, not the fallback HTML host.
        from bs4 import BeautifulSoup
        soup=BeautifulSoup(html,'html.parser')
        for image in soup.select('img'): image['src']=urljoin('https://zerojudge.tw/',image.get('src',''))
        (private/'apcs/sources'/(pid+'.html')).write_text(str(soup))
        sources[pid]={'url':'https://zerojudge.tw/ShowProblem?problemid='+meta['id'], 'label':'ZeroJudge 公開歷屆題敘', 'sha256':sha(original)}
    return sources


def algorithm_notes(private):
    from bs4 import BeautifulSoup
    index_path = private/'apcs/sources/funny-index.html'
    notes = {}
    if not index_path.exists(): return notes
    soup = BeautifulSoup(index_path.read_text(errors='ignore'), 'html.parser')
    for tr in soup.select('tr'):
        cells = [td.get_text(' ', strip=True) for td in tr.select('td,th')]
        if len(cells) >= 7:
            m = re.search(r'(\d{4})/(\d{2})\s*第\s*(\d)\s*題', cells[4])
            if m:
                y, mo, num = m.groups()
                ym = f'{y}-{mo}'
                lvl = {'初級':'b', '中級':'m', '中高級':'mh', '高級':'h'}.get(cells[3], 'p') if ym >= '2025-10' else 'p'
                pid = f'apcs{y}{mo}{lvl}{num}'
                notes[pid] = f'### 解題核心思路\n\n- **主題章節**：{cells[2]}（{cells[3]}）\n- **核心技巧**：{cells[5]}\n- **目標複雜度**：`{cells[6]}`'
    return notes


def build(private, owner, cutoff):
    extra_sources = prepare_zerojudge(private)
    notes = algorithm_notes(private)
    concepts = concept_pdfs(private, owner)
    coding, missing = coding_html(private, owner, cutoff)
    for p in coding:
        if p['id'] in extra_sources:
            p['sources']=[extra_sources[p['id']]]
            p['solution_url']=extra_sources[p['id']]['url']
            p['content_status']='ZeroJudge 公開題敘；非官方原卷版本'
        if p['id'] in notes:
            p['solution'] = notes[p['id']]
    # Private reviewed overlays include reference solutions and deterministic test evidence.
    overlays = private/'apcs/test-overlays.json'
    if overlays.exists():
        overrides = json.loads(overlays.read_text())
        for p in coding:
            if p['id'] in overrides:
                overlay = overrides[p['id']]
                if overlay['source_sha256'] != p['sources'][0]['sha256']: raise ValueError('Stale test evidence')
                note_prefix = (notes[p['id']] + '\n\n') if p['id'] in notes else ''
                p.update({k:v for k,v in overlay.items() if k!='source_sha256'})
                if note_prefix and not p.get('solution', '').startswith('### 解題核心思路'):
                    p['solution'] = note_prefix + p.get('solution', '')
    for exam in sorted({p['exam'] for p in coding if p['exam']<'2025-10'}):
        numbers={p['number'] for p in coding if p['exam']==exam}
        for number in sorted(set(range(1,5))-numbers):
            missing.append({'id':f'{exam} 實作第 {number} 題','reason':'目前公開來源清冊未取得可核對題敘'})
    missing.append({'id':'其他未公開場次／級別（如 2026-07 等）','reason':'目前已查來源未取得完整題本，未宣稱全歷屆完整'})
    bank = {'schema': 1, 'problems': concepts+coding, 'inventory': {'as_of': cutoff,
        'concept': len(concepts), 'coding': len(coding), 'judge_ready': sum(p['judge_ready'] for p in coding),
        'missing': missing, 'notes': ['官方主站連線逾時，觀念題採官方題本公開鏡像。',
        '收錄範圍以已核對的公開來源清冊為準；未公開場次不視為完整。',
        '原創 24 題保留於原創練習入口。'],
        'by_exam': dict(Counter(p['exam'] for p in concepts+coding))}}
    validate_bank(bank, private)
    return bank


def publish(candidate, db, private):
    bank = json.loads(candidate.read_text()); validate_bank(bank, private)
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db, timeout=30) as c:
        init_schema(c)
        backup_dir = private/'apcs/backups'; backup_dir.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(backup_dir/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.db')) as backup:
            c.backup(backup)
        c.execute('BEGIN IMMEDIATE')
        before = c.execute('SELECT count(*) FROM apcs_submissions').fetchone()[0]
        import_bank(c, bank, private)
        assert before == c.execute('SELECT count(*) FROM apcs_submissions').fetchone()[0]
        assert c.execute('SELECT count(*) FROM apcs_versions WHERE active=1').fetchone()[0] == len(bank['problems'])
        c.commit()
    return bank['inventory']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--private', type=Path, default=ROOT/'data/private')
    parser.add_argument('--owner', default='1')
    parser.add_argument('--cutoff', default='2026-11-17')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--publish', type=Path)
    parser.add_argument('--db', type=Path, default=ROOT/'data/study.db')
    args = parser.parse_args()
    if args.publish: result = publish(args.publish, args.db, args.private)
    else:
        bank = build(args.private, args.owner, args.cutoff)
        output = args.output or args.private/'apcs/candidate.json'
        output.write_text(json.dumps(bank, ensure_ascii=False, indent=2)); result = bank['inventory']
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
