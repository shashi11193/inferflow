import unittest
import study


class Simulation(unittest.TestCase):
    def test_single_request(self):
        for p in study.POLICIES:
            r = study.simulate([(0,2,4,3)], [], p)
            self.assertEqual((r["lat"],r["first"],r["work"]), ([9],[6],20))

    def test_lost_progress(self):
        r = study.simulate([(0,5,3,1)], [(2,0,20)], "aware")
        self.assertEqual((r["lat"],r["waste"],r["retries"]), ([13],16,1))

    def test_decode_retry(self):
        r = study.simulate([(0,1,6,1)], [(4,3,20)], "aware")
        self.assertEqual((r["work"],r["waste"],r["lat"]), (16,2,[12]))

    def test_pool_outage(self):
        r = study.simulate([(3,1,1,1)], [(0,w,20) for w in range(3)], "aware")
        self.assertEqual(r["lat"],[20])

    def test_gate(self):
        self.assertEqual(study.passes((.15,.2,.05)),1)
        for fail in ((.149,.2,0),(.2,.19,0),(.3,.4,.051)):
            self.assertEqual(study.passes(fail),0)

    def test_repeat(self):
        self.assertEqual(study.benchmark(),study.benchmark())
