"""Κείμενο για το Ημερολόγιο Σχολικής Ζωής από τα στοιχεία μιας δράσης, με φυσική ροή λόγου.

Κανόνας: όπου η σωστή σύνταξη δεν είναι βέβαιη (άγνωστο γένος τόπου, ελεύθερο κείμενο συμμετοχής, ασυνήθιστος
τίτλος), το στοιχείο μπαίνει αυτούσιο με ουδέτερη διατύπωση. Δεν μαντεύεται κλίση."""
from __future__ import annotations

import re

import core

_f = core.fold

# Ουσιαστικά που στέκουν μετά το «Πραγματοποιήθηκε(-αν)»
ONE = set(map(_f, """επίσκεψη εκδρομή περίπατος γιορτή εορτή εκδήλωση ενημέρωση συνάντηση συνεδρίαση παρουσίαση ομιλία διάλεξη παράσταση προβολή
 εργαστήριο τουρνουά αγώνας άσκηση δράση επιμόρφωση σεμινάριο ημερίδα τηλεδιάσκεψη βράβευση έκθεση διαγωνισμός εκκλησιασμός καθαρισμός
 δενδροφύτευση δεντροφύτευση παρέλαση αφιέρωμα συναυλία μπαζάρ παζάρι εορτασμός πάρτι ξενάγηση επίδοση συλλογή συγκέντρωση συζήτηση περιήγηση
 πεζοπορία ποδηλατοδρομία εκπαίδευση διημερίδα εκστρατεία αιμοδοσία τελετή κατασκευή ανάγνωση έλεγχος εμβολιασμός φωτογράφιση""".split()))
MANY = set(map(_f, """επισκέψεις εκδρομές γιορτές εορτές εκδηλώσεις συναντήσεις παρουσιάσεις ομιλίες παραστάσεις προβολές εργαστήρια αγώνες
 ασκήσεις δράσεις εξετάσεις δραστηριότητες συνεδριάσεις βραβεύσεις εγγραφές""".split()))
ADJ = re.compile(r'(?:η|α|οσ|ο|εσ|οι)$')

# Τόποι: πεζό αρχικό μόνο στα κοινά ουσιαστικά
COMMON = set(map(_f, """αίθουσα αυλή προαύλιο γυμναστήριο βιβλιοθήκη εργαστήριο σχολείο τάξη σκηνή γήπεδο γραφείο υπόγειο πλατεία τραπεζαρία
 αμφιθέατρο στάδιο κολυμβητήριο πάρκο άλσος""".split()))
MASC = {_f(k): v for k, v in {'χώρος': 'χώρο', 'ναός': 'ναό', 'κήπος': 'κήπο', 'σταθμός': 'σταθμό', 'λόφος': 'λόφο', 'διάδρομος': 'διάδρομο'}.items()}
PLURAL_A = set(map(_f, 'γραφεία σχολεία μουσεία θέατρα γήπεδα εργαστήρια γυμναστήρια καταστήματα εκπαιδευτήρια στάδια'.split()))

DAY = re.compile(r'^(?:\S+ ){0,2}(?:ημερα|εβδομαδα|μηνασ|επετειοσ)\b')
INVITE = re.compile(r'σασ περιμενουμε|σασ προσκαλουμε|σασ καλουμε|ειστε ολοι ευπροσδεκτοι')
HINT = re.compile(r'^(?:προθεσμια|προτεινεται|εκπαιδευτικο/διοικητικο οροσημο)\b')
CLASS = re.compile(r"^(ΣΤ|[ΑΒΓΔΕ])\s*[΄'’´`ʹ΄]?\s*([1-9])?$")
LATIN = str.maketrans('ABEΣT', 'ΑΒΕΣΤ')


NU = re.compile(r'^(?:[αεηιουω]|κ|π|τ|ξ|ψ|γκ|μπ|ντ)')  # τελικό ν: «την Παγκόσμια» αλλά «τη Διεθνή»


def _lower(s: str) -> str:
    return s if len(s) > 1 and s[1].isupper() else s[:1].lower() + s[1:]


def _upper(s: str) -> str:
    return s[:1].upper() + s[1:]


def _end(s: str) -> str:
    s = s.strip().rstrip(',·:-–')
    return s if not s or s[-1] in '.!;…' or s[-2:] in ('.»', '!»') else s + '.'


def _sentences(text: str) -> list[str]:
    """Γραμμές → συνεχές κείμενο· χωρίς προσκλήσεις προς γονείς και υποδείξεις του Οδηγού, που δεν ανήκουν σε καταγραφή."""
    out = []
    for line in core.without_indicative(text).splitlines():
        line = re.sub(r'^\s*[-•*]\s+', '', line).strip()
        parts = []
        for s in re.split(r'(?<=[.!;…])\s+(?=[«"(]?[Α-ΩΆ-Ώ0-9])', line):
            if parts and re.search(r'(?:^|[\s.(])[^\s.]{1,2}\.$', parts[-1]):  # «τον κ. Παπαδόπουλο», «Δ.Σ. του»
                parts[-1] += ' ' + s
            else:
                parts.append(s)
        for s in parts:
            f = _f(s)
            if s.strip() and not INVITE.search(f) and not HINT.search(f):
                out.append(_end(s))
    return out


def _nominal(s: str) -> str:
    """«Σχολική γιορτή …» → «Πραγματοποιήθηκε σχολική γιορτή …», αλλιώς κενό."""
    if ':' in s:
        return ''
    words = s.split()
    for i, w in enumerate(words[:3]):
        k = _f(w).strip('.,«»"()')
        if k in ONE or k in MANY:
            return ('Πραγματοποιήθηκαν ' if k in MANY else 'Πραγματοποιήθηκε ') + _lower(s)
        if not ADJ.search(k):
            return ''
    return ''


def _day(title: str) -> str:
    """Τίτλος ημέρας ή επετείου σε αιτιατική: «Παγκόσμια Ημέρα Νερού» → «την Παγκόσμια Ημέρα Νερού»."""
    parts = []
    for p in re.split(r'\s+[-–]\s+', title.strip().rstrip('.')):
        k = _f(p)
        if k in ('τριων ιεραρχων', 'των τριων ιεραρχων', 'τρεισ ιεραρχεσ'):
            parts.append('την εορτή των Τριών Ιεραρχών')
        elif k.startswith('επετειοσ πολυτεχνειου') or k in ('πολυτεχνειο', '17η νοεμβριου'):
            parts.append('την επέτειο του Πολυτεχνείου')
        elif re.match(r'^\d+η [α-ω]+ου$', k):
            parts.append('την ' + p)
        elif DAY.match(k) and not re.search(r'\bμηνασ\b', k):
            p = re.sub(r'\bΔιεθνής\b', 'Διεθνή', re.sub(r'πέτειος\b', 'πέτειο', p))
            parts.append(('την ' if NU.match(k) else 'τη ') + re.sub(r'(πέτειο) (\d+ης)\b', r'\1 της \2', p))
        else:
            return ''
    return ' και '.join(parts)


def _who(text: str) -> str:
    t = re.sub(r'\s+', ' ', text.strip().rstrip('.'))
    k = _f(t)
    if not t:
        return ''
    if k in ('ολεσ', 'ολεσ οι ταξεισ', 'ολο το σχολειο', 'το σχολειο', 'ολοι', 'ολα τα τμηματα', 'ολοι οι μαθητεσ', 'α-στ', "α΄-στ΄", 'α΄ - στ΄', 'α΄ εωσ στ΄'):
        return {'ολα τα τμηματα': 'Συμμετείχαν όλα τα τμήματα.', 'ολοι οι μαθητεσ': 'Συμμετείχαν όλοι οι μαθητές και όλες οι μαθήτριες.'}.get(k, 'Συμμετείχαν όλες οι τάξεις.')
    bare = re.sub(r'(?i)\b(?:η|οι|το|τα|τάξη|τάξεις|τμήμα|τμήματα)\b', ' ', t)
    classes, groups = [], []
    for x in re.split(r'\s*(?:,|&|\+|\bκαι\b)\s*', bare.strip()):
        m = CLASS.match(x.strip().upper().translate(LATIN))
        if not m:
            return _end('Συμμετείχαν: ' + t)
        (groups if m[2] else classes).append(m[1] + (m[2] or '΄'))
    join = lambda a: a[0] if len(a) == 1 else ', '.join(a[:-1]) + ' και ' + a[-1]
    out = ([f'οι τάξεις {join(classes)}'] if len(classes) > 1 else [f'οι μαθητές και οι μαθήτριες της {classes[0]} τάξης'] if classes else [])
    out += ([f'τα τμήματα {join(groups)}'] if len(groups) > 1 else [f'οι μαθητές και οι μαθήτριες του τμήματος {groups[0]}'] if groups else [])
    if len(classes) == 1 and len(groups) == 1:
        out = [f'οι μαθητές και οι μαθήτριες της {classes[0]} τάξης και του τμήματος {groups[0]}']
    return 'Συμμετείχαν ' + ' και '.join(out) + '.'


def _where(text: str) -> str:
    t = re.sub(r'\s+', ' ', text.strip().rstrip('.'))
    if not t:
        return ''
    word = t.split()[0]
    k, rest = _f(word), t[len(word):]
    if re.match(r'^(?:στο|στον|στη|στην|στισ|στα|στουσ|σε|εξω|εντοσ|εκτοσ|διαδικτυακα|εξ)$', k):
        return _lower(t)
    if k in MASC:
        return 'στον ' + MASC[k] + rest
    if k == 'ιεροσ' and _f(rest).strip().startswith('ναοσ'):
        return 'στον Ιερό Ναό' + rest[5:]
    if k in COMMON:
        word = _lower(word)
    if (len(word) > 1 and word.isupper()) or '.' in word or k in ('ο', 'η', 'το', 'οι', 'τα'):
        return ''
    if re.match(r'^\d+ο$', k):
        return 'στο ' + word + rest
    if re.match(r'^\d+η$', k):
        return 'στην ' + word + rest
    if not re.match(r'^[α-ω]+$', k):
        return ''
    if k.endswith('μα') or k in PLURAL_A:
        return ('στα ' if k in PLURAL_A else 'στο ') + word + rest
    if k[-1] in 'οι' and not k.endswith('οι') or k in ('αλσοσ', 'δασοσ'):
        return 'στο ' + word + rest
    if k.endswith('εσ'):
        return 'στις ' + word + rest
    if k[-1] in 'ηα':
        return ('στην ' if NU.match(k) else 'στη ') + word + rest
    return ''


def _when(start: str, end: str) -> str:
    the = lambda h: 'τη ' if h[:2] == '01' else 'τις '
    if not start:
        return ''
    return f'από {the(start)}{start} έως {the(end)}{end}' if end and end > start else f'σ{the(start)}{start}'


def _has(text: str, words: str) -> bool:
    """Λέει ήδη το κείμενο τα ίδια; (σύγκριση στα πρώτα γράμματα, ώστε να μη μετρά η κλίση)"""
    body = _f(text)
    keys = [w[:5] for w in re.findall(r'\w+', _f(words)) if len(w) > 3]
    return bool(keys) and all(k in body for k in keys)


def _special(title: str, desc: str, year: str):
    """Ορόσημα του Οδηγού: (πρόταση, κρατιέται η περιγραφή;)."""
    k = _f(title)
    stock = any(_f(g['description']) == _f(core.without_indicative(desc).strip()) for g in core.DAY_GUIDE_ITEMS)
    ie = ', στο πλαίσιο της Εσωτερικής Αξιολόγησης.'
    m = re.match(r'^ληξη ([123α-γ])(?:ου|΄|\')? τριμηνου$', k)
    s = {'εναρξη σχολικου ετουσ': f'Πραγματοποιήθηκε η έναρξη του σχολικού έτους {year}.',
         'αγιασμοσ - εναρξη διδακτικου ετουσ': f'Τελέστηκε ο Αγιασμός και πραγματοποιήθηκε η έναρξη του διδακτικού έτους {year}.',
         'αγιασμοσ': 'Τελέστηκε ο Αγιασμός.',
         'συλλογικοσ προγραμματισμοσ - εσωτερικη αξιολογηση': 'Ολοκληρώθηκε ο συλλογικός προγραμματισμός της σχολικής μονάδας' + ie,
         'σχεδιασμοσ δρασησ - εσωτερικη αξιολογηση': 'Υποβλήθηκαν τα σχέδια δράσης της σχολικής μονάδας' + ie,
         'υλοποιηση και αποτιμηση δρασησ - εσωτερικη αξιολογηση': 'Υποβλήθηκαν τα κείμενα για την υλοποίηση και την αποτίμηση των σχεδίων δράσης' + ie,
         'ετησια εκθεση αξιολογησησ σχολικησ μοναδασ': 'Υποβλήθηκε η ετήσια έκθεση αξιολόγησης της σχολικής μονάδας.',
         }.get(k) or (f"Ολοκληρώθηκε το {dict(zip('123αβγ', 'ΑΒΓΑΒΓ'))[m[1]]}΄ τρίμηνο." if m else '')
    return s, not stock


def text(r) -> str:
    """Η καταγραφή για μια δράση, π.χ.
    «Πραγματοποιήθηκε δράση για τη σημασία του νερού, με αφορμή την Παγκόσμια Ημέρα Νερού. Συμμετείχαν οι τάξεις Ε΄ και ΣΤ΄.»"""
    get = lambda k: re.sub(r'[ \t]+', ' ', str(r[k] or '')).strip()
    title, desc = get('title').rstrip('.').strip(), get('description')
    # Δύο έτοιμα κείμενα του Οδηγού δίνουν επιλογές («γιορτή ή δράση»)· μια καταγραφή λέει ένα πράγμα.
    desc = re.sub(r'γιορτή ή δράση ιστορικής μνήμης', 'εκδήλωση ιστορικής μνήμης', desc)
    desc = re.sub(r'φιλαναγνωσίας, δημιουργικής γραφής ή παρουσίασης παιδικού βιβλίου', 'φιλαναγνωσίας για το παιδικό βιβλίο', desc)
    body = _sentences(desc)
    where, when = _where(get('location')), _when(get('start_time'), get('end_time'))
    lead, keep = _special(title, desc, core.school_year_for_iso_date(r['action_date']))
    joined = False
    if lead:
        body = body if keep else []
    else:
        day = _day(title)
        from_title = '' if day else _nominal(title)
        first = _nominal(body[0]) if body else ''
        if from_title:
            lead = from_title
        elif first:
            tail = '' if _has(first, title) else f', με αφορμή {day}' if day else f', με τίτλο «{title}»' if title else ''
            lead, body = first.rstrip('.') + tail, body[1:]
        elif day:
            lead = 'Πραγματοποιήθηκε δράση με αφορμή ' + day
        elif re.match(r'^συμμετοχη (?:σε|στ\w+) ', _f(title)):
            lead = 'Το σχολείο μας συμμετείχε ' + title.split(' ', 1)[1]
        elif re.match(r'^(?:εναρξη|ληξη|αναληψη|επιδοση|παραδοση|παραλαβη) ', _f(title)):
            lead = title
        else:
            lead = f'Πραγματοποιήθηκε η δράση «{title.strip("«»")}»' if title else 'Πραγματοποιήθηκε δράση'
        joined = ',' not in lead
    place = '' if _has(title, get('location')) else where
    odd = '' if where or not get('location') or _has(title, get('location')) else get('location').rstrip('.')
    extra = ', '.join(x for x in (place, when) if x)
    out = []
    if extra and joined:
        sep = ', ' if not place or re.search(r' (?:στ(?:ο|ον|η|ην|ις|α|ους)|σε) ', lead) else ' '
        out.append(_end(lead + sep + extra))
    else:
        out.append(_end(lead))
        if extra:
            out.append(_end('Η δράση έγινε ' + extra))
    if odd:
        out.append(_end('Τόπος: ' + odd))
    who = _who(get('class_group'))
    out.append(who.replace('Συμμετείχαν', 'Πήραν μέρος', 1) if 'συμμετείχε' in lead else who)
    return ' '.join(_upper(x) for x in out + body if x)


def before(r) -> str:
    """Η διατύπωση έως την 2.8.0. Χρειάζεται μόνο για να αναγνωρίζονται οι παλιές καταγραφές που δεν άλλαξε ο χρήστης."""
    get = lambda k: str(r[k] or '').strip()
    s = 'Πραγματοποιήθηκε σχολική δράση' + (f" με τίτλο «{get('title')}»" if get('title') else '')
    d = [f"με συμμετοχή: {get('class_group')}"] if get('class_group') else []
    d += [f"στον χώρο: {get('location')}"] if get('location') else []
    d += ['ώρα: ' + get('start_time') + (f" - {get('end_time')}" if get('end_time') else '')] if get('start_time') else []
    return s + (', ' + ', '.join(d) if d else '') + '.' + (' ' + get('description') if get('description') else '')


def same(a: str, b: str) -> bool:
    key = lambda s: re.sub(r'\s+', ' ', _f(s).replace('ενδεικτικη ', '')).strip()
    return key(a) == key(b)
