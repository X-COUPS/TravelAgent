import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest
from unittest.mock import Mock
from datetime import date
from rag_demo import records
from hybrid_local import local_retrieve, expand
from rag_hybrid_probe import run_hybrid
from travel_agent.visa_knowledge import retrieve_knowledge

PERSONAL=dict(destination='France',nationality='China',passport_type='ordinary',residence_country='mainland China',application_country='mainland China',purpose='tourism',stay_days=10,itinerary_scope='france_only',request_type='personal')
GENERAL=dict(destination='Schengen',request_type='general_schengen')
URL='https://home-affairs.ec.europa.eu/policies/schengen/schengen-visas/applying-schengen-visa_en'
class GroupedTests(unittest.TestCase):
    def test_grouped_real_seed_mock_vectors(self):
        rows=records(); c=Mock(); e=Mock(); e.encode.return_value=[[1.,0.]]
        def group(where):
            china=where['$and'][0]['scope']=='mainland_china'
            return [r for r in rows if r['metadata']['scope']==('mainland_china' if china else 'general') and r['metadata']['destination']==('France' if china else 'Schengen')]
        def get(where,include):
            r=group(where); return {'ids':[x['id'] for x in r],'documents':[x['text'] for x in r],'metadatas':[x['metadata'] for x in r]}
        def query(query_embeddings,n_results,where,include):
            r=group(where); ids=[x['id'] for x in r if x['metadata']['chunk_index'] in ((23,28) if where['$and'][0]['scope']=='mainland_china' else (10,11,12))][:n_results]
            return {'ids':[ids],'distances':[[.1]*len(ids)]}
        c.get.side_effect=get;c.query.side_effect=query
        result=local_retrieve('材料','materials',PERSONAL,encoder=e,collection=c)
        self.assertEqual(c.query.call_count,2); e.encode.assert_called_once()
        self.assertEqual([len(g['anchor_ids']) for g in result['retrieval_groups']],[2,3])
        self.assertTrue(any(p['metadata']['doc_id']=='eu_apply' and 11 in p['chunk_indices'] for p in result['passages']))
        self.assertTrue(any(p['metadata']['scope']=='mainland_china' for p in result['passages']))
    def fixture(self):
        rows=records(); a=[r for r in rows if r['metadata']['doc_id']=='eu_apply' and r['metadata']['chunk_index'] in (10,11,12)]
        return {'status':'ok','passages':expand(a,rows)}
    def test_china_annex_does_not_imply_france_region_coverage(self):
        from rag_hybrid_probe import coverage
        result = coverage([{'text': 'passport', 'metadata': {'scope': 'china_harmonized'}}],
                          'materials', PERSONAL)
        self.assertFalse(result['scope_signal_ok'])
        self.assertEqual(result['by_scope']['mainland_china']['passage_count'], 0)
        self.assertEqual(result['by_scope']['china_harmonized']['matched_groups'], ['passport'])

    def test_coverage_separate(self):
        live=Mock(return_value={'status':'ok','data':{'documents':[{'text':'passport','scope_class':'general'}]}})
        out=run_hybrid('材料','materials','current',PERSONAL,local_fn=lambda *a:self.fixture(),live_fn=live,today=date(2026,12,13))
        self.assertEqual(out['live_coverage']['matched_groups'],['passport'])
        self.assertFalse(out['live_coverage']['scope_signal_ok']); self.assertFalse(out['combined_coverage']['heuristic_pass'])
        self.assertFalse(out['current_policy_verified'])
    def test_tool_envelope_and_source_labels(self):
        def runner(q,t,m,p):
            return run_hybrid(q,t,m,p,local_fn=lambda *a:self.fixture(),live_fn=lambda **k:{'status':'ok','data':{'documents':[{'url':URL,'text':'passport','scope_class':'general','method':'requests'}]},'sources':[{'url':URL,'retrieved_at':'2026-12-13T00:00:00Z','final_url_checked':True}]},today=date(2026,12,13))
        out=retrieve_knowledge('材料','materials','reference',PERSONAL,runner=runner)
        self.assertEqual(out['data']['mode'],'current'); self.assertEqual(out['data']['requested_mode'],'reference')
        self.assertEqual([d['id'] for d in out['data']['documents']],['L1','W1'])
        self.assertEqual(out['data']['documents'][0]['snapshot_date'],'2026-12-01')
        self.assertFalse(out['verified']); self.assertFalse(out['data']['current_policy_verified'])
    def test_reference_no_live(self):
        live=Mock()
        def runner(q,t,m,p): return run_hybrid(q,t,m,p,local_fn=lambda *a:self.fixture(),live_fn=live,today=date(2026,12,13))
        out=retrieve_knowledge('材料','materials','reference',GENERAL,runner=runner)
        live.assert_not_called(); self.assertEqual(out['status'],'reference_only'); self.assertIsNone(out['data']['live_coverage'])
    def test_invalid_input(self):
        runner=Mock(); out=retrieve_knowledge('','materials','current',GENERAL,runner=runner)
        runner.assert_not_called();self.assertEqual(out['status'],'invalid_query')
    def test_missing_profile_no_io(self):
        local=Mock(); live=Mock()
        def runner(q,t,m,p): return run_hybrid(q,t,m,p,local_fn=local,live_fn=live)
        out=retrieve_knowledge('材料','materials','current',{'destination':'France'},runner=runner)
        self.assertEqual(out['status'],'missing_profile');local.assert_not_called();live.assert_not_called()

if __name__=='__main__': unittest.main()
