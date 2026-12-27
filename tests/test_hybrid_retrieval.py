import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS
from travel_agent import hybrid_retrieval as h
from travel_agent.visa_sources import envelope

U='https://france-visas.gouv.fr/en/a'
V='https://france-visas.gouv.fr/en/b'
W='https://france-visas.gouv.fr/en/c'
T='Official visa application information. '*20
S='Different official evidence about travel. '*20

def search(*c):return envelope('ok','fixture',{'candidates':list(c),'searched_at':'fixture time'})
def doc(url,text=T):return envelope('ok','fixture',{'text':text},[{'url':url}])
def candidate(url,text=None):return {'url':url,'content':text,'snippet':T}

class HybridTests(unittest.TestCase):
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url')
    @patch.object(h,'search_deepseek',return_value=search(candidate(U,T),candidate(V,S)))
    def test_content_first(self,search_,direct,paid):
        r=h.retrieve('France','visa'); self.assertEqual(len(r['data']['documents']),2)
        search_.assert_called_once_with('visa',need_content=True); direct.assert_not_called(); paid.assert_not_called(); self.assertFalse(r['verified'])
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url',return_value=doc(V,S))
    @patch.object(h,'search_deepseek',return_value=search(candidate(U,T),candidate(V)))
    def test_free_success(self,search_,direct,paid):
        r=h.retrieve('France','visa'); direct.assert_called_once_with(V); paid.assert_not_called(); self.assertEqual(len(r['sources']),2)
    @patch.object(h,'fetch_deepseek',return_value=doc(V,S))
    @patch.object(h,'fetch_url',return_value=envelope('http_error', '502', {'http_status': 502}))
    @patch.object(h,'search_deepseek',return_value=search(candidate(U,T),candidate(V)))
    def test_fallback(self,search_,direct,paid):
        r=h.retrieve('France','visa'); paid.assert_called_once_with(V); self.assertEqual(r['sources'][1]['method'],'deepseek_fetch'); self.assertFalse(r['sources'][1]['final_url_checked'])
    @patch.object(h,'fetch_deepseek',return_value=envelope('no_content','fixture'))
    @patch.object(h,'fetch_url',return_value=envelope('http_error', '502', {'http_status': 502}))
    @patch.object(h,'search_deepseek',return_value=search(candidate(U),candidate(V),candidate(W)))
    def test_budget_and_no_snippet(self,search_,direct,paid):
        r=h.retrieve('France','visa'); self.assertEqual(r['status'],'no_evidence'); self.assertEqual(direct.call_count,3); self.assertEqual(paid.call_count,2)
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url',return_value=envelope('blocked_redirect','fixture'))
    @patch.object(h,'search_deepseek',return_value=search(candidate(U,T),candidate(V,T),candidate('https://evil.test/a',S)))
    def test_dedup_and_block(self,search_,direct,paid):
        r=h.retrieve('France','visa'); self.assertEqual(len(r['sources']),1); paid.assert_not_called(); self.assertNotIn('https://evil.test/a',str(direct.call_args_list))
    @patch.object(h,'search_deepseek')
    def test_unsupported(self,s):
        self.assertEqual(h.retrieve('USA','visa')['status'],'unsupported'); s.assert_not_called()
    def test_turn_budget(self):
        m=[NS(type='human'), NS(type='ai',tool_calls=[{'name':'retrieve_visa_evidence','id':'a'},{'name':'retrieve_visa_evidence','id':'b'}])]
        self.assertTrue(h.turn_slot(m,'a')); self.assertFalse(h.turn_slot(m,'b')); self.assertFalse(h.turn_slot(m,'c'))
        m.extend([NS(type='human'),NS(type='ai',tool_calls=[{'name':'retrieve_visa_evidence','id':'c'}])]); self.assertTrue(h.turn_slot(m,'c'))
    @patch.dict('os.environ',{'DEEPSEEK_API_KEY':'test'})
    @patch.object(h.requests,'post')
    def test_fetch_api(self,p):
        r=p.return_value.__enter__.return_value; r.status_code=200; r.content=b'x'; r.json.return_value={'title':'Fixture','content':T}
        self.assertEqual(h.fetch_deepseek(U)['status'],'ok'); self.assertEqual(p.call_args.kwargs['json'],{'url':U}); self.assertFalse(p.call_args.kwargs['allow_redirects'])
        p.reset_mock(); self.assertEqual(h.fetch_deepseek('https://evil.test/a')['status'],'invalid_url'); p.assert_not_called()
