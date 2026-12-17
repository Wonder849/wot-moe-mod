# -*- coding: utf-8 -*-
"""Розрахунок відмітки. Без імпортів гри, тому тестується окремо."""
import json
import math

# Ковзне середнє приблизно за 100 боїв. Коефіцієнт підібраний спільнотою, WG його не публікує.
K = 2.0 / 101
MARKS = (65, 85, 95)
PERCENTILES = (20, 40, 55, 65, 75, 85, 95, 100)
# Типове sigma/mu розподілу урону (константа з проєкту 14th_ua's MoE Calculator).
CV = 0.8079


def combined(damage, spot, track, stun, merged=0):
    """Урон, що йде у відмітку: свій + найбільше з засвіту, гусель, оглушення."""
    assist = max(spot, track)
    if not assist:          # гра ще не розділила засвіт і гуслі
        assist = merged
    return max(0, damage + max(assist, stun))


def project(avg, dmg):
    return avg + K * (dmg - avg)


def needed_for(avg, target):
    """Скільки треба набити в ЦЬОМУ бою, щоб середнє одразу стало target."""
    return int(math.ceil(max(0.0, avg + (target - avg) / K)))


def parse_response(text):
    """Відповідь WG API -> (ok, {tank_id: {відсоток: урон}}, текст помилки)."""
    try:
        blob = json.loads(text)
        if blob.get('status') != 'ok':
            return False, {}, str((blob.get('error') or {}).get('message'))
        table = {}
        for tid, row in (blob['data'].get('distribution') or {}).items():
            row = dict((int(p), int(d)) for p, d in (row or {}).items() if d)
            if all(m in row for m in MARKS):
                table[int(tid)] = row
        return True, table, None
    except Exception as e:
        return False, {}, repr(e)


def parse_table(text):
    """Спільна таблиця з GitHub -> {tank_id: {відсоток: урон}}."""
    blob = json.loads(text)
    pcts = [int(p) for p in blob['percentiles']]
    return dict((int(tid), dict(zip(pcts, row))) for tid, row in blob['tanks'].items())


def _z(p):
    """Обернений нормальний розподіл, бісекцією."""
    lo, hi = -6.0, 6.0
    for _ in range(50):
        mid = (lo + hi) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def estimate(percent, avg):
    """Груба оцінка порогів з одного відомого: твій відсоток при твоєму середньому."""
    if avg <= 0 or not 20 <= percent < 99.9:
        return {}
    mu = avg / (1 + CV * _z(percent / 100.0))
    return dict((p, int(round(mu * (1 + CV * _z(min(p, 99.5) / 100.0)))))
                for p in PERCENTILES)


def percent_at(dmg, thresholds):
    """Відсоток для середнього урону: лінійно між відомими точками."""
    pts = [(0.0, 0.0)]
    for p in sorted(thresholds):
        if thresholds[p] > pts[-1][0]:
            pts.append((float(thresholds[p]), float(p)))
    for (d0, p0), (d1, p1) in zip(pts, pts[1:]):
        if dmg <= d1:
            return p0 + (p1 - p0) * (dmg - d0) / (d1 - d0)
    return pts[-1][1]


def build(percent, avg, dmg, thresholds, estimated):
    """Усе, що показує панель."""
    new_avg = project(avg, dmg)
    out = {'dmg': dmg, 'avg': avg, 'new_avg': new_avg, 'estimated': estimated,
           'percent': None, 'delta': None, 'mark': None, 'mark_avg': None, 'mark_need': None}
    if thresholds:
        # Від офіційного відсотка відкладаємо лише зміну, щоб не накопичувати похибку кривої.
        delta = percent_at(new_avg, thresholds) - percent_at(avg, thresholds)
        out['percent'] = min(100.0, max(0.0, percent + delta))
        out['delta'] = delta
        for mark in MARKS:
            if percent < mark:
                out['mark'] = mark
                out['mark_avg'] = thresholds[mark]
                out['mark_need'] = needed_for(avg, thresholds[mark])
                break
    return out


def _num(v):
    return u'{:,}'.format(int(round(v))).replace(u',', u' ')


def render(m, size=16):
    """Модель -> HTML для текстового поля Flash."""
    green, red, white, grey = '#7CD44C', '#FF6A4D', '#FFFFFF', '#C8C8B8'

    def f(text, color, s=size):
        return u"<font size='%d' color='%s'>%s</font>" % (s, color, text)

    lines = []
    if m['percent'] is not None:
        tilde = u'~' if m['estimated'] else u''
        lines.append(f(u'<b>%s%.2f%%</b>' % (tilde, m['percent']), white, size + 6) +
                     f(u'  %+.2f' % m['delta'], green if m['delta'] >= 0 else red))
    up = m['dmg'] >= m['avg']
    lines.append(f(_num(m['dmg']), green if up else white) +
                 f(u' / %s' % _num(m['avg']), grey))
    if m['mark']:
        tilde = u'~' if m['estimated'] else u''
        # Показуємо лише тоді, коли це реально набити за один бій.
        if m['mark_need'] <= 2.5 * m['mark_avg']:
            done = m['dmg'] >= m['mark_need']
            lines.append(f(u'Відмітка за цей бій: %s%s' % (tilde, _num(m['mark_need'])),
                           green if done else white))
    return u'<br>'.join(lines)
