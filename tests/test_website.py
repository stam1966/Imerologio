"""Έλεγχοι σύνδεσης με την ιστοσελίδα, με μια μικρή απομίμηση του πρόσθετου WordPress."""
import json, sys, tempfile, threading, unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, website

KEY = 'k' * 48


class Fake(BaseHTTPRequestHandler):
    data = {'rev': '0', 'updated': '', 'events': [], 'meta': {}}
    posts, mode = [], 'ok'

    def log_message(self, *a):
        pass

    def reply(self, code, body=None, headers=()):
        raw = json.dumps(body or {}).encode()
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

    def do_GET(self):
        if Fake.mode == 'redirect':
            return self.reply(302, headers=[('Location', '/allou')])
        if self.headers.get('X-Imerologio-Key') != KEY:
            return self.reply(403)
        self.reply(200, Fake.data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers['Content-Length']))
        if self.headers.get('X-Imerologio-Key') != KEY:
            return self.reply(403)
        b = json.loads(raw)
        if b['base'] != Fake.data['rev']:
            return self.reply(409)
        Fake.posts.append(b)
        Fake.data = {'rev': b['base'] + 'x', 'updated': '24/12/2026 11:00', 'events': b['events'], 'meta': b['meta']}
        self.reply(200, Fake.data)


class Website(unittest.TestCase):
    def setUp(self):
        Fake.data = {'rev': '0', 'updated': '', 'events': [], 'meta': {}}; Fake.posts = []; Fake.mode = 'ok'
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.http.server_port}/wp-json/imerologio/v1/events'
        self.tmp = tempfile.TemporaryDirectory()
        self.db = core.Database(Path(self.tmp.name) / 'a.db')
        self.year = core.school_year_bounds(core.school_year_of(date.today()))[0].year
        website._seen.clear()

    def tearDown(self):
        self.db.close(); self.http.shutdown(); self.http.server_close(); self.tmp.cleanup()

    def add(self, title, day=None, **k):
        return self.db.save_action({'action_date': day or f'{self.year + 1}-03-10', 'title': title, **k})

    def go(self, skip=()):
        p = website.preview(self.db)
        return p, website.publish(self.db, p['digest'], skip)

    def connect(self):
        website.connect(self.db, self.url + '#' + KEY)

    def test_code(self):
        for bad in ('', 'abc', self.url, self.url + '#short', 'http://site.gr/wp-json/imerologio/v1/events#' + KEY, 'https://site.gr/allo#' + KEY):
            with self.assertRaises(ValueError):
                website.parse_code(bad)
        self.assertEqual(website.parse_code(' https://site.gr/wp-json/imerologio/v1/events#' + KEY + '\n')[1], KEY)
        website.parse_code('https://site.gr/index.php?rest_route=/imerologio/v1/events#' + KEY)

    def test_wrong_key_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, 'κωδικό σύνδεσης'):
            website.connect(self.db, self.url + '#' + 'z' * 48)
        self.assertFalse(website.connected(self.db))

    def test_flow(self):
        self.connect()
        a = self.add('Γιορτή 🎭 «α»', description='Γραμμή 1\r\nΓραμμή 2  ', start_time='10:00')
        self.add('Μυστικό', category=core.INTERNAL_USE_CATEGORY)
        self.add('Όχι στο site', export_website=False)
        self.add('Παλιά', day=f'{self.year - 1}-10-10')
        self.add('Ακυρωμένη πριν βγει', status='Ακυρώθηκε')
        self.assertEqual(website.status(self.db)['items'], {str(a): 'new'})
        p, r = self.go()
        self.assertEqual([x['event']['title'] for x in p['items']], ['Γιορτή 🎭 «α»'])
        self.assertEqual((r['sent'], r['on_site'], r['site']['pending']), (1, 1, 0))
        self.assertNotIn('Μυστικό', json.dumps(Fake.posts, ensure_ascii=False))
        self.assertEqual(set(Fake.posts[0]['events'][0]), {'id'} | {k for k, _ in website.FIELDS})
        self.assertEqual(self.db.get_action(a)['web_flag'], 'Δημοσιεύτηκε')
        # αλλαγή ώρας
        self.db.save_action({**self.db.get_action(a), 'start_time': '11:00'})
        self.assertEqual(website.status(self.db)['items'], {str(a): 'changed'})
        p, r = self.go()
        self.assertEqual(p['items'][0]['fields'], [{'name': 'Ώρα έναρξης', 'old': '10:00', 'new': '11:00'}])
        # ακύρωση δράσης που έχουν ήδη δει οι γονείς: μένει με ένδειξη
        self.db.bulk_update([a], status='Ακυρώθηκε'); self.go()
        self.assertEqual(Fake.data['events'][0]['status'], 'Ακυρώθηκε')
        # διαγραφή
        self.db.delete_actions([a])
        p, r = self.go()
        self.assertEqual(p['items'][0]['kind'], 'removed'); self.assertEqual(Fake.data['events'], [])

    def test_skip(self):
        self.connect()
        a, b = self.add('Α'), self.add('Β')
        self.go(skip=[b])
        self.assertEqual([e['title'] for e in Fake.data['events']], ['Α'])
        self.assertEqual(website.status(self.db)['items'], {str(b): 'new'})
        self.db.save_action({**self.db.get_action(a), 'title': 'Α2'})
        self.assertEqual([x['held'] for x in website.preview(self.db)['items'] if x['id'] == b], [True])
        self.go(skip=[a])
        self.assertEqual({x['id']: x['held'] for x in website.preview(self.db)['items']}, {a: True})
        self.assertEqual(sorted(e['title'] for e in Fake.data['events']), ['Α', 'Β'])

    def test_nothing_without_review(self):
        self.connect(); self.add('Α')
        with self.assertRaisesRegex(ValueError, 'έλεγχο'):
            website.publish(self.db, 'x')
        p = website.preview(self.db); self.add('Β')
        with self.assertRaisesRegex(ValueError, 'άλλαξαν'):
            website.publish(self.db, p['digest'])
        p = website.preview(self.db); Fake.data = {**Fake.data, 'rev': 'allo'}
        with self.assertRaisesRegex(ValueError, 'στο μεταξύ'):
            website.publish(self.db, p['digest'])
        self.assertEqual(Fake.posts, [])

    def test_old_copy_warns(self):
        self.connect()
        for i in range(8):
            self.add('Δ%d' % i)
        self.go(); self.db.delete_actions([r['id'] for r in self.db.list_actions()])
        self.assertTrue(website.preview(self.db)['many_removed'])

    def test_errors_keep_changes(self):
        self.connect(); self.add('Α')
        Fake.mode = 'redirect'
        with self.assertRaisesRegex(ValueError, 'διεύθυνση'):
            website.preview(self.db)
        self.http.shutdown(); self.http.server_close()
        with self.assertRaisesRegex(ValueError, 'Internet'):
            website.preview(self.db)
        self.assertEqual(website.status(self.db)['pending'], 2)  # η δράση και οι κατηγορίες

    def test_indicative_never_published(self):
        self.connect(); self.add('Ημέρα Νερού', description='Ενδεικτική δράση για το νερό.')
        self.assertEqual(website.preview(self.db)['items'][0]['event']['text'], 'Δράση για το νερό.')

    def test_indicative_removed_from_data(self):
        self.assertFalse([g for g in core.DAY_GUIDE_ITEMS if 'νδεικτικ' in g['description']])
        texts = {'Α': ('Ενδεικτική σχολική γιορτή.\n2η γραμμή', 'Σχολική γιορτή.\n2η γραμμή'), 'Β': ('Η ενδεικτική λίστα', 'Η ενδεικτική λίστα'),
                 'Γ': ('Ενδεικτικά αναφέρονται', 'Ενδεικτικά αναφέρονται'), 'Δ': ('', '')}
        for t, (old, _) in texts.items():
            self.add(t, description=old)
        items = [dict(g, description='Ενδεικτική δράση χ') for g in self.db.guide_items()]
        self.db.set_setting('guide_items', json.dumps(items, ensure_ascii=False))
        for _ in range(2):
            self.db.init_db()
        self.assertEqual({r['title']: r['description'] for r in self.db.list_actions({})}, {t: new for t, (_, new) in texts.items()})
        self.assertEqual({g['description'] for g in self.db.guide_items()}, {'Δράση χ'})
        self.assertEqual(len(self.db.guide_items()), len(items))

    def test_warnings_and_secret(self):
        self.connect(); self.add('Χ (αντίγραφο)', description='Στις [ώρα]')
        self.add('Ημέρα Νερού', description='Ενδεικτική δράση για το νερό.')
        self.assertEqual({c['event']['title']: len(c['warnings']) for c in website.preview(self.db)['items']}, {'Χ (αντίγραφο)': 2, 'Ημέρα Νερού': 0})
        self.assertNotIn(KEY, json.dumps(website.status(self.db)))
        website.disconnect(self.db)
        self.assertEqual((self.db.get_setting('site_key'), website.status(self.db)['connected']), ('', False))


if __name__ == '__main__':
    unittest.main()
