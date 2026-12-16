"""檢查並發布當天推薦。有重複就拒絕，不會寫入任何檔案。

python3 publish.py --seen            列出所有推薦過的文章（選文前看）
python3 publish.py --check 檔案.json  只檢查，不寫入
python3 publish.py 檔案.json          檢查通過後寫入 picks.json、commit、push

檔案格式：{"date": "YYYY-MM-DD", "picks": [五篇]}
"""
import datetime, json, re, subprocess, sys
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit

FIELDS = ('slot', 'tag', 'source', 'published', 'title', 'summary', 'url')
TRACKING = re.compile(r'^(utm_|fbclid$|gclid$|from$|ref$)')
TOPIC_DAYS = 30  # 這段時間內，同一個《作品／展覽》不重複推薦


def norm_url(u):
    p = urlsplit(u.strip())
    host = re.sub(r'^(www|m|amp)\.', '', p.netloc.lower())
    q = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not TRACKING.match(k)))
    return host + p.path.rstrip('/') + ('?' + q if q else '')


def norm_title(t):
    return re.sub(r'[\W_]+', '', t).lower()


def works(t):
    return {norm_title(w) for w in re.findall(r'《([^》]+)》', t) if len(norm_title(w)) >= 3}


def same(new, old, recent):
    """回傳重複的原因；沒有重複就回傳 None。"""
    if norm_url(new['url']) == norm_url(old['url']):
        return '網址相同'
    a, b = norm_title(new['title']), norm_title(old['title'])
    if a == b or SequenceMatcher(None, a, b).ratio() >= 0.8:
        return '標題幾乎相同'
    if recent and any(x in y or y in x for x in works(new['title']) for y in works(old['title'])):
        return f'{TOPIC_DAYS} 天內推薦過同一個作品或展覽'
    return None


def check(day, days):
    try:
        date = datetime.date.fromisoformat(day['date'])
    except (KeyError, TypeError, ValueError):
        return ['date 必須是 YYYY-MM-DD']
    picks = day.get('picks') or []
    errors = []
    if any(d['date'] == day['date'] for d in days):
        errors.append(f"{day['date']} 已經發布過")
    if len(picks) != 5:
        errors.append(f'要 5 篇，現在是 {len(picks)} 篇')
    for i, p in enumerate(picks, 1):
        missing = [f for f in FIELDS if not str(p.get(f) or '').strip()]
        if missing:
            errors.append(f"第 {i} 篇缺欄位：{', '.join(missing)}")
    if errors:
        return errors
    for i, p in enumerate(picks):
        past = [(d['date'], o, (date - datetime.date.fromisoformat(d['date'])).days <= TOPIC_DAYS)
                for d in days for o in d['picks']]
        past += [('同一天', o, True) for o in picks[:i]]
        for when, old, recent in past:
            why = same(p, old, recent)
            if why:
                errors.append(f"第 {i + 1} 篇重複（{why}）：{p['title']}\n    先前：{when} {old['title']}")
                break
    return errors


def main(args):
    data = json.load(open('picks.json', encoding='utf-8'))
    if args == ['--seen']:
        for d in data['days']:
            for p in d['picks']:
                print(d['date'], p['source'], p['title'], p['url'], sep=' | ')
        return 0
    dry = args[:1] == ['--check']
    files = args[1:] if dry else args
    if len(files) != 1:
        print(__doc__)
        return 2
    day = json.load(open(files[0], encoding='utf-8'))
    errors = check(day, data['days'])
    if errors:
        print('未發布，請換掉有問題的文章後重跑：')
        print('\n'.join('- ' + e for e in errors))
        return 1
    if dry:
        print('檢查通過')
        return 0
    data['days'].insert(0, day)
    with open('picks.json', 'w', encoding='utf-8') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    git = lambda *a: subprocess.run(['git', *a], check=True)
    git('add', 'picks.json', 'prefs.md')
    git('commit', '-m', f"Daily picks {day['date']}")
    git('push', 'origin', 'HEAD:main')
    print('已發布', day['date'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
