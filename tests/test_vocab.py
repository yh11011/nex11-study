"""Self-contained tests for MOE basic 1200 vocabulary schema and idempotent importer."""
import sqlite3
from pathlib import Path

import pytest

from scripts.import_vocab_1200 import import_words
from vocab import ensure_vocab_schema, normalize_pos


def _build_synthetic_source_db(path: Path) -> tuple[Path, int]:
    """Create a synthetic junior_vocabulary.db fixture matching the real schema."""
    rows: list[tuple[str, str, str, str]] = [
        # Core words in '數字與序數' (25 words)
        ('zero', '零', '基本1200', '名詞/形容詞'),
        ('one', '一', '基本1200', '名詞/形容詞'),
        ('two', '二', '基本1200', '名詞/形容詞'),
        ('three', '三', '基本1200', '名詞/形容詞'),
        ('four', '四', '基本1200', '名詞/形容詞'),
        ('five', '五', '基本1200', '名詞/形容詞'),
        ('six', '六', '基本1200', '名詞/形容詞'),
        ('seven', '七', '基本1200', '名詞/形容詞'),
        ('eight', '八', '基本1200', '名詞/形容詞'),
        ('nine', '九', '基本1200', '名詞/形容詞'),
        ('ten', '十', '基本1200', '名詞/形容詞'),
        ('eleven', '十一', '基本1200', '名詞/形容詞'),
        ('twelve', '十二', '基本1200', '名詞/形容詞'),
        ('thirteen', '十三', '基本1200', '名詞/形容詞'),
        ('fourteen', '十四', '基本1200', '名詞/形容詞'),
        ('fifteen', '十五', '基本1200', '名詞/形容詞'),
        ('sixteen', '十六', '基本1200', '名詞/形容詞'),
        ('seventeen', '十七', '基本1200', '名詞/形容詞'),
        ('eighteen', '十八', '基本1200', '名詞/形容詞'),
        ('nineteen', '十九', '基本1200', '名詞/形容詞'),
        ('twenty', '二十', '基本1200', '名詞/形容詞'),
        ('thirty', '三十', '基本1200', '名詞/形容詞'),
        ('forty', '四十', '基本1200', '名詞/形容詞'),
        ('fifty', '五十', '基本1200', '名詞/形容詞'),
        ('hundred', '百', '基本1200', '名詞/形容詞'),
        # Core words in '時間與日期' (24 words)
        ('monday', '星期一', '基本1200', '名詞'),
        ('tuesday', '星期二', '基本1200', '名詞'),
        ('wednesday', '星期三', '基本1200', '名詞'),
        ('thursday', '星期四', '基本1200', '名詞'),
        ('friday', '星期五', '基本1200', '名詞'),
        ('saturday', '星期六', '基本1200', '名詞'),
        ('sunday', '星期日', '基本1200', '名詞'),
        ('january', '一月', '基本1200', '名詞'),
        ('february', '二月', '基本1200', '名詞'),
        ('march', '三月', '基本1200', '名詞'),
        ('april', '四月', '基本1200', '名詞'),
        ('may', '五月', '基本1200', '名詞'),
        ('june', '六月', '基本1200', '名詞'),
        ('july', '七月', '基本1200', '名詞'),
        ('august', '八月', '基本1200', '名詞'),
        ('september', '九月', '基本1200', '名詞'),
        ('october', '十月', '基本1200', '名詞'),
        ('november', '十一月', '基本1200', '名詞'),
        ('december', '十二月', '基本1200', '名詞'),
        ('spring', '春天', '基本1200', '名詞'),
        ('summer', '夏天', '基本1200', '名詞'),
        ('autumn', '秋天', '基本1200', '名詞'),
        ('winter', '冬天', '基本1200', '名詞'),
        ('today', '今天', '基本1200', '名詞/副詞'),
        # Core words in '顏色與外觀' (23 words)
        ('red', '紅色', '基本1200', '名詞/形容詞'),
        ('blue', '藍色', '基本1200', '名詞/形容詞'),
        ('yellow', '黃色', '基本1200', '名詞/形容詞'),
        ('green', '綠色', '基本1200', '名詞/形容詞'),
        ('black', '黑色', '基本1200', '名詞/形容詞'),
        ('white', '白色', '基本1200', '名詞/形容詞'),
        ('brown', '棕色', '基本1200', '名詞/形容詞'),
        ('gray', '灰色', '基本1200', '名詞/形容詞'),
        ('orange', '橘色', '基本1200', '名詞/形容詞'),
        ('pink', '粉紅色', '基本1200', '名詞/形容詞'),
        ('purple', '紫色', '基本1200', '名詞/形容詞'),
        ('dark', '黑暗的', '基本1200', '形容詞'),
        ('bright', '明亮的', '基本1200', '形容詞'),
        ('big', '大的', '基本1200', '形容詞'),
        ('small', '小的', '基本1200', '形容詞'),
        ('tall', '高的', '基本1200', '形容詞'),
        ('short', '矮的;短的', '基本1200', '形容詞'),
        ('long', '長的', '基本1200', '形容詞'),
        ('wide', '寬的', '基本1200', '形容詞'),
        ('thin', '薄的;瘦的', '基本1200', '形容詞'),
        ('heavy', '重的', '基本1200', '形容詞'),
        ('round', '圓的', '基本1200', '形容詞'),
        ('clean', '乾淨的', '基本1200', '形容詞'),
        # Repeated meaning clause deduplication test (overflows into largest bucket -> still <=30)
        ('about', '在四周;在附近;大約; 大約;關於', '基本1200', '副詞/介系詞'),
        # Rows that MUST be excluded by the importer:
        ("can't", '不能', '基本1200', '縮短形'),
        ("don't", '不', '基本1200', '縮短形'),
        ('roc', '中華民國', '基本1200', '名詞'),
        ('USA', '美國', '基本1200', '名詞'),
        ('advanced', '進階的', '進階800', '形容詞'),
    ]
    expected_kept = 25 + 24 + 23 + 1

    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                english TEXT NOT NULL,
                chinese TEXT NOT NULL DEFAULT '',
                folder TEXT NOT NULL,
                part_of_speech TEXT DEFAULT '',
                error_count INTEGER DEFAULT 0
            )
            """
        )
        conn.executemany(
            'INSERT INTO words (english, chinese, folder, part_of_speech) VALUES (?, ?, ?, ?)',
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return path, expected_kept


@pytest.fixture()
def vocab_source_db(tmp_path: Path) -> tuple[Path, int]:
    return _build_synthetic_source_db(tmp_path / 'junior_vocabulary_fixture.db')


def test_normalize_pos():
    assert normalize_pos('名詞') == 'n.'
    assert normalize_pos('動詞/名詞') == 'v./n.'
    assert normalize_pos('副詞/介系詞') == 'adv./prep.'
    assert normalize_pos('') == ''


def test_import_idempotent_and_user_isolation(tmp_path: Path, vocab_source_db: tuple[Path, int]):
    source_db, expected_count = vocab_source_db
    db_path = tmp_path / 'study_test.db'
    r1 = import_words(db_path, source_db)
    assert r1['imported'] == expected_count
    assert r1['total_in_db'] == expected_count
    assert r1['group_count'] == 3
    assert r1['min_group_size'] >= 20
    assert r1['max_group_size'] <= 30

    conn = sqlite3.connect(db_path)
    try:
        ensure_vocab_schema(conn)
        # Excluded rows must not be imported
        excluded = conn.execute(
            "SELECT word FROM vocab_words WHERE LOWER(word) IN (\"can't\", \"don't\", 'roc', 'usa', 'advanced')"
        ).fetchall()
        assert excluded == []

        word_id = conn.execute("SELECT id FROM vocab_words WHERE word='about'").fetchone()[0]
        meaning = conn.execute("SELECT meaning_zh FROM vocab_words WHERE id=?", (word_id,)).fetchone()[0]
        assert meaning.count('大約') == 1

        # Simulate enriched example + two isolated users
        with conn:
            conn.execute(
                "UPDATE vocab_words SET example_en='Talk about it.', example_zh='談談這件事。' WHERE id=?",
                (word_id,),
            )
            conn.execute(
                "INSERT INTO vocab_user_progress(user_id, word_id, mastery_level, wrong_count) VALUES('1', ?, 4, 0)",
                (word_id,),
            )
            conn.execute(
                "INSERT INTO vocab_user_progress(user_id, word_id, mastery_level, wrong_count) VALUES('1001', ?, 1, 3)",
                (word_id,),
            )
    finally:
        conn.close()

    # Re-run import: counts, examples, and per-user progress must remain intact
    r2 = import_words(db_path, source_db)
    assert r2['total_in_db'] == expected_count

    conn = sqlite3.connect(db_path)
    try:
        ex_en, ex_zh = conn.execute(
            "SELECT example_en, example_zh FROM vocab_words WHERE word='about'"
        ).fetchone()
        assert ex_en == 'Talk about it.'
        assert ex_zh == '談談這件事。'
        u1 = conn.execute(
            "SELECT mastery_level, wrong_count FROM vocab_user_progress WHERE user_id='1' AND word_id=?",
            (word_id,),
        ).fetchone()
        u2 = conn.execute(
            "SELECT mastery_level, wrong_count FROM vocab_user_progress WHERE user_id='1001' AND word_id=?",
            (word_id,),
        ).fetchone()
        assert u1 == (4, 0)
        assert u2 == (1, 3)
    finally:
        conn.close()


def test_vocab_api_modes_wrong_book_and_isolation(tmp_path: Path, vocab_source_db: tuple[Path, int]):
    from contextlib import contextmanager
    from fastapi import FastAPI, Header, HTTPException
    from fastapi.testclient import TestClient
    from vocab import install as install_vocab

    source_db, expected_count = vocab_source_db
    db_path = tmp_path / 'vocab_api.db'
    import_words(db_path, source_db)

    @contextmanager
    def db():
        c = sqlite3.connect(db_path)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def user(authorization: str = Header(default='')):
        if not authorization.startswith('Bearer u-'):
            raise HTTPException(401, 'unauthorized')
        return authorization[9:]

    app = FastAPI()
    install_vocab(app, db, user)
    client = TestClient(app)

    # Unauthenticated -> 401
    assert client.get('/study/api/vocab/overview').status_code == 401

    h1 = {'Authorization': 'Bearer u-1'}
    h2 = {'Authorization': 'Bearer u-3'}

    # Overview
    ov1 = client.get('/study/api/vocab/overview', headers=h1)
    assert ov1.status_code == 200
    d1 = ov1.json()
    assert d1['total_words'] == expected_count
    assert len(d1['groups']) == 3
    first_group = d1['groups'][0]['topic_group']

    # Words list & flashcard review + star for user 1
    words_res = client.get(f'/study/api/vocab/words?topic_group={first_group}&limit=10', headers=h1)
    assert words_res.status_code == 200
    w0 = words_res.json()['items'][0]
    wid0 = w0['id']

    rev = client.post(
        '/study/api/vocab/review',
        headers=h1,
        json={'word_id': wid0, 'result': 'wrong', 'question_mode': 'flashcard'},
    )
    assert rev.status_code == 200
    assert rev.json()['wrong_count'] == 1

    st = client.patch(f'/study/api/vocab/words/{wid0}/star', headers=h1, json={'starred': True})
    assert st.status_code == 200 and st.json()['is_starred'] is True

    # Strict account isolation: user 3 must see 0 seen, 0 wrong, 0 starred
    ov2 = client.get('/study/api/vocab/overview', headers=h2).json()
    assert ov2['seen_words'] == 0
    assert ov2['wrong_book_count'] == 0
    assert ov2['starred_count'] == 0

    # Test all 3 quiz modes: en_to_zh, zh_to_en, listening
    for qmode in ('en_to_zh', 'zh_to_en', 'listening'):
        cr = client.post(
            '/study/api/vocab/sessions',
            headers=h1,
            json={'topic_group': first_group, 'question_mode': qmode, 'count': 5},
        )
        assert cr.status_code == 200, cr.text
        sess = cr.json()
        assert sess['total_questions'] == 5
        assert sess['completed'] is False
        # Correct answer must NOT be leaked before submit
        assert 'correct_label' not in sess['questions'][0]
        assert len(sess['questions'][0]['options']) == 4
        if qmode == 'listening':
            assert sess['questions'][0]['audio_word']
            assert 'meaning_zh' not in sess['questions'][0]

        # User 3 cannot access user 1's vocab session
        assert client.get(f"/study/api/vocab/sessions/{sess['id']}", headers=h2).status_code == 404

        # Submit answers (force at least 1 wrong by picking 'A' for all, or verify grading)
        answers = {str(q['word_id']): 'A' for q in sess['questions']}
        sub = client.post(
            f"/study/api/vocab/sessions/{sess['id']}/submit",
            headers=h1,
            json={'answers': answers, 'elapsed_ms': 4000},
        )
        assert sub.status_code == 200, sub.text
        graded = sub.json()
        assert graded['completed'] is True
        assert 'correct_label' in graded['questions'][0]
        assert graded['answered_count'] == 5

    # Wrong book retry quiz works for user 1, fails cleanly (422) for user 3 who has 0 wrong words
    wrong_quiz_u1 = client.post(
        '/study/api/vocab/sessions',
        headers=h1,
        json={'wrong_only': True, 'question_mode': 'mixed', 'count': 5},
    )
    assert wrong_quiz_u1.status_code == 200
    assert wrong_quiz_u1.json()['total_questions'] >= 1

    wrong_quiz_u2 = client.post(
        '/study/api/vocab/sessions',
        headers=h2,
        json={'wrong_only': True, 'question_mode': 'mixed', 'count': 5},
    )
    assert wrong_quiz_u2.status_code == 422
