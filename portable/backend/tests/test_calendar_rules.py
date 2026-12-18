from datetime import datetime,timezone
import unittest
from app import calendar_rules as c
from app.store import Conflict

def ts(value):
    return datetime.fromisoformat(value).timestamp()
class CalendarTest(unittest.TestCase):
    def rule(self,clock="08:00",days=None):
        return {"timezone":"Europe/Vienna","time":clock,"weekdays":days if days is not None else [0]}
    def test_weekly_wall_clock(self):
        self.assertEqual(c.next_due(self.rule(),ts("2027-03-22T07:00:00+00:00")),ts("2027-03-29T06:00:00+00:00"))
        self.assertEqual(c.next_due(self.rule(),ts("2027-10-25T06:00:00+00:00")),ts("2027-11-01T07:00:00+00:00"))
    def test_nonexistent_skipped(self):
        self.assertEqual(c.next_due(self.rule("02:30",[6]),ts("2027-03-27T00:00:00+00:00")),ts("2027-04-04T00:30:00+00:00"))
    def test_ambiguous_first_only(self):
        rule=self.rule("02:30",[6])
        first=c.next_due(rule,ts("2027-10-30T00:00:00+00:00"))
        self.assertEqual(first,ts("2027-10-31T00:30:00+00:00"))
        self.assertEqual(c.next_due(rule,first),ts("2027-11-07T01:30:00+00:00"))
    def test_bad_rule(self):
        for r in ({**self.rule(),"timezone":"Not/AZone"},{**self.rule(),"weekdays":[0,0]},self.rule("25:00"),self.rule(days=[])):
            with self.assertRaises(Conflict): c.validate(r)
