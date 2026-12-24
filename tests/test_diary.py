import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, diary


def act(title, desc='', cg='', loc='', st='', et=''):
    return dict(title=title, description=desc, class_group=cg, location=loc, start_time=st, end_time=et, action_date='2026-10-05')


class Diary(unittest.TestCase):
    def test_natural_text(self):
        for args, want in [
            (('Παγκόσμια Ημέρα Νερού', 'Δράση για το νερό.', 'Ε, ΣΤ'), 'Πραγματοποιήθηκε δράση για το νερό, με αφορμή την Παγκόσμια Ημέρα Νερού. Συμμετείχαν οι τάξεις Ε΄ και ΣΤ΄.'),
            (('Επίσκεψη στο Μουσείο', 'Ωραία μέρα', 'Δ΄', '', '09:00', '12:30'), 'Πραγματοποιήθηκε επίσκεψη στο Μουσείο, από τις 09:00 έως τις 12:30. Συμμετείχαν οι μαθητές και οι μαθήτριες της Δ΄ τάξης. Ωραία μέρα.'),
            (('Χριστουγεννιάτικη γιορτή', 'Σας περιμένουμε!', 'Όλες οι τάξεις', 'Αίθουσα εκδηλώσεων'), 'Πραγματοποιήθηκε χριστουγεννιάτικη γιορτή στην αίθουσα εκδηλώσεων. Συμμετείχαν όλες οι τάξεις.'),
            (('Διεθνής Ημέρα Μουσείων',), 'Πραγματοποιήθηκε δράση με αφορμή τη Διεθνή Ημέρα Μουσείων.'),
            (('Ρομποτική', 'Με τον κ. Παππά. Τέλος', 'ομάδα μαθητών', 'ΚΕΠΕΑ Στυλίδας'), 'Πραγματοποιήθηκε η δράση «Ρομποτική». Τόπος: ΚΕΠΕΑ Στυλίδας. Συμμετείχαν: ομάδα μαθητών. Με τον κ. Παππά. Τέλος.'),
            (('Σχολικοί αγώνες',), 'Πραγματοποιήθηκαν σχολικοί αγώνες.'),
            (('Λήξη 1ου τριμήνου',), 'Ολοκληρώθηκε το Α΄ τρίμηνο.'),
            (('',), 'Πραγματοποιήθηκε δράση.'),
        ]:
            self.assertEqual(diary.text(act(*args)), want)

    def test_guide_texts_are_clean(self):
        for g in core.DAY_GUIDE_ITEMS:
            t = diary.text(act(g['title'], g['description']))
            self.assertRegex(t, r'^(Πραγματοποιήθηκε|Τελέστηκε|Ολοκληρώθηκε|Υποβλήθηκ)', t)
            for bad in ('Προθεσμία', 'Προτείνεται', 'νδεικτικ', ' ή ', '..', ',,', '  '):
                self.assertNotIn(bad, t)

    def test_reword_only_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            db = core.Database(Path(d) / 'a.db')
            ids = [db.save_action(dict(act('Ημέρα ' + x, 'Δράση για το ' + x, 'Ε΄'), category='Άλλο', status='Ολοκληρώθηκε')) for x in ('νερό', 'δάσος', 'βιβλίο')]
            db.lifelog_transfer()
            for i, t in zip(ids, (diary.before(db.get_action(ids[0])).replace(' Δράση', ' Ενδεικτική δράση'), diary.before(db.get_action(ids[1])), 'Δικό μου κείμενο')):
                db.conn.execute('UPDATE life_log SET description=? WHERE source_action_id=?', (t, i))
            items = db.lifelog_reword()
            self.assertEqual(len(items), 2)
            self.assertEqual(len(db.lifelog_reword([items[0]['id']])), 1)
            texts = [r['description'] for r in db.lifelog_list()]
            self.assertIn('Δικό μου κείμενο', texts)
            self.assertEqual(sum(t.startswith('Πραγματοποιήθηκε δράση για') for t in texts), 1)
            self.assertEqual(len(db.lifelog_reword()), 1)
            db.close() if hasattr(db, 'close') else None


if __name__ == '__main__':
    unittest.main()
