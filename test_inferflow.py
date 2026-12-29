import unittest
from inferflow import Lane, PrefixCache, route, simulate, POLICIES


def row(t=0, tokens=512, output=8, blocks=(1,)):
    return dict(timestamp=t, input_length=tokens, output_length=output, hash_ids=blocks)


class Serving(unittest.TestCase):
    def test_eviction_and_contiguous_hits(self):
        c = PrefixCache(2)
        c.commit([1, 2])
        self.assertEqual(c.match([1, 2]), 1024)
        c.match([1], touch=True)
        c.commit([3])
        self.assertEqual(c.match([1, 2, 3]), 512)
        self.assertEqual(c.match([2, 3]), 0)

    def test_no_future_cache_or_partial_block(self):
        self.assertEqual(simulate([row()]*4, "full")["reuse_pct"], 0)
        r = simulate([row(tokens=513), row(100, tokens=513)], "full")
        self.assertEqual(r["prefill_tokens"], 514)

    def test_divergent_context(self):
        rows = [row(0,1024,1,(1,2)),row(200,1024,1,(3,2))]
        self.assertEqual(simulate(rows,"full")["reuse_pct"],0)

    def test_prediction_and_affinity(self):
        lanes = [Lane(PrefixCache(2)),Lane(PrefixCache(2))]
        lanes[1].cache.commit([7])
        self.assertEqual(route(lanes,0,512,[7],100,"kv",8),1)
        lanes[1].ready = 100000
        self.assertEqual(route(lanes,0,512,[7],100,"kv",8),0)

    def test_continuous_decode(self):
        rows = [row(0,1,100,()) for _ in range(40)]
        r = simulate(rows,"load_batch")
        self.assertEqual(r["peak_batch"],8)
        self.assertEqual(r["output_tokens"],4000)
        self.assertLess(r["p99_ms"],simulate(rows,"load")["p99_ms"])

    def test_known_latency(self):
        for p in POLICIES:
            self.assertEqual(simulate([row(0,1,1,())],p)["p99_ms"],2.65)

    def test_zero_capacity(self):
        self.assertEqual(simulate([row(),row(100)],"full",0)["reuse_pct"],0)
