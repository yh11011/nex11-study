"""Source text selections for explicitly reviewed PDF layouts.

Math/symbol fonts can claim oversized bounding boxes that overlap other lines.
Use the first nonblank span's baseline for ordering and range membership. This
module never guesses question groups or answers and never marks a review valid.
"""


def column_lines(page, page_number, left, right):
    result=[]
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines',[]):
            spans=line['spans'];first=next((s for s in spans if s['text'].strip()),None)
            if first is None:continue
            x,baseline=first['origin']
            if not left<=x<right:continue
            text=''.join(s['text'] for s in spans).strip()
            result.append({'page':page_number,'baseline':baseline,'x':x,'text':text,'bbox':list(line['bbox'])})
    return sorted(result,key=lambda row:(row['baseline'],row['x']))


def select_lines(lines,begin,end):
    if begin>=end:raise ValueError('Invalid source text range')
    return [row for row in lines if begin<=(row['page'],row['baseline'])<end]
