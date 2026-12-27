import unittest,json
from validation_batch_demo import sample,reply,simulate,batch_review

class BatchTests(unittest.TestCase):
    def test_recover(self):
        r=simulate()
        self.assertEqual(r['calls'][1]['ids'],['materials.4'])
        self.assertEqual(r['rows']['materials.4']['history'],['missing','received'])
        self.assertEqual(r['rows']['materials.6']['history'],['missing'])
    def test_retry_limit(self):
        r=simulate('fail',20)
        self.assertEqual(len(r['calls']),2)
        self.assertEqual(r['rows']['materials.4']['history'],['missing','timeout'])
    def test_budget(self):
        r=simulate(budget=1)
        self.assertEqual(len(r['calls']),1)
        self.assertEqual(r['rows']['materials.4']['history'][-1],'budget_exhausted')
    def test_partial(self):
        def ask(_,payload):
            a=list(map(reply,json.loads(payload)))
            a[1]['source_id']='W1'
            a[2]['claim']='错位'
            a[3]['quote']='伪造'
            return json.dumps(a+[a[0],dict(id='ghost')])
        r=batch_review(sample(),ask,critical=set(),size=8)
        self.assertEqual(r['calls'][0]['unexpected'],1)
        self.assertEqual([x['history'][0] for x in r['rows'].values()],
            ['duplicate','source_not_cited','claim_mismatch','quote_not_found']+['received']*4)
    def test_bad_json(self):
        r=batch_review(sample(),lambda *_:'bad',critical={'materials.0'},size=8)
        self.assertEqual(r['rows']['materials.0']['history'],['invalid_json']*2)
    def test_batch_sizes(self):
        for size in (1,2,4,8):
            r=batch_review(sample(),lambda _,p:json.dumps([reply(i) for i in json.loads(p)]),
                           critical=set(),size=size,budget=8)
            self.assertEqual(len(r['calls']),8//size)
    def test_no_retry_for_valid_verdict(self):
        r=batch_review(sample(),lambda _,p:json.dumps([dict(reply(i),verdict='insufficient_evidence')
                       for i in json.loads(p)]),critical={'materials.0'},size=8)
        self.assertEqual(len(r['calls']),1)
    def test_hold_and_skip(self):
        d=sample()
        d.draft.materials[0].source_ids=['W9']
        d.draft.materials[1].name='照片'
        r=batch_review(d,lambda *_:'[]',critical={'materials.0'},size=8)
        self.assertEqual(len(r['calls'][0]['ids']),6)
        self.assertEqual(r['rows']['materials.0']['status'],'hold')
    def test_timeout(self):
        def timeout(*args): raise TimeoutError
        r=batch_review(sample(),timeout,critical={'materials.1'},size=8)
        self.assertEqual([len(c['ids']) for c in r['calls']],[8,1])
