import sys
from pathlib import Path
from datetime import date
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from rag_hybrid_probe import run_hybrid, coverage, freshness, route
from hybrid_local import expand, local_retrieve, scope_filter
from rag_demo import records

PROFILE={'destination':'Schengen','request_type':'general_schengen'}
TODAY=date(2026,12,13)

class HybridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=records()
        cls.anchors=[r for r in cls.rows if r['metadata']['doc_id']=='eu_apply' and r['metadata']['chunk_index'] in (10,12)]
        cls.passages=expand(cls.anchors,cls.rows)
    def local(self): return {'status':'ok','passages':self.passages}
    def test_neighbours(self):
        self.assertEqual(self.passages[0]['chunk_indices'],[9,10,11,12,13])
        self.assertEqual(len(self.passages[0]['text']),1720)
        self.assertIn('visa application form',self.passages[0]['text'])
    def test_exact_slice(self):
        from rag_demo import ROOT,clean_text
        p=self.passages[0]; text=clean_text((ROOT/'seed'/'eu_apply.txt').read_text(encoding='utf-8'))
        self.assertEqual(p['text'],text[p['char_start']:p['char_end']])
    def test_filter(self):
        self.assertEqual(scope_filter(PROFILE),{'$and':[{'scope':'general'},{'destination':'Schengen'}]})
    def test_coverage(self):
        c=coverage(self.passages,'materials',PROFILE)
        self.assertTrue(c['heuristic_pass']); self.assertEqual(len(c['matched_groups']),7)
    def test_current(self):
        live=Mock(return_value={'status':'ok','data':{'documents':[{'text':'evidence'}]}})
        out=run_hybrid('材料','materials','current',PROFILE,local_fn=lambda *a:self.local(),live_fn=live,today=TODAY)
        live.assert_called_once_with(**PROFILE, topic='materials'); self.assertEqual(out['status'],'live_candidates_available'); self.assertFalse(out['verified'])
    def test_reference(self):
        live=Mock(); out=run_hybrid('材料','materials','reference',PROFILE,local_fn=lambda *a:self.local(),live_fn=live,today=TODAY)
        live.assert_not_called(); self.assertEqual(out['status'],'reference_only'); self.assertEqual(out['freshness']['snapshot_ages_days'],[12])
    def test_old(self):
        live=Mock(return_value={'status':'no_evidence'})
        out=run_hybrid('材料','materials','reference',PROFILE,local_fn=lambda *a:self.local(),live_fn=live,today=date(2027,2,1))
        live.assert_called_once(); self.assertEqual(out['status'],'live_unavailable_snapshot_only')
    def test_local_error(self):
        live=Mock(return_value={'status':'no_evidence'})
        out=run_hybrid('材料','materials','reference',PROFILE,local_fn=lambda *a:{'status':'local_error'},live_fn=live,today=TODAY)
        live.assert_called_once(); self.assertEqual(out['status'],'no_evidence')
    def test_live_error(self):
        live=Mock(side_effect=TimeoutError())
        out=run_hybrid('材料','materials','current',PROFILE,local_fn=lambda *a:self.local(),live_fn=live,today=TODAY)
        self.assertEqual(out['status'],'live_unavailable_snapshot_only'); self.assertFalse(out['current_policy_verified'])
    def test_missing_profile(self):
        local=Mock(); live=Mock()
        out=run_hybrid('材料','materials','current',{'destination':'France'},local_fn=local,live_fn=live)
        self.assertEqual(out['status'],'missing_profile'); local.assert_not_called(); live.assert_not_called()
    def test_fake_collection(self):
        rows=[r for r in self.rows if r['metadata']['destination']=='Schengen']
        c=Mock(); e=Mock(); e.encode.return_value=[[1.,0.]]
        c.get.return_value={'ids':[r['id'] for r in rows],'documents':[r['text'] for r in rows],'metadatas':[r['metadata'] for r in rows]}
        ids=[r['id'] for r in self.anchors]; c.query.return_value={'ids':[ids],'distances':[[.1,.2]]}
        out=local_retrieve('材料','materials',PROFILE,encoder=e,collection=c)
        self.assertTrue(out['passages']); self.assertEqual(c.query.call_args.kwargs['where'],scope_filter(PROFILE))
    def test_no_coverage(self):
        c=coverage([], 'materials',PROFILE); f=freshness([],TODAY)
        self.assertEqual(route('reference',{'status':'ok'},c,f)[0],'live_required')

if __name__=='__main__': unittest.main()
