import unittest
from unittest.mock import patch
from travel_agent.visa_profile import build_profile, build_query, clean_text, classify_url
from travel_agent import hybrid_retrieval as h
from travel_agent.visa_sources import envelope, SOURCES

ARGS=dict(destination='法国',nationality='中国',passport_type='普通护照',residence_country='中国大陆',application_country='中国大陆',purpose='旅游',stay_days=10,itinerary_scope='france_only')
CN='https://france-visas.gouv.fr/zh/chine'
CN2='https://www.france-visas.gouv.fr/en/web/france-visas/china'
JP='https://france-visas.gouv.fr/en/japon'
JP2='https://france-visas.gouv.fr/es/web/france-visas/japon'
EU=SOURCES['eu_schengen']['url']
TEXT='在中国申请赴法签证。官方候选申请流程及材料说明。'*30
EU_TEXT='General Schengen visa application guidance. '*30
COOKIE='Cookie管理面板\n通过授权第三方服务，您同意存储cookie。\n- Google广告说明\n\n更改递交地点\n\n# 中国\n\n'+TEXT

def search(*c): return envelope('ok','fixture',{'candidates':list(c),'searched_at':'fixture time'})
def cand(url,text=None): return {'url':url,'content':text,'title':'fixture'}
def doc(url,text): return envelope('ok','fixture',{'text':text},[{'url':url}])

class ProfileTests(unittest.TestCase):
    def test_normalize_and_query(self):
        p,e=build_profile(**ARGS); self.assertIsNone(e); self.assertEqual(p['application_country'],'mainland China'); self.assertEqual(p['stay_days'],10)
        self.assertIn('mainland China',build_query(p)); self.assertLessEqual(len(build_query(p)),128)
    @patch.object(h,'search_deepseek')
    def test_missing_no_io(self,s):
        r=h.retrieve_for_profile(**dict(ARGS,application_country=None)); self.assertEqual(r['status'],'missing_profile'); self.assertIn('application_country',r['data']['missing_fields']); s.assert_not_called()
    @patch.object(h,'search_deepseek')
    def test_unsupported_no_io(self,s):
        for change in [dict(application_country='Japan'),dict(stay_days=100),dict(itinerary_scope='multi_country'),dict(destination='US'),dict(passport_type='diplomatic')]:
            self.assertEqual(h.retrieve_for_profile(**dict(ARGS,**change))['status'],'unsupported_profile')
        s.assert_not_called()
    def test_region_and_language_group(self):
        self.assertEqual(classify_url(CN),classify_url(CN2)); self.assertEqual(classify_url(JP)[0],'unclassified'); self.assertEqual(classify_url(JP2)[0],'unclassified'); self.assertEqual(classify_url(EU)[0],'general'); self.assertEqual(classify_url('https://france-visas.gouv.fr/en/japon/faq')[0],'unclassified')
    def test_cookie_cleanup(self):
        text,n,method=clean_text(COOKIE); self.assertIn(TEXT,text); self.assertNotIn('Google广告',text); self.assertGreater(n,0); self.assertEqual(method,'leading_cookie_removed')
        self.assertEqual(clean_text('Cookie管理面板\n'+'广告'*200)[0],''); self.assertEqual(clean_text(TEXT)[0],TEXT)
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url')
    @patch.object(h,'search_deepseek',return_value=search(cand(JP,TEXT),cand(JP2,TEXT),cand(CN,COOKIE),cand(CN2,TEXT),cand(EU,EU_TEXT)))
    def test_wrong_region_and_duplicates(self,s,d,f):
        r=h.retrieve_for_profile(**ARGS); data=r['data']; self.assertEqual([x['url'] for x in data['documents']],[CN,EU]); self.assertEqual(data['local_scope_document_count'],1); self.assertFalse(r['verified']); self.assertFalse(data['policy_applicability_checked']); self.assertNotIn('Cookie管理面板',data['documents'][0]['text']); self.assertEqual({x['url'] for x in data['rejected_candidates']},{JP,JP2}); d.assert_not_called(); f.assert_not_called()
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url',return_value=doc(EU,EU_TEXT))
    @patch.object(h,'search_deepseek',return_value=search(cand(JP,TEXT),cand(CN,COOKIE)))
    def test_direct_supplement(self,s,d,f):
        r=h.retrieve_for_profile(**ARGS); self.assertEqual(r['data']['attempt_counts'],{'search':1,'direct':1,'fetch':0}); self.assertEqual(r['data']['documents'][1]['url'],EU); f.assert_not_called()
    @patch.object(h,'fetch_deepseek',return_value=doc(CN,COOKIE))
    @patch.object(h,'fetch_url',return_value=envelope('http_error', '502', {'http_status': 502}))
    @patch.object(h,'search_deepseek',return_value=search(cand(CN),cand(EU,EU_TEXT)))
    def test_paid_fallback(self,s,d,f):
        r=h.retrieve_for_profile(**ARGS); self.assertEqual(r['data']['attempt_counts'],{'search':1,'direct':1,'fetch':1}); self.assertEqual(r['data']['documents'][0]['method'],'deepseek_fetch'); self.assertNotIn('Cookie管理面板',r['data']['documents'][0]['text']); self.assertFalse(r['sources'][0]['final_url_checked'])
    @patch.object(h, 'fetch_deepseek')
    @patch.object(h, 'fetch_url')
    @patch.object(h, 'search_deepseek')
    def test_access_denied_and_general_fallback(self, search_, direct, paid):
        search_.return_value = envelope('no_results', 'fixture', {
            'raw_count': 1, 'accepted_count': 0, 'filter_counts': {'query': 1},
        })
        def read(url):
            if url == EU:
                return doc(EU, EU_TEXT)
            return envelope('http_error', 'fixture', {'http_status': 403})

        direct.side_effect = read
        result = h.retrieve_for_profile(**ARGS)
        data = result['data']
        self.assertEqual(data['search_filter']['filter_counts'], {'query': 1})
        self.assertEqual([d['scope_class'] for d in data['documents']], ['general'])
        self.assertEqual(data['local_scope_document_count'], 0)
        self.assertIn('未取得中国大陆申请范围', result['message'])
        self.assertFalse(result['verified'])
        self.assertTrue(all(a['fallback_skipped'] == 'origin_access_denied'
                            for a in data['attempts'] if a['http_status'] == 403))
        paid.assert_not_called()

    @patch.object(h, 'fetch_deepseek')
    @patch.object(h, 'fetch_url', return_value=doc(CN, TEXT))
    @patch.object(h, 'search_deepseek', return_value=search(cand(CN, 'short'), cand(EU, EU_TEXT)))
    def test_short_search_content_can_be_recovered_by_direct_read(self, search_, direct, paid):
        result = h.retrieve_for_profile(**ARGS)
        data = result['data']
        self.assertEqual(data['documents'][0]['url'], CN)
        self.assertEqual(data['documents'][0]['method'], 'requests')
        self.assertEqual(data['document_rejections'], [
            {'url': CN, 'method': 'search_content', 'reason': 'insufficient_content'},
        ])
        self.assertFalse(data['rejected_candidates'])
        direct.assert_called_once_with(CN)
        paid.assert_not_called()

    @patch.object(h, 'fetch_deepseek')
    @patch.object(h, 'fetch_url')
    @patch.object(h, 'search_deepseek', return_value=search(cand(EU, EU_TEXT)))
    def test_china_annex_has_separate_scope_and_uses_direct_budget(self, _, direct, paid):
        from travel_agent.visa_sources import CHINA_ANNEX_URL

        def read(url):
            if url == CHINA_ANNEX_URL:
                return doc(url, TEXT)
            return envelope('http_error', 'fixture', {'http_status': 403})

        direct.side_effect = read
        r = h.retrieve_for_profile(**ARGS, topic='materials')
        self.assertEqual(direct.call_args_list[0].args, (CHINA_ANNEX_URL,))
        self.assertEqual([d['scope_class'] for d in r['data']['documents']],
                         ['china_harmonized', 'general'])
        self.assertEqual(r['data']['local_scope_document_count'], 0)
        self.assertEqual(r['data']['attempt_counts']['direct'], direct.call_count)
        self.assertFalse(r['verified'])
        paid.assert_not_called()

    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url',return_value=doc(JP,TEXT))
    @patch.object(h,'search_deepseek',return_value=search(cand(CN),cand(EU,EU_TEXT)))
    def test_redirect_scope(self,s,d,f):
        r=h.retrieve_for_profile(**ARGS); self.assertEqual([x['url'] for x in r['data']['documents']],[EU]); self.assertEqual(r['data']['local_scope_document_count'],0); f.assert_not_called()
    @patch.object(h,'fetch_deepseek')
    @patch.object(h,'fetch_url')
    @patch.object(h,'search_deepseek',return_value=search(cand(CN,COOKIE),cand(EU,EU_TEXT)))
    def test_general_schengen(self,s,d,f):
        r=h.retrieve_for_profile('Schengen',request_type='general_schengen'); self.assertEqual([x['url'] for x in r['data']['documents']],[EU]); d.assert_not_called(); f.assert_not_called()
