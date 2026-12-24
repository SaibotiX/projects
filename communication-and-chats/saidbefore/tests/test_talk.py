"""Behaviour of a talk, through the web server. Run: python3 -m unittest discover -s tests"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [f'{HERE}/..', f'{HERE}/../vendor']
from library import LANGS, Library
from server import make
from tables import DAY, Tables

LIB = Library()


class Talk(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.now = 1_800_000_000.0
        self.tables = Tables(f'{self.dir.name}/tables.db', LIB, clock=lambda: self.now)
        self.server = make(LIB, self.tables, 0, hosts=['test'])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tables.db.close()
        self.dir.cleanup()

    def ask(self, call, **q):
        c = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=60)
        c.request('POST', f'/api/{call}', json.dumps(q), {'Content-Type': 'application/json', 'Host': 'test'})
        r = c.getresponse()
        out = json.loads(r.read())
        c.close()
        return out

    def friends(self, a='en', b='es'):
        got = self.ask('friend', mine=a, theirs=b)
        return got['seat'], self.ask('join', invite=got['invite'])['seat'], got['invite']

    def strangers(self, a='a' * 20, b='b' * 20):
        self.ask('wait', who=a, mine='en')
        two = self.ask('wait', who=b, mine='de')
        return self.ask('wait', who=a, mine='en').get('seat'), two.get('seat')

    def line(self, a, b, rough=False):
        return next(i for i in range(len(LIB)) if LIB.has[a][i] and LIB.has[b][i] and LIB.rough[i] == rough)

    def test_a_line_arrives_in_the_words_of_the_other_language(self):
        one, two, _ = self.friends()
        line = self.ask('find', say='I have missed you.', seat=one)['lines'][0]
        self.ask('say', seat=one, line=line['id'])
        got = self.ask('look', seat=two)['said'][0]
        self.assertEqual((got['mine'], got['theirs'], got['me']), (line['theirs'], line['mine'], False))

    def test_a_meaning_is_found_in_every_language(self):
        for lang, say in zip(LANGS, ('I am very tired.', 'Ich bin sehr müde.', 'Je suis très fatigué.', 'Estoy muy cansado.', 'Sono molto stanco.')):
            other = 'en' if lang != 'en' else 'de'
            english = ' '.join(x['mine' if lang == 'en' else 'theirs'] for x in self.ask('find', say=say, mine=lang, theirs=other)['lines'])
            self.assertRegex(english, 'tired|weary|sleepy|exhausted')

    def test_what_was_typed_reaches_neither_the_other_person_nor_the_disk(self):
        one, two, _ = self.friends()
        line = self.ask('find', say='xyzzyplugh where is my hat?', seat=one)['lines'][0]
        self.ask('say', seat=one, line=line['id'], say='xyzzyplugh', text='xyzzyplugh')
        self.assertNotIn('xyzzyplugh', json.dumps(self.ask('look', seat=two)))
        for name in os.listdir(self.dir.name):
            with open(f'{self.dir.name}/{name}', 'rb') as f:
                self.assertNotIn(b'xyzzyplugh', f.read())

    def test_only_a_line_that_both_can_read_can_be_said(self):
        one, _, _ = self.friends('es', 'it')
        missing = next(i for i in range(len(LIB)) if not LIB.has['it'][i])
        for bad in (missing, -1, len(LIB), 'a word', None, True, 1.5):
            self.assertIn('error', self.ask('say', seat=one, line=bad), bad)

    def test_an_invitation_seats_one_person(self):
        _, _, invite = self.friends()
        self.assertEqual(self.ask('join', invite=invite), {'error': 'no_invite'})

    def test_a_day_can_be_pinned_among_friends_and_nothing_else_can(self):
        one, two, _ = self.friends()
        line = self.line('en', 'es')
        self.ask('say', seat=one, line=line, pin='2027-01-06T17:30')
        self.assertEqual(self.ask('look', seat=two)['said'][0]['pin'], '2027-01-06T17:30')
        self.assertEqual(self.ask('say', seat=one, line=line, pin='call me'), {'error': 'no_pin'})
        a, _ = self.strangers()
        self.assertEqual(self.ask('say', seat=a, line=self.line('en', 'de'), pin='2027-01-06'), {'error': 'no_pin'})

    def test_strangers_get_no_rough_lines(self):
        a, _ = self.strangers()
        self.assertEqual(self.ask('say', seat=a, line=self.line('en', 'de', rough=True)), {'error': 'no_line'})
        self.assertFalse(any(LIB.rough[x['id']] for x in self.ask('find', say='I will kill you with a knife.', seat=a)['lines']))

    def test_people_of_one_language_are_not_put_together(self):
        self.ask('wait', who='a' * 20, mine='en')
        self.assertNotIn('seat', self.ask('wait', who='b' * 20, mine='en'))

    def test_who_leaves_a_stranger_never_meets_them_again(self):
        a, b = self.strangers()
        self.ask('leave', seat=a)
        self.assertTrue(self.ask('look', seat=b)['ended'])
        self.assertEqual(self.ask('say', seat=b, line=self.line('en', 'de')), {'error': 'ended'})
        self.assertEqual(self.strangers(), (None, None))

    def test_three_people_reporting_keep_somebody_from_strangers(self):
        for k in '123':
            a, _ = self.strangers(k * 20, 'z' * 20)
            self.ask('leave', seat=a, report=True)
            self.now += 60
        self.assertEqual(self.ask('wait', who='z' * 20, mine='de'), {'error': 'barred'})

    def test_a_flood_is_stopped_and_passes(self):
        one, _, _ = self.friends()
        line = self.line('en', 'es')
        got = [self.ask('say', seat=one, line=line) for _ in range(21)]
        self.assertEqual((got[19], got[20]), ({}, {'error': 'slowly'}))
        self.now += 61
        self.assertEqual(self.ask('say', seat=one, line=line), {})

    def test_the_shelf_answers(self):
        seat = self.ask('shelf', mine='fr', theirs='en')['seat']
        line = self.ask('find', say='Où allez-vous ?', seat=seat)['lines'][0]
        self.ask('say', seat=seat, line=line['id'])
        self.assertEqual([m['me'] for m in self.ask('look', seat=seat)['said']], [False, True, False])

    def test_a_torn_talk_is_gone_for_both(self):
        one, two, _ = self.friends()
        self.ask('say', seat=one, line=self.line('en', 'es'))
        self.ask('tear', seat=two)
        self.assertEqual(self.ask('look', seat=one), {'error': 'no_table'})
        self.assertEqual(self.tables.db.execute('SELECT count(*) FROM said').fetchone(), (0,))

    def test_old_talks_are_forgotten(self):
        one, _, _ = self.friends()
        a, _ = self.strangers()
        self.now += 8 * DAY
        self.tables.sweep()
        self.assertEqual(self.ask('look', seat=a), {'error': 'no_table'})
        self.assertEqual(self.ask('look', seat=one)['kind'], 'friend')

    def test_a_page_has_the_line_in_both_books(self):
        line = self.ask('find', say='I am tired.', mine='de', theirs='en')['lines'][0]
        for side in self.ask('page', line=line['id'], mine='de', theirs='en')['sides']:
            self.assertTrue(any(p['here'] for p in side['paras']))


if __name__ == '__main__':
    unittest.main()
