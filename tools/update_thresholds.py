"""Завантажує пороги відміток для всіх танків 5+ рівня з Wargaming API.

Запуск: WG_APPLICATION_ID=... python3 tools/update_thresholds.py
Ключ береться лише зі змінної оточення і ніде не друкується.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = 'https://api.worldoftanks.%s/wot/%s/'
PERCENTILES = (20, 40, 55, 65, 75, 85, 95, 100)
REGIONS = ('eu',)           # можна додати 'com' (NA) і 'asia'
MIN_TANKS = 200             # менше - отже, щось пішло не так, стару таблицю не чіпаємо


def call(region, method, **params):
    params['application_id'] = os.environ['WG_APPLICATION_ID'].strip()
    url = API % (region, method) + '?' + urllib.parse.urlencode(params)
    problem = None
    for attempt in range(4):
        time.sleep(0.3 + attempt * 5)       # ліміт запитів на секунду
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                blob = json.load(resp)
        except (OSError, ValueError) as e:
            problem = type(e).__name__      # без тексту помилки: у ньому міг би бути ключ
            continue
        if blob.get('status') == 'ok':
            return blob
        problem = (blob.get('error') or {}).get('message')
        if problem not in ('REQUEST_LIMIT_EXCEEDED', 'SOURCE_NOT_AVAILABLE'):
            break
    sys.exit('%s %s: %s' % (region, method, problem))


def tank_ids(region):
    ids, page, pages = [], 1, 1
    while page <= pages:
        blob = call(region, 'encyclopedia/vehicles', fields='tank_id,tier', limit=100, page_no=page)
        ids += [int(tid) for tid, tank in (blob['data'] or {}).items()
                if tank and tank['tier'] >= 5]      # відмітки є лише з 5 рівня
        pages = (blob.get('meta') or {}).get('page_total') or 1
        page += 1
    return sorted(set(ids))


def update(region):
    ids = tank_ids(region)
    tanks, updated_at = {}, 0
    for i in range(0, len(ids), 100):
        data = call(region, 'tanks/mastery', distribution='damage',
                    percentile=','.join(map(str, PERCENTILES)),
                    tank_id=','.join(map(str, ids[i:i + 100])))['data']
        updated_at = max(updated_at, data.get('updated_at') or 0)
        for tid, row in (data.get('distribution') or {}).items():
            values = [int((row or {}).get(str(p)) or 0) for p in PERCENTILES]
            if all(values):
                tanks[tid] = values
    if len(tanks) < MIN_TANKS:
        sys.exit('%s: only %d tanks, keeping the old table' % (region, len(tanks)))
    lines = ',\n'.join('"%s":%s' % (t, json.dumps(tanks[t], separators=(',', ':')))
                       for t in sorted(tanks, key=int))
    with open('thresholds_%s.json' % region, 'w') as fh:
        fh.write('{"updated_at":%d,"percentiles":%s,"tanks":{\n%s\n}}\n'
                 % (updated_at, json.dumps(PERCENTILES), lines))
    print('%s: %d of %d tanks' % (region, len(tanks), len(ids)))


if __name__ == '__main__':
    if not os.environ.get('WG_APPLICATION_ID', '').strip():
        sys.exit('WG_APPLICATION_ID is not set')
    for name in REGIONS:
        update(name)
