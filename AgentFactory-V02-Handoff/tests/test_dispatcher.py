import unittest
from runtime.dispatcher import *
class DispatcherTest(unittest.TestCase):
    def setUp(self):
        self.ws=make_plan('REQ-001','SYNTHETIC'); self.w=claim(self.ws[0],'lease1')
        self.r={'phase':'F01','request_id':'REQ-001','status':'completed','blocking_issues':[],'artifacts':[{'ref':'draft.md','sha256':'a'*64}]}
    def test_plan(self): self.assertEqual(len(self.ws),6); self.assertEqual(self.ws[1].status,'BLOCKED')
    def test_privacy(self):
        with self.assertRaises(ValueError): make_plan('REQ-001','CUSTOMER')
    def test_checkpoint(self): self.assertEqual(checkpoint(self.w,'lease1',self.r,3).status,'COMPLETED')
    def test_budget(self):
        for calls in (4,None,-1,True):
            with self.assertRaises(ValueError): checkpoint(self.w,'lease1',self.r,calls)
    def test_stale(self):
        with self.assertRaises(ValueError): checkpoint(self.w,'other',self.r,0)
    def test_blocker(self):
        with self.assertRaises(ValueError): checkpoint(self.w,'lease1',{**self.r,'blocking_issues':['x']},0)
    def test_next(self): self.assertEqual(unblock(checkpoint(self.w,'lease1',self.r,0),self.ws[1]).status,'QUEUED')
    def test_no_skip(self):
        with self.assertRaises(ValueError): unblock(checkpoint(self.w,'lease1',self.r,0),self.ws[2])
    def test_retry_limit(self):
        w=self.w
        for i in range(2): w=claim(retry(w,w.lease,True),str(i))
        self.assertEqual(retry(w,w.lease,True).status,'FAILED')
    def test_release(self): self.assertFalse(release_ready(self.ws,'REQ-001'))
    def test_wrong_request(self):
        with self.assertRaises(ValueError): checkpoint(self.w,'lease1',{**self.r,'request_id':'OTHER'},0)
    def test_invalid_hash(self):
        with self.assertRaises(ValueError): checkpoint(self.w,'lease1',{**self.r,'artifacts':[{'ref':'a','sha256':'bad'}]},0)
if __name__=='__main__': unittest.main()
