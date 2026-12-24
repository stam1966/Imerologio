"""Σύνδεση με την ιστοσελίδα (πρόσθετο WordPress «Ημερολόγιο Σχολείου»).

Η εφαρμογή βρίσκει μόνη της τι άλλαξε, ο χρήστης το ελέγχει και μόνο τότε στέλνεται. Στέλνονται
αποκλειστικά τα δημόσια στοιχεία των δράσεων που επιτρέπεται να εμφανίζονται στην ιστοσελίδα.
Μόνο βασική βιβλιοθήκη της Python."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime

import core

FIELDS = (('date', 'Ημερομηνία'), ('start', 'Ώρα έναρξης'), ('end', 'Ώρα λήξης'), ('title', 'Τίτλος'), ('text', 'Περιγραφή'),
          ('group', 'Τάξη / τμήμα'), ('place', 'Τοποθεσία'), ('category', 'Κατηγορία'), ('status', 'Κατάσταση'))
LIMITS = {'title': 300, 'text': 3000, 'group': 200, 'place': 200, 'category': 120}
MAX_REPLY = 8_000_000
_seen: dict = {}  # ό,τι είδε ο χρήστης στον τελευταίο έλεγχο: {'rev', 'digest', 'site', 'meta'}


# ------------------------------------------------------------------ σύνδεση
def parse_code(code: str) -> tuple[str, str]:
    """Κωδικός σύνδεσης από το WordPress: <διεύθυνση>#<κλειδί>."""
    code = re.sub(r'\s+', '', code or '')
    url, sep, key = code.partition('#')
    u = urllib.parse.urlparse(url)
    local = u.hostname in ('localhost', '127.0.0.1')
    if not sep or not u.hostname or not re.fullmatch(r'[A-Za-z0-9]{32,80}', key) or 'imerologio' not in urllib.parse.unquote(url):
        raise ValueError('Ο κωδικός σύνδεσης δεν είναι σωστός. Αντιγράψτε τον ολόκληρο από το WordPress → Ημερολόγιο.')
    if u.scheme != 'https' and not (local and u.scheme == 'http'):
        raise ValueError('Η ιστοσελίδα πρέπει να έχει ασφαλή διεύθυνση (https).')
    return url, key


def connected(db: core.Database) -> bool:
    return bool(db.get_setting('site_url') and db.get_setting('site_key'))


def connect(db: core.Database, code: str) -> dict:
    url, key = parse_code(code)
    got = _request(url, key)  # δοκιμή πριν αποθηκευτεί οτιδήποτε
    db.set_setting('site_url', url)
    db.set_setting('site_key', key)
    _remember(db, got['events'], got['meta'], got.get('updated') or '')
    return status(db)


def disconnect(db: core.Database) -> dict:
    for k in ('site_url', 'site_key', 'site_last', 'site_meta', 'site_time', 'site_held'):
        db.set_setting(k, '')
    _seen.clear()
    return status(db)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # το κλειδί δεν ακολουθεί ανακατευθύνσεις
        return None


def _request(url: str, key: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload, ensure_ascii=True).encode('ascii') if payload is not None else None
    if data is None:
        url += ('&' if '?' in url else '?') + 't=' + datetime.now().strftime('%Y%m%d%H%M%S%f')
    req = urllib.request.Request(url, data=data, method='POST' if data is not None else 'GET', headers={
        'X-Imerologio-Key': key, 'Accept': 'application/json', 'User-Agent': 'Programma-Draseon/' + core.VERSION,
        **({'Content-Type': 'application/json'} if data is not None else {})})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=25) as r:
            body = r.read(MAX_REPLY + 1)
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            raise ValueError('Η ιστοσελίδα δεν δέχτηκε τον κωδικό σύνδεσης. Φτιάξτε νέο στο WordPress → Ημερολόγιο.')
        if ex.code == 409:
            raise ValueError('Η ιστοσελίδα άλλαξε στο μεταξύ (ίσως από άλλον υπολογιστή). Κάντε ξανά τον έλεγχο.')
        if ex.code == 404:
            raise ValueError('Δεν βρέθηκε το πρόσθετο «Ημερολόγιο Σχολείου» στην ιστοσελίδα. Είναι ενεργό;')
        if 300 <= ex.code < 400:
            raise ValueError('Η διεύθυνση της ιστοσελίδας άλλαξε. Αντιγράψτε νέο κωδικό σύνδεσης από το WordPress.')
        raise ValueError(f'Η ιστοσελίδα απάντησε με σφάλμα {ex.code}. Δοκιμάστε ξανά σε λίγο.')
    except OSError:
        raise ValueError('Δεν έγινε σύνδεση με την ιστοσελίδα. Ελέγξτε το Internet· οι αλλαγές σας μένουν εδώ και στέλνονται μετά.')
    try:
        out = json.loads(body.decode('utf-8'))
        events = {str(int(e['id'])): _known(e) for e in out['events']}
        return {'rev': str(out['rev']), 'events': events, 'meta': out.get('meta') or {}, 'updated': str(out.get('updated') or '')}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError('Η ιστοσελίδα έστειλε απάντηση που δεν αναγνωρίζεται. Ενημερώστε το πρόσθετο «Ημερολόγιο Σχολείου».')


def _known(e: dict) -> dict:
    return {k: str(e.get(k) or '') for k, _ in FIELDS}


# ------------------------------------------------------------------ τι πρέπει να δείχνει η ιστοσελίδα
def _year_start(today: date | None = None) -> str:
    return core.school_year_bounds(core.school_year_of(today or date.today()))[0].isoformat()


def _event(r: dict) -> dict:
    e = {'date': r['action_date'], 'start': r['start_time'], 'end': r['end_time'], 'title': r['title'], 'text': r['description'],
         'group': r['class_group'], 'place': r['location'], 'category': r['category'], 'status': r['status']}
    for k, n in LIMITS.items():
        e[k] = e[k].replace('\r\n', '\n').replace('\r', '\n').strip()[:n].strip()
    return e


def desired(db: core.Database, on_site) -> dict:
    """Οι δράσεις από το τρέχον σχολικό έτος και μετά που επιτρέπεται να φαίνονται στην ιστοσελίδα.
    Μια ακυρωμένη δράση μένει (με ένδειξη) μόνο αν οι γονείς την έχουν ήδη δει."""
    if not db.get_bool('enable_website_export', True):
        return {}
    cfg = db.category_config()
    return {str(r['id']): _event(r) for r in db.list_actions({'date_from': _year_start()})
            if core.row_allows(r, 'website', cfg) and not r['internal'] and (r['status'] != 'Ακυρώθηκε' or str(r['id']) in on_site)}


def _meta(db: core.Database) -> dict:
    cfg = db.category_config()
    return {'school': db.school_name(), 'categories': [
        {'name': c, 'color': (cfg.get(c) or {}).get('color') or core.CATEGORY_DEFAULT_COLORS.get(c, '#5B6B7A')}
        for c in db.categories() if core.category_allows(c, 'website', cfg) and not core.is_internal(c, cfg)]}


def _recent(events: dict) -> dict:
    """Οι δράσεις προηγούμενων σχολικών ετών αφαιρούνται σιωπηλά με την επόμενη δημοσίευση."""
    start = _year_start()
    return {k: e for k, e in events.items() if e['date'] >= start}


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True).encode()).hexdigest()


def diff(want: dict, have: dict) -> list[dict]:
    out = []
    for i, e in want.items():
        old = have.get(i)
        if old is None:
            out.append({'id': int(i), 'kind': 'new', 'event': e, 'fields': []})
        elif old != e:
            out.append({'id': int(i), 'kind': 'changed', 'event': e,
                        'fields': [{'name': n, 'old': old[k], 'new': e[k]} for k, n in FIELDS if old[k] != e[k]]})
    out += [{'id': int(i), 'kind': 'removed', 'event': e, 'fields': []} for i, e in have.items() if i not in want]
    return sorted(out, key=lambda x: (x['event']['date'], x['event']['start'], x['id']))


def warnings(e: dict) -> list[str]:
    out = []
    if re.match(r'\s*ενδεικτικ', core.fold(e['text'])):
        out.append('Η περιγραφή γράφει «Ενδεικτική…»: μοιάζει με πρότυπο κείμενο.')
    if '(αντίγραφο)' in e['title']:
        out.append('Ο τίτλος γράφει «(αντίγραφο)».')
    if '[' in e['title'] + e['text'] and ']' in e['title'] + e['text']:
        out.append('Υπάρχει κενό [ … ] που δεν συμπληρώθηκε.')
    return out


# ------------------------------------------------------------------ κατάσταση (χωρίς Internet)
def _load(db: core.Database, key: str) -> dict:
    try:
        v = json.loads(db.get_setting(key, '') or '{}')
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def _remember(db: core.Database, events: dict, meta: dict, when: str) -> None:
    db.set_setting('site_last', json.dumps(events, ensure_ascii=False))
    db.set_setting('site_meta', json.dumps(meta, ensure_ascii=False))
    db.set_setting('site_time', when)


def status(db: core.Database) -> dict:
    """Τι περιμένει έλεγχο, σε σχέση με ό,τι ξέρουμε ότι έχει η ιστοσελίδα. Το κλειδί δεν φεύγει ποτέ προς την οθόνη."""
    if not connected(db):
        return {'connected': False, 'pending': 0, 'items': {}}
    last = _recent(_load(db, 'site_last'))
    changes = diff(desired(db, last), last)
    meta = _meta(db) != _load(db, 'site_meta')
    return {'connected': True, 'host': urllib.parse.urlparse(db.get_setting('site_url')).hostname, 'updated': db.get_setting('site_time'),
            'published': len(last), 'pending': len(changes) + (1 if meta else 0), 'items': {str(c['id']): c['kind'] for c in changes}}


# ------------------------------------------------------------------ έλεγχος και δημοσίευση
def _need(db: core.Database) -> tuple[str, str]:
    if not connected(db):
        raise ValueError('Δεν έχει οριστεί σύνδεση με την ιστοσελίδα (Ρυθμίσεις → Ιστοσελίδα).')
    return db.get_setting('site_url'), db.get_setting('site_key')


def preview(db: core.Database) -> dict:
    """Συγκρίνει με ό,τι δείχνει ΤΩΡΑ η ιστοσελίδα (όχι με ό,τι θυμάται αυτός ο υπολογιστής)."""
    got = _request(*_need(db))
    _remember(db, got['events'], got['meta'], got['updated'])
    have = _recent(got['events'])
    want = desired(db, have)
    changes = diff(want, have)
    held = _load(db, 'site_held')
    for c in changes:
        c['held'] = str(c['id']) in held  # έμεινε εκτός την προηγούμενη φορά: δεν προεπιλέγεται
        c['warnings'] = warnings(c['event']) if c['kind'] != 'removed' else []
    meta = _meta(db)
    _seen.clear()
    _seen.update(rev=got['rev'], site=have, digest=_digest([want, meta]))
    removed = sum(1 for c in changes if c['kind'] == 'removed')
    return {'items': changes, 'meta': meta != got['meta'], 'digest': _seen['digest'], 'on_site': len(have),
            'many_removed': removed >= 5 and removed * 3 >= len(have)}


def publish(db: core.Database, digest: str, skip=()) -> dict:
    """Στέλνει μόνο ό,τι ελέγχθηκε. Όσα αφήσει ο χρήστης εκτός μένουν στην ιστοσελίδα όπως είναι."""
    url, key = _need(db)
    if not _seen or digest != _seen.get('digest'):
        raise ValueError('Κάντε πρώτα τον έλεγχο των αλλαγών.')
    have, meta = _seen['site'], _meta(db)
    want = desired(db, have)
    if _digest([want, meta]) != digest:
        raise ValueError('Οι δράσεις άλλαξαν μετά τον έλεγχο. Κάντε ξανά τον έλεγχο.')
    skip = {str(int(i)) for i in skip or ()}
    final = {i: e for i, e in want.items() if i not in skip}
    final.update({i: have[i] for i in skip if i in have})
    sent = [c for c in diff(want, have) if str(c['id']) not in skip]
    got = _request(url, key, {'base': _seen['rev'], 'meta': meta, 'events': [{'id': int(i), **e} for i, e in final.items()]})
    if got['events'] != final:
        raise ValueError('Η ιστοσελίδα δεν αποθήκευσε σωστά όλες τις δράσεις. Κάντε ξανά τον έλεγχο.')
    _seen.clear()
    _remember(db, got['events'], got['meta'], got['updated'])
    waiting = {str(c['id']) for c in diff(want, have)}
    db.set_setting('site_held', json.dumps({i: 1 for i in skip if i in waiting}))
    on = [int(i) for i in final]
    if on:
        db.bulk_update(on, web_flag='Δημοσιεύτηκε')
    off = [r['id'] for r in db.list_actions({'web': 'Δημοσιεύτηκε', 'date_from': _year_start()}) if r['id'] not in set(on)]
    if off:
        db.bulk_update(off, web_flag='Δεν δημοσιεύτηκε')
    return {'sent': len(sent), 'on_site': len(final), 'site': status(db)}
