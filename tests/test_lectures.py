import unittest
from datetime import datetime, timezone
from studyos import lectures

class LectureTests(unittest.TestCase):
    def test_countdown_and_order(self):
        r=dict(title='Lecture',day='2027-01-04',start='19:00',zone='America/New_York',url='https://example.com')
        lectures.validate(r)
        now=datetime(2027,1,4,23,tzinfo=timezone.utc)
        self.assertEqual(lectures.countdown(r,now),'0d 01h 00m 00s')
        self.assertEqual(lectures.upcoming([r],now),[r])
        self.assertEqual(lectures.upcoming([r],datetime(2027,1,5,1,tzinfo=timezone.utc)),[])
        with self.assertRaises(ValueError): lectures.validate(dict(r,url='file:///tmp/x'))
        with self.assertRaises(ValueError): lectures.validate(dict(r,day='2027-03-14',start='02:30'))

    def test_recurring(self):
        r=dict(title='Lecture',day='2027-03-08',start='19:00',zone='America/New_York',url='https://example.com')
        items=lectures.occurrences(r,'2027-03-22',1,[0,2])
        self.assertEqual([i['day'] for i in items],['2027-03-08','2027-03-10','2027-03-15','2027-03-17','2027-03-22'])
        self.assertEqual([lectures.instant(i).hour for i in items],[0,0,23,23,23])
        self.assertEqual(len(lectures.occurrences(r,'2027-03-22',2)),2)
        with self.assertRaises(ValueError): lectures.occurrences(r,'2027-03-01')
        with self.assertRaises(ValueError): lectures.occurrences(r,'2027-03-22',1,[])
