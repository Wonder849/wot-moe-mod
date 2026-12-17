# -*- coding: utf-8 -*-
"""MoE Battle: відсоток відмітки й потрібний урон під час бою.

Раз на пів секунди: в ангарі запам'ятовуємо відсоток і середній урон вибраного танка
(у бою гра їх не віддає), у бою рахуємо прогноз і оновлюємо панель.
Способи читання даних клієнта звірені з 14th_ua's MoE Calculator
(https://github.com/drizzer14/moe-calculator).
"""
import codecs
import json
import os
import threading
import time
import traceback

import BigWorld
import Keys
from moe_battle import core

TAG = '[moe_battle]'
ALIAS = 'moe_battle_label'
CONFIG = os.path.join('mods', 'configs', 'moe_battle', 'config.json')
TICK = 0.5
RETRY = 60
TABLE_URL = 'https://raw.githubusercontent.com/Wonder849/wot-moe-mod/main/thresholds_%s.json'
TABLE_FILE = os.path.join('mods', 'configs', 'moe_battle', 'thresholds_%s.json')
TABLE_AGE = 12 * 3600       # свіжішу за це копію не перезавантажуємо
TABLE_RETRY = 600
HOSTS = {'EU': 'eu', 'NA': 'com', 'ASIA': 'asia'}

config = {'application_id': '', 'x': 20, 'y': 260, 'font_size': 16, 'background': 0.01,
          'only_random': True}
baseline = {}      # танк -> (відсоток, середній урон)
thresholds = {}    # танк -> {відсоток: урон}; {} = WG відповів, але даних нема
next_try = {}      # танк -> коли можна питати знову
table = {}         # спільна таблиця з GitHub: танк -> {відсоток: урон}
table_next_try = None
flash = None
last_text = None
shown = False
seen_errors = set()


def log(*args):
    print TAG, ' '.join(str(a) for a in args)


def log_error():
    """Кожну помилку пишемо в game.log один раз, щоб не засмічувати його щотика."""
    text = traceback.format_exc()
    if text not in seen_errors:
        seen_errors.add(text)
        log(text)


# --- налаштування -------------------------------------------------------------

def load_config():
    try:
        if os.path.isfile(CONFIG):
            with codecs.open(CONFIG, 'r', 'utf-8-sig') as fh:
                config.update(json.load(fh))
        else:
            save_config()
    except Exception:
        log_error()


def save_config():
    try:
        folder = os.path.dirname(CONFIG)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with open(CONFIG, 'w') as fh:
            json.dump(config, fh, indent=4, sort_keys=True)
    except Exception:
        log_error()


# --- спільна таблиця порогів ---------------------------------------------------

def update_table():
    """Бере копію з диска, а якщо вона застаріла, завантажує свіжу з GitHub."""
    global table, table_next_try
    import constants
    host = HOSTS.get(constants.CURRENT_REALM)
    now = time.time()
    if not host or (table_next_try is not None and now < table_next_try):
        return
    path = TABLE_FILE % host
    age = now - os.path.getmtime(path) if os.path.isfile(path) else None
    if table_next_try is None and age is not None:
        try:
            with open(path, 'rb') as fh:
                table = core.parse_table(fh.read())
        except Exception:
            log_error()
            age = None
    if age is not None and 0 <= age < TABLE_AGE:
        table_next_try = now + TABLE_AGE - age
        return
    table_next_try = now + TABLE_RETRY
    from helpers import http

    def work():
        global table, table_next_try
        try:
            resp = http.openUrl(TABLE_URL % host, timeout=15.0)
            if resp is None or not resp.isValid() or not resp.hasData():
                log('thresholds table is not available, retry later')
                return
            data = resp.getData()
            table = core.parse_table(data)
            table_next_try = time.time() + TABLE_AGE
            log('thresholds table loaded, tanks:', len(table))
            with open(path, 'wb') as fh:
                fh.write(data)
        except Exception:
            log_error()

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()


# --- пороги з офіційного API ---------------------------------------------------

def request_thresholds(cd):
    import constants
    host = HOSTS.get(constants.CURRENT_REALM)
    app_id = str(config['application_id']).strip()
    if not host or not app_id or cd in thresholds or time.time() < next_try.get(cd, 0):
        return
    next_try[cd] = time.time() + RETRY
    url = ('https://api.worldoftanks.%s/wot/tanks/mastery/?application_id=%s'
           '&distribution=damage&percentile=%s&tank_id=%d') % (
               host, app_id, ','.join(map(str, core.PERCENTILES)), cd)
    from helpers import http

    def work():     # окремий потік: openUrl блокує, а гра не має підвисати
        try:
            resp = http.openUrl(url, timeout=15.0)
            if resp is None or not resp.isValid() or not resp.hasData():
                log('WG API did not answer, retry in', RETRY, 's')
                return
            ok, table, error = core.parse_response(resp.getData())
            if ok:
                thresholds[cd] = table.get(cd, {})
            else:
                log('WG API error:', error)
        except Exception:
            log_error()

    thread = threading.Thread(target=work)
    thread.daemon = True
    thread.start()


# --- ангар ----------------------------------------------------------------------

def read_garage():
    from CurrentVehicle import g_currentVehicle
    from dossiers2.ui.achievements import ACHIEVEMENT_BLOCK, MARK_ON_GUN_RECORD
    from helpers import dependency
    from skeletons.gui.shared import IItemsCache
    if not g_currentVehicle.isPresent():
        return
    cd = g_currentVehicle.item.intCD
    items = dependency.instance(IItemsCache).items
    if not items.dossiers.isSynced():
        return      # до синхронізації гра мовчки віддає нулі
    dossier = items.getVehicleDossier(cd)
    if dossier is None:
        return
    try:
        percent = float(dossier.getTotalStats().getAchievement(MARK_ON_GUN_RECORD).getDamageRating())
        avg = int(dossier.getRecordValue(ACHIEVEMENT_BLOCK.TOTAL, 'movingAvgDamage'))
    except (KeyError, AttributeError):
        percent, avg = 0.0, 0       # на танку ще не грали
    baseline[cd] = (percent, avg)
    request_thresholds(cd)


# --- бій ------------------------------------------------------------------------

def read_damage():
    """(свій урон, засвіт, гуслі, оглушення, засвіт+гуслі разом)"""
    import BattleFeedbackCommon
    from gui.battle_control.battle_constants import FEEDBACK_EVENT_ID, PERSONAL_EFFICIENCY_TYPE as PE
    from helpers import dependency
    from skeletons.gui.battle_session import IBattleSessionProvider
    shared = dependency.instance(IBattleSessionProvider).shared
    ctrl = shared.personalEfficiencyCtrl if shared else None
    if ctrl is None:
        return 0, 0, 0, 0, 0
    total = lambda kind: int(ctrl.getTotalEfficiency(kind) or 0)
    spot = track = 0
    try:
        # Журнал подій миттєвий, але обмежений за довжиною; зведення сервера точне, але
        # приходить із запізненням. Беремо більше з двох.
        types = BattleFeedbackCommon.BATTLE_EVENT_TYPE
        for event in ctrl.getLoogedEfficiency(PE.ASSIST_DAMAGE) or ():   # одрук у самій грі
            if event.getBattleEventType() == types.TRACK_ASSIST:
                track += event.getDamage()
            elif event.getBattleEventType() == types.RADIO_ASSIST:
                spot += event.getDamage()
        summary = shared.feedback.getCachedEvent(FEEDBACK_EVENT_ID.DAMAGE_LOG_SUMMARY)
        if summary is not None:
            prefix = '_BattleSummaryFeedbackEvent__'
            spot = max(spot, int(getattr(summary, prefix + 'radioAssistDamage', 0) or 0))
            track = max(track, int(getattr(summary, prefix + 'trackAssistDamage', 0) or 0))
    except Exception:
        log_error()
    return total(PE.DAMAGE), spot, track, total(PE.STUN), total(PE.ASSIST_DAMAGE)


def mode_allowed(arena):
    if not config['only_random']:
        return True
    from constants import ARENA_GUI_TYPE
    return arena.guiType in [getattr(ARENA_GUI_TYPE, name, None)
                             for name in ('RANDOM', 'EPIC_RANDOM')]


def battle_text(player):
    """Текст панелі або None, якщо показувати нічого."""
    if not mode_allowed(player.arena):
        return None
    info = player.arena.vehicles.get(player.playerVehicleID)
    if not info or not info.get('vehicleType'):
        return None
    vehicle = info['vehicleType'].type
    if vehicle.level < 5:           # відмітки є лише з 5 рівня
        return None
    cd = vehicle.compactDescr
    if cd not in baseline:
        return u"<font size='14' color='#C8C8B8'>MoE: спершу вибери танк в ангарі</font>"
    percent, avg = baseline[cd]
    request_thresholds(cd)
    limits = thresholds.get(cd) or table.get(cd)    # власний ключ, потім спільна таблиця
    estimated = not limits
    if estimated:
        limits = core.estimate(percent, avg)
    damage, spot, track, stun, merged = read_damage()
    dmg = core.combined(damage, spot, track, stun, merged)
    return core.render(core.build(percent, avg, dmg, limits, estimated), int(config['font_size']))


# --- панель ---------------------------------------------------------------------

def create_label():
    global flash
    from gui.mods.gambiter import g_guiFlash
    from gui.mods.gambiter.flash import COMPONENT_EVENT, COMPONENT_TYPE
    flash = g_guiFlash
    flash.createComponent(ALIAS, COMPONENT_TYPE.LABEL, {
        'x': config['x'], 'y': config['y'], 'alignX': 'left', 'alignY': 'top',
        'isHtml': True, 'multiline': True, 'text': u'', 'visible': False,
        # limit вимкнено: GUIFlash рахує межі екрана без масштабу інтерфейсу, тож при масштабі
        # понад 100% панель не пускало вниз і вправо, а натискання кидало її вгору.
        'drag': True, 'border': True, 'limit': False,
        # Суцільна підкладка: без неї мишка чіпляється не за всю площу панелі.
        'customBackground': {'color': 0x000000, 'alpha': float(config['background']),
                             'fill': True, 'border': False, 'thickness': 0,
                             'margin': 6, 'ellipseWidth': 8},
        'shadow': {'distance': 0, 'angle': 0, 'color': 0x000000, 'alpha': 1,
                   'blurX': 4, 'blurY': 4, 'strength': 3, 'quality': 2}})
    COMPONENT_EVENT.UPDATED += on_moved


def on_moved(alias, props):
    if alias == ALIAS and 'x' in props and 'y' in props:
        config['x'], config['y'] = int(props['x']), int(props['y'])
        save_config()


def is_dragging():
    down = BigWorld.isKeyDown
    return down(Keys.KEY_LEFTMOUSE) and (down(Keys.KEY_LCONTROL) or down(Keys.KEY_RCONTROL))


def show(text):
    global last_text, shown
    if shown and is_dragging():
        return      # будь-яке оновлення повертає панель на старе місце посеред перетягування
    if text is None:
        if shown:
            shown = False
            flash.updateComponent(ALIAS, {'visible': False})
    elif text != last_text or not shown:
        last_text, shown = text, True
        flash.updateComponent(ALIAS, {'text': text, 'visible': True})


def tick():
    BigWorld.callback(TICK, tick)
    try:
        player = BigWorld.player()
        if player is None:
            return
        if getattr(player, 'arena', None) is not None:
            show(battle_text(player))
        else:
            show(None)
            update_table()
            read_garage()
    except Exception:
        log_error()


def start():      # не init(): гра сама викликає init() у модів, вийшов би подвійний запуск
    load_config()
    try:
        create_label()
    except ImportError:
        log('GUIFlash not found, install it: https://github.com/CH4MPi/GUIFlash/releases')
        return
    except Exception:
        log_error()
        return
    log('loaded')
    tick()


start()
