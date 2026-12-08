"""Per-account preferences and supported translations for the preserved client."""
import json
from pathlib import Path

from flask import abort, g, request

import database
from accounts import valid_csrf

DEFAULTS = {'music': False, 'effects': True, 'volume': 65, 'weather': False,
            'dayNight': False, 'snow': False, 'quality': 'high', 'language': 'es'}
TRANSLATIONS = json.loads((Path(__file__).parent / 'config' / 'locales' / 'es.json').read_text())


def preferences_for(user_id, lock=False):
    conn = database.request_connection()
    if lock and not database.postgres() and not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    suffix = ' FOR UPDATE' if lock and database.postgres() else ''
    row = database.execute(conn, 'SELECT preferences,visual_revision FROM accounts WHERE user_id=%s' + suffix, (user_id,)).fetchone()
    result = dict(DEFAULTS)
    if row:
        result.update(json.loads(row[0]))
        if not row[1]:
            # Retire the old dense rain/snow overlays even for existing accounts.
            result.update(weather=False, dayNight=False, snow=False)
    return result


def localized_config(config, language):
    # Some upstream patches append an array of strings as a single array item.
    # The client expects a flat collection of records, in override order.
    def records(values):
        for value in values:
            if isinstance(value, list):
                yield from records(value)
            else:
                yield value
    result = dict(config)
    is_es = str(language or '').lower().startswith('es')
    result['localization_strings'] = [dict(item, text=TRANSLATIONS.get(str(item['id']), item['text'])
                                         if is_es else item['text'])
                                      for item in records(config['localization_strings'])]
    if is_es and isinstance(result.get('categories'), dict):
        cat_es = {
            'Village': 'Aldea', 'Houses': 'Casas', 'Resources': 'Recursos',
            'Miscellaneous': 'Varios', 'Investigation': 'Investigación',
            'Defense': 'Defensa', 'Turrets': 'Torretas', 'Walls': 'Murallas',
            'Castles': 'Castillos', 'Refuges': 'Refugios', 'Army': 'Ejército',
            'Infantry': 'Infantería', 'Archers': 'Arqueros', 'Cavalry': 'Caballería',
            'Siege weapons': 'Armas de asedio', 'Specials': 'Especiales',
            'Decorations': 'Decoraciones', 'Trees': 'Árboles', 'Flowers': 'Flores',
            'Flags': 'Banderas', 'Statues': 'Estatuas', 'Others': 'Otros',
            'Wonders': 'Maravillas', 'New': 'Nuevo',
            'Limited Edition': 'Edición Limitada', 'All': 'Todo',
        }
        cats = {}
        for cid, cval in result['categories'].items():
            c_copy = dict(cval)
            if c_copy.get('name') in cat_es:
                c_copy['name'] = cat_es[c_copy['name']]
            if isinstance(c_copy.get('sub'), list):
                c_copy['sub'] = [dict(s, name=cat_es.get(s.get('name'), s.get('name'))) for s in c_copy['sub']]
            cats[cid] = c_copy
        result['categories'] = cats
    return result


def setup(app):
    @app.route('/api/preferences', methods=['GET', 'POST'])
    def game_preferences():
        account = g.get('current_account')
        if not account:
            return {'error': 'authentication_required'}, 401
        saved = preferences_for(account['user_id'], lock=request.method == 'POST')
        if request.method == 'POST':
            if not valid_csrf():
                abort(400)
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or any(key not in DEFAULTS for key in data):
                abort(400)
            for key, value in data.items():
                if key in ('music', 'effects', 'weather', 'dayNight', 'snow'):
                    if type(value) is not bool:
                        abort(400)
                elif key == 'volume':
                    if type(value) is not int or not 0 <= value <= 100:
                        abort(400)
                elif key == 'quality' and value not in ('low', 'medium', 'high', 'best'):
                    abort(400)
                elif key == 'language' and value not in ('es', 'en'):
                    abort(400)
            saved.update(data)
            database.execute(database.request_connection(), 'UPDATE accounts SET preferences=%s,visual_revision=1 WHERE user_id=%s',
                             (json.dumps(saved), account['user_id']))
        return {'preferences': saved}
