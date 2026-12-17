# -*- coding: utf-8 -*-
"""Імітація клієнта: ангар -> бій -> ангар. Запуск: python2.7 tests/test_mod.py"""
import json, os, sys, tempfile, time, types, zipfile
here = os.path.dirname(os.path.abspath(__file__))
import glob; wotmod, = glob.glob(os.path.join(here, '..', 'ua.moe_battle_*.wotmod'))
tmp = tempfile.mkdtemp(); zipfile.ZipFile(wotmod).extractall(tmp)   # тестуємо саме зібраний пакет
os.chdir(tmp)
sys.path.insert(0, os.path.join(tmp, 'res/scripts/client'))
class O(object):
    def __init__(self, **k): self.__dict__.update(k)
def mod(name, **k):
    m = types.ModuleType(name); m.__dict__.update(k); sys.modules[name] = m; return m
cbs = []; state = O(player=O())
keys = set()
mod('Keys', KEY_LEFTMOUSE='lmb', KEY_LCONTROL='lc', KEY_RCONTROL='rc')
mod('BigWorld', isKeyDown=lambda k: k in keys, callback=lambda t, f: cbs.append(f), player=lambda: state.player)
mod('constants', CURRENT_REALM='EU', ARENA_GUI_TYPE=O(RANDOM=1, EPIC_RANDOM=21))
CD = 12345
urls = []
row = {'20':1000,'40':1600,'55':2100,'65':2400,'75':2750,'85':3180,'95':3900,'100':5600}
TABLE = open(os.path.join(here, 'table_sample.json')).read()
online = [True]
def openUrl(url, timeout):
    if 'githubusercontent' in url:
        return O(isValid=lambda: online[0], hasData=lambda: True, getData=lambda: TABLE)
    urls.append(url)
    return O(isValid=lambda: True, hasData=lambda: True, getData=lambda: json.dumps(
        {'status':'ok','data':{'distribution':{str(CD):row},'updated_at':1}}))
http = mod('helpers.http', openUrl=openUrl)
dossier = O(getTotalStats=lambda: O(getAchievement=lambda r: O(getDamageRating=lambda: 84.2)),
            getRecordValue=lambda b, n: 3145)
items = O(dossiers=O(isSynced=lambda: True), getVehicleDossier=lambda cd: dossier)
eff = {1:0, 2:0, 32:0}; events = []
ctrl = O(getTotalEfficiency=lambda k: eff[k], getLoogedEfficiency=lambda k: events)
shared = O(personalEfficiencyCtrl=ctrl, feedback=O(getCachedEvent=lambda e: None))
insts = {'IItemsCache': O(items=items), 'IBattleSessionProvider': O(shared=shared)}
dep = O(instance=lambda i: insts[i])
mod('helpers', dependency=dep, http=http)
for n in ('dossiers2','dossiers2.ui','skeletons','skeletons.gui','gui.battle_control'): mod(n)
mod('dossiers2.ui.achievements', ACHIEVEMENT_BLOCK=O(TOTAL='total'), MARK_ON_GUN_RECORD='m')
mod('skeletons.gui.shared', IItemsCache='IItemsCache')
mod('skeletons.gui.battle_session', IBattleSessionProvider='IBattleSessionProvider')
mod('CurrentVehicle', g_currentVehicle=O(isPresent=lambda: True, item=O(intCD=CD)))
mod('BattleFeedbackCommon', BATTLE_EVENT_TYPE=O(TRACK_ASSIST=7, RADIO_ASSIST=8))
mod('gui', __path__=[os.path.join(tmp,'res/scripts/client/gui')])
mod('gui.mods', __path__=[os.path.join(tmp,'res/scripts/client/gui/mods')])
mod('gui.battle_control.battle_constants', FEEDBACK_EVENT_ID=O(DAMAGE_LOG_SUMMARY=1),
    PERSONAL_EFFICIENCY_TYPE=O(DAMAGE=1, ASSIST_DAMAGE=2, STUN=32))
ui = {}
class Ev(list):
    def __iadd__(s, f): s.append(f); return s
mod('gui.mods.gambiter', g_guiFlash=O(createComponent=lambda a,t,p: ui.update(p),
                                      updateComponent=lambda a,p: ui.update(p)))
CE = O(UPDATED=Ev())
mod('gui.mods.gambiter.flash', COMPONENT_EVENT=CE, COMPONENT_TYPE=O(LABEL='Label'))
import re
plain = lambda: re.sub('<[^>]+>', '', ui['text'].replace('<br>', '\n')).encode('utf-8')
os.makedirs('mods/configs/moe_battle')
open('mods/configs/moe_battle/config.json','w').write('\xef\xbb\xbf{"application_id": "key"}')  # BOM від Блокнота
import importlib; m = importlib.import_module("gui.mods.mod_moe_battle")
from moe_battle import core
def step(): cbs.pop()()
assert m.baseline[CD] == (84.2, 3145); time.sleep(.2); assert m.thresholds[CD][85] == 3180
assert 'distribution=damage' in urls[0] and len(urls) == 1
desc = O(type=O(compactDescr=CD, level=10))
state.player = O(playerVehicleID=1, arena=O(guiType=1, vehicles={1:{'vehicleType':desc}}))
step(); assert ui['visible']; print '--- start\n' + plain()
eff.update({1:2800, 2:1500})
ev = lambda t,d: O(getBattleEventType=lambda: t, getDamage=lambda: d)
events[:] = [ev(8,900), ev(7,600)]
step(); print '--- 2800 + max(900,600)\n' + plain(); assert '3 700' in plain()
eff[1] = 5000; step(); print '--- 5900\n' + plain(); assert plain().startswith('85.29%')
assert ui['limit'] is False and ui['customBackground']['alpha'] == m.config['background']
before = ui['text']; keys.update(['lmb', 'lc']); eff[1] = 5100; step(); assert ui['text'] == before   # тягнемо: не чіпаємо
keys.discard('lc'); step(); assert ui['text'] != before      # просто стріляємо: оновлюємо
keys.clear(); eff[1] = 5000; step()
m.thresholds.clear(); m.config['application_id'] = ''; step(); print '--- no key, shared table\n' + plain()
assert '~' not in plain() and plain().startswith('85.29%')
path = m.TABLE_FILE % 'eu'; assert os.path.isfile(path)
def again(age):        # як новий запуск гри
    m.table = {}; m.table_next_try = None; os.utime(path, (time.time() - age,) * 2); m.update_table(); time.sleep(.2)
online[0] = False; again(60); assert CD in m.table                       # свіжа копія з диска
again(10 ** 6); assert CD in m.table and m.table_next_try < time.time() + 700   # стара, але мережі нема
online[0] = True; again(10 ** 6); assert time.time() - os.path.getmtime(path) < 60   # оновили
open(path, 'w').write('junk'); online[0] = False; m.table = {}; m.table_next_try = None; m.update_table(); time.sleep(.2)
assert m.table == {}; assert m.seen_errors; m.seen_errors.clear()
step(); print '--- nothing\n' + plain(); assert '~' in plain()
m.baseline.clear(); step(); print '---\n' + plain()
state.player.arena.guiType = 5; step(); assert not ui['visible']
state.player = O(); step(); assert CD in m.baseline
CE.UPDATED[0](m.ALIAS, {'x': 50, 'y': 70}); assert json.load(open(m.CONFIG))['x'] == 50
need = core.needed_for(3145, 3180); assert core.project(3145, need) >= 3180 > core.project(3145, need-1)
assert core.parse_response('{"status":"error","error":{"message":"INVALID_APPLICATION_ID"}}') == (False, {}, 'INVALID_APPLICATION_ID')
assert core.parse_response('junk')[0] is False
e = core.estimate(84.2, 3145); assert e[65] < e[85] < e[95]; assert 3145 < e[85] < 3250
assert core.build(0.0, 0, 0, {}, True)['percent'] is None
assert not m.seen_errors, m.seen_errors
print 'ALL OK'
