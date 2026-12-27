import json, unittest
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from travel_agent.validated_graph import build_materials_graph

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.log=[]
        self.docs=[dict(kind='live_candidate',id='W1',text='请提交护照')]
        self.claim='必须提交护照'
        self.calls=0
        self.mode='ok'
    def run_case(self):
        @tool
        def retrieve_visa_knowledge(topic:str)->dict:
            """模拟工具"""
            return dict(status='live_candidates_available',data=dict(topic=topic,documents=self.docs))
        def plan(q):
            return None if self.mode=='missing' else dict(name='retrieve_visa_knowledge',args={'topic':'materials'},id='c')
        def draft(q,d):
            if self.mode=='invalid':
                return {}
            return dict(materials=[dict(name=self.claim,source_ids=['W1'])],procedures=[],unverified_items=[])
        def ask(p,v):
            self.calls+=1
            if self.mode=='timeout':
                raise TimeoutError
            return json.dumps([dict(id='materials.0',claim=self.claim,source_id='W1',
                quote='伪造' if self.mode=='fake' else '请提交护照',reason='模拟',verdict='supported')])
        g=build_materials_graph(plan,draft,ask,tool=retrieve_visa_knowledge,checkpointer=InMemorySaver(),
            critical=['materials.0'],audit=self.log.append)
        cfg={'configurable':{'thread_id':'d4'}}
        def turn():
            return g.invoke({'messages':[HumanMessage(content='材料')]},cfg)['messages'][-1].content
        answer=turn()
        if self.mode=='timeout':
            for s in g.get_state_history(cfg):
                self.assertNotIn(self.claim,str(s.values))
        if self.mode=='second':
            self.docs=[]
            answer=turn()
        return answer
    def test_keep(self):
        self.assertIn(self.claim,self.run_case())
    def test_timeout_private(self):
        self.mode='timeout'
        self.assertIn('复核未完成',self.run_case())
        self.assertEqual(self.calls,2)
    def test_fake(self):
        self.mode='fake'
        self.assertNotIn(self.claim,self.run_case())
    def test_prior_turn(self):
        self.mode='second'
        self.assertNotIn(self.claim,self.run_case())
        self.assertEqual(self.calls,1)
    def test_invalid(self):
        self.mode='invalid'
        self.assertIn('待核实',self.run_case())
        self.assertEqual(self.calls,0)
    def test_clarify(self):
        self.mode='missing'
        self.assertIn('请补充',self.run_case())
    def test_duplicate(self):
        self.docs*=2
        self.assertIn('待核实',self.run_case())
        self.assertEqual(self.calls,0)
    def test_private_source(self):
        self.docs[0].update(id='U1',kind='user_checklist')
        self.assertIn('待核实',self.run_case())
        self.assertEqual(self.calls,0)
