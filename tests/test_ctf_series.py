import json
from pathlib import Path
from ctf_series import difficulty,SERIES

def test_author_difficulty_and_no_solution_hints():
    result=difficulty(readme='## Difficulty\nbeginner: exploit a shared prime using gcd\n')
    assert result['basis']=='author' and result['rank']==1
    assert 'gcd' not in json.dumps(result)
    assert difficulty(readme='## Difficulty: Hard\n')['rank']==4
    assert difficulty(readme='## Difficulty\nbeginner | intermediate: secret method')['label']=='入門～中階'

def test_fixed_points_are_estimates_and_dynamic_unknown():
    assert difficulty({'points':100})['rank']==1
    assert difficulty({'points':500})['rank']==5
    assert difficulty({'points':200})['basis']=='points'
    assert difficulty({'type':'dynamic','points':500})['rank']==99
    assert difficulty({'initial':500})['basis']=='unknown'

def test_every_question_has_one_series_and_monotonic_order():
    items=json.loads((Path(__file__).resolve().parents[1]/'data/private/ctf.json').read_text())
    assert len({i['id'] for i in items})==277
    assert {i['series']['id'] for i in items}==set(SERIES)
    for category in SERIES:
        group=sorted((i for i in items if i['series']['id']==category),key=lambda i:i['series_position'])
        assert [i['series_position'] for i in group]==list(range(1,len(group)+1))
        ranks=[i['difficulty']['rank'] for i in group]
        assert ranks==sorted(ranks)
        assert all(i['series']['id']==i['subject'] for i in group)
