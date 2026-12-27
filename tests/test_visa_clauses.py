import json
import unittest
from unittest.mock import Mock

from travel_agent import visa_clauses as vc
from travel_agent.france_reference import attach
from travel_agent.snapshot_topics import ROOT,checklist
from travel_agent.visa_eval import invoke
from travel_agent.visa_trace import turn


def fake(prompt,payload):
    data=json.loads(payload)
    if isinstance(data,list):
        item=data[0]
        sid,text=next(iter(item["evidence"].items()))
        return json.dumps([dict(id=item["id"],claim=item["claim"],source_id=sid,quote=text.strip(),
                                reason="fixture",verdict="supported")])
    if "context_items" in data:
        return json.dumps([dict(id=i["id"],claim=i["claim"],source_id=i["source_id"],
                                quote_ref=i["quote_ref"],reason="fixture",verdict="supported",
                                full_context_supports="yes") for i in data["context_items"]])
    if "profile" in data:
        return json.dumps(dict(id=data["id"],claim=data["claim"],applicability="not_applicable"))
    return json.dumps(dict(id=data["id"],claim=data["claim"],source_id=data["source_id"],quote=data["quote"],
                           reason="fixture",verdict="supported",full_context_supports="yes"))


class ClauseTests(unittest.TestCase):
    def run_case(self,q,**kwargs):
        with turn() as row:
            answer=invoke(q,search=lambda *_:[],**kwargs)
        return answer,row

    def test_all_spans(self):
        catalog=json.loads((ROOT/"approved.json").read_bytes())
        found=[]
        for code in ("NL","NO","FR"):
            docs={}
            if code=="FR":
                attach("法国材料",docs,{})
            else:
                doc=catalog[code+"-tourism"]
                docs["L1"]=dict(doc,verified_snapshot=True,date=doc["retrieved_at"][:10],text=checklist(doc))
            matches=vc.select(code,docs,"材料",dict(occupation="退休"))
            for role in ("在职","在读学生","无业"):
                matches.extend(m for m in vc.select(code,docs,"材料",dict(occupation=role))
                               if m.rule.occupation)
            matches.extend(m for m in vc.select(code,docs,"材料",dict(age="未成年",alone=True))
                           if m.rule.solo_minor)
            for m in matches:
                self.assertEqual(m.quote,docs[m.sid]["text"][slice(*m.span)])
                found.append(m.rule.key)
            for doc in docs.values():
                doc["text"]+=" except"
            self.assertFalse(vc.select(code,docs,"材料",{}))
        self.assertCountEqual(found,[r.key for r in vc.RULES])

    def test_exceptions(self):
        answer,row=self.run_case("荷兰银行流水")
        self.assertIn("deposit account",answer)
        self.assertNotIn("没有定位",answer)
        self.assertEqual(row["published_clauses"],["nl.bank"])
        self.assertEqual(row["model_calls"],0)
        answer,row=self.run_case("法国银行流水")
        self.assertIn("no deposits account",answer)
        self.assertNotIn("明确排除",answer)

    def test_bound_reference(self):
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        text=checklist(doc)
        docs={"L1":dict(doc,text=text,date="2024",verified_snapshot=True)}
        matches=vc.select("NO",docs,"资金",dict(age="未成年",alone=True))
        raw,keys=vc.draft(matches,docs)
        items=[dict(id=k,claim=m.rule.claim(),evidence=raw["evidence"]) for k,m in keys.items()]
        def model(prompt,payload):
            rows=json.loads(payload)
            return json.dumps([dict(id=i["id"],claim=i["claim"],source_id=i["source_id"],
                                    quote_ref=i["quote_ref"],verdict="supported",reason="fixture") for i in rows])
        fn=Mock(side_effect=model)
        rows=json.loads(vc.review(fn,"",json.dumps(items),keys))
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertIn(keys[row["id"]].quote,row["quote"])
            self.assertNotIn("quote_ref",row)
        sent=json.loads(fn.call_args.args[1])
        for change in (dict(quote_ref="invalid"),dict(quote_ref=sent[1]["quote_ref"]),
                       dict(source_id="L9"),dict(claim="changed")):
            reply=json.loads(model("",json.dumps(sent)))[0] | change
            self.assertEqual(vc.review(Mock(return_value=json.dumps([reply])),"",json.dumps(items),keys),"[]")
        ctx=dict(rows[0],evidence=text)
        def context(prompt,payload):
            item=json.loads(payload)
            return json.dumps({k:item[k] for k in ("id","claim","source_id","quote_ref")})
        resolved=json.loads(vc.review(context,"",json.dumps(ctx),keys))
        self.assertEqual(resolved["quote"],ctx["quote"])
        replay=json.loads(model("",json.dumps(sent)))[0]
        invalid=json.loads(vc.review(Mock(return_value=json.dumps(replay)),"",json.dumps(ctx),keys))
        self.assertNotIn("quote",invalid)

    def test_direct_checklist_and_fallback(self):
        from unittest.mock import patch
        from travel_agent.schengen_agent import build_agent
        from langchain_core.messages import HumanMessage
        graph=build_agent(ask=fake,clauses=True)
        with patch("travel_agent.schengen_agent.worker.query",return_value=[]) as query:
            for country in ("挪威","荷兰","法国"):
                graph.invoke({"messages":[HumanMessage(content=country+"银行流水")]})
            query.assert_not_called()
            with patch("travel_agent.schengen_agent.history.checklist",return_value="changed"):
                graph.invoke({"messages":[HumanMessage(content="挪威银行流水")]})
            query.assert_called_once()

    def test_funding_scope(self):
        from travel_agent.visa_composer import clause_guidance
        docs={}
        attach("法国资金",docs,{})
        for role in ("在职","在读学生"):
            profile=dict(occupation=role,topics=["资金"],destination="FR")
            matches=vc.select("FR",docs,"资金",profile)
            ids={m.rule.key for m in matches}
            self.assertEqual("cn.employee" in ids,role=="在职")
            self.assertIn("cn.bank",ids)
            self.assertIn("未核实法国","".join(clause_guidance(profile,matches)))
        profile=dict(occupation="无业",topics=["资金"],destination="NO")
        self.assertIn("婚姻状况","".join(clause_guidance(profile,[])))
        profile.update(destination="NL",funding="父母出资")
        lines="".join(clause_guidance(profile,[]))
        self.assertNotIn("婚姻状况",lines)
        self.assertIn("能否替代",lines)

    def test_checklist_sections(self):
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        docs={"L1":dict(doc,text=checklist(doc),date="2024",verified_snapshot=True)}
        matches=vc.select("NO",docs,"材料",dict(occupation="在职"))
        lines=vc.display(matches)
        for heading in ("与你的申请条件相关","证件与照片","资金证明","行程与保障"):
            self.assertIn(heading,lines)
        self.assertCountEqual([l for l in lines if l.startswith("- ")],
                              ["- "+m.rule.claim()+" [L1]" for m in matches])

    def test_batch_context_isolation(self):
        from travel_agent.validation.repair import repair
        from travel_agent.validation.schemas import ValidationInput
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        docs={"L1":dict(doc,text=checklist(doc),date="2024",verified_snapshot=True)}
        matches=vc.select("NO",docs,"材料",{})[:2]
        raw,keys=vc.draft(matches,docs)
        data=ValidationInput.model_validate(raw)
        rows={k:dict(status="received",record=dict(claim=m.rule.claim(),source_id=m.sid,
              quote=data.evidence[m.sid],reason="fixture",verdict="supported")) for k,m in keys.items()}
        for mode in ("missing","duplicate","wrong","conflict","uncertain","ok"):
            def model(prompt,payload):
                items=json.loads(payload)["context_items"]
                replies=[dict(id=i["id"],claim=i["claim"],source_id=i["source_id"],
                              quote_ref=i["quote_ref"],reason="fixture",verdict="supported",
                              full_context_supports="yes") for i in items]
                if mode=="missing": replies.pop()
                if mode=="duplicate": replies.append(replies[1])
                if mode=="wrong": replies[1]["quote_ref"]=replies[0]["quote_ref"]
                if mode=="conflict": replies[1]["verdict"]="contradicted"
                if mode=="uncertain": replies[1]["full_context_supports"]="no"
                return json.dumps(replies[::-1])
            with self.subTest(mode=mode):
                calls=[]
                result=repair(data,rows,ask=lambda p,s:vc.review(model,p,s,keys),calls=calls,context_size=4)
                self.assertEqual(len(calls),1)
                self.assertEqual([i["id"] for i in result["kept"]],list(keys) if mode=="ok" else ["materials.0"])
                self.assertEqual(bool(result["blocked"]),mode=="conflict")

    def test_batch_isolation(self):
        from travel_agent.validation.workflow import validate
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        docs={"L1":dict(doc,text=checklist(doc),date="2024",verified_snapshot=True)}
        matches=vc.select("NO",docs,"资金",dict(age="未成年",alone=True))
        raw,keys=vc.draft(matches,docs)
        def model(prompt,payload):
            items=json.loads(payload)
            if not isinstance(items,list):
                return fake(prompt,payload)
            self.assertEqual(sum("evidence" in i for i in items),1)
            return json.dumps([dict(id=i["id"],claim=i["claim"],source_id=i["source_id"],
                                    quote_ref="bad" if i["id"]=="materials.0" else i["quote_ref"],
                                    verdict="supported",reason="fixture") for i in items])
        def review(prompt,payload):
            return vc.review(model,prompt,payload,keys)
        out=validate(raw,review,critical=list(keys),size=3)["internal"]
        self.assertEqual([i["id"] for i in out["result"]["kept"]],["materials.1"])
        self.assertEqual(out["batch"]["calls"][1]["ids"],["materials.0"])

    def test_applicability_batch(self):
        from travel_agent.profile_review import check_applicability
        from types import SimpleNamespace
        def model(prompt,payload):
            items=json.loads(payload)["items"]
            return json.dumps([dict(items[1],applicability="unknown"),
                               dict(items[0],applicability="applicable"),
                               dict(items[2],applicability="applicable"),
                               dict(items[2],applicability="not_applicable")])
        result=dict(kept=[dict(id=str(i),name=str(i),source_id="L1") for i in range(3)],pending=[],blocked=[])
        calls=[]
        check_applicability({},SimpleNamespace(evidence={"L1":"source"}),result,model,calls,1,3)
        self.assertEqual(len(calls),1)
        self.assertEqual([i["id"] for i in result["kept"]],["0"])
        self.assertEqual(result["applicability"],{"0":"applicable","1":"unknown","2":"budget_exhausted"})

    def test_pinned_list_context(self):
        from travel_agent.validation.repair import complete_quote
        doc=json.loads((ROOT/"approved.json").read_bytes())["NO-tourism"]
        text=checklist(doc)
        docs={"L1":dict(doc,text=text,date="2024",verified_snapshot=True)}
        for role in ("在读学生","无业","自由职业"):
            matches=vc.select("NO",docs,"资金",dict(occupation=role,age="成年"))
            self.assertEqual({m.rule.key for m in matches},{"no.bank","no.unemployed"} if role=="无业" else {"no.bank"})
        matches=vc.select("NO",docs,"资金",dict(age="未成年",alone=True))
        raw,keys=vc.draft(matches,docs)
        for key,m in keys.items():
            item=dict(id=key,claim=m.rule.claim(),evidence=raw["evidence"])
            row=dict(id=key,claim=m.rule.claim(),source_id="L1",verdict="supported",quote=" ".join(m.quote.split()))
            reply=vc.review(Mock(return_value=json.dumps([row])),"",json.dumps([item]),keys)
            full=json.loads(reply)[0]["quote"]
            self.assertIn(m.quote,full)
            self.assertTrue(complete_quote(text,full))
            for echo,ok in [(" ".join(full.split()),True),(full[:-1],False),(full+"例外",False)]:
                result=vc.review(Mock(return_value=json.dumps(dict(quote=echo))),"",json.dumps(dict(quote=full)),keys)
                self.assertEqual(json.loads(result)["quote"]==full,ok)

    def test_context(self):
        answer,row=self.run_case("荷兰流水",ask=fake,clauses=True)
        self.assertIn("deposit account",answer)
        self.assertEqual(row["published_clauses"],["nl.bank"])
        self.assertIn("context",row["phases"])
        self.assertEqual(row["kept_refs"],["L1"])

    def test_drop_exception(self):
        def partial(prompt,payload):
            data=json.loads(payload)
            if not isinstance(data,list):
                return fake(prompt,payload)
            item=data[0]
            return json.dumps([dict(id=item["id"],claim=item["claim"],source_id="L1",
                quote="You can do this by submitting bank statements from the last 3 months.",
                verdict="supported",reason="fixture")])
        answer,row=self.run_case("荷兰流水",ask=partial,clauses=True)
        self.assertEqual(row["published_clauses"],[])
        self.assertIn("已省略",answer)
        self.assertNotIn("3 个月",answer)

    def test_excluded(self):
        ask=Mock()
        for q in ("荷兰最新流水","挪威机票费用","意大利材料","法国最新材料"):
            answer,row=self.run_case(q,ask=ask,clauses=True)
            self.assertFalse(row.get("clause_candidates"))
        ask.assert_not_called()

    def test_role(self):
        docs={}
        attach("法国材料",docs,{})
        for profile in (None,dict(occupation="在读学生")):
            self.assertFalse(any(m.rule.occupation for m in vc.select("FR",docs,"材料",profile)))

        roles=[m.rule.key for m in vc.select("FR",docs,"材料",dict(occupation="在职")) if m.rule.occupation]
        self.assertEqual(roles,["cn.employee"])

    def test_role_output(self):
        from travel_agent.schengen_agent import build_agent
        from langchain_core.messages import HumanMessage
        graph=build_agent(search=lambda *_:[])
        for country,role,phrase in [("法国","在职","中国统一附件的在职条目"),("荷兰","退休","固定收入证明的彩色复印件")]:
            msg=HumanMessage(content=country+"材料",additional_kwargs={"applicant":{"occupation":role}})
            answer=graph.invoke({"messages":[msg]})["messages"][-1].content
            self.assertIn(phrase,answer)

    def test_profile_partition(self):
        from travel_agent.schengen_agent import build_agent
        from langchain_core.messages import HumanMessage
        graph=build_agent(search=lambda *_:[])
        for profile,expected in [
            ({},set()),
            (dict(occupation="在职"),{"no.employee"}),
            (dict(occupation="在读学生",age="未成年",alone=True),{"no.student","no.solo_minor"}),
            (dict(occupation="在读学生",age="未成年",alone=False),{"no.student"}),
            (dict(age="未成年"),set()),
            (dict(age="成年",alone=True),set()),
            (dict(age="未成年",alone="false"),set()),
        ]:
            with self.subTest(profile=profile),turn() as row:
                msg=HumanMessage(content="挪威材料",additional_kwargs={"applicant":profile})
                answer=graph.invoke({"messages":[msg]})["messages"][-1].content
                keys=set(row["published_clauses"])
                self.assertEqual(keys & {"no.employee","no.student","no.solo_minor"},expected)
                for key,word in [("no.employee","工作年限"),("no.student","学习情况说明"),("no.solo_minor","同意支付费用声明")]:
                    self.assertEqual(word in answer,key in expected)

    def test_applicability(self):
        from travel_agent.schengen_agent import build_agent
        from langchain_core.messages import HumanMessage
        graph=build_agent(search=lambda *_:[],ask=fake,clauses=True)
        message=HumanMessage(content="荷兰银行流水",additional_kwargs={"applicant":{"occupation":"退休"}})
        with turn() as row:
            answer=graph.invoke({"messages":[message]})["messages"][-1].content
        self.assertIn("applicability",row["phases"])
        self.assertNotIn("deposit account",answer)
        self.assertFalse(row["published_clauses"])

    def test_conflicting_modes(self):
        with self.assertRaises(ValueError):
            self.run_case("荷兰流水",clauses=True,ask=fake,snapshot=True)

    def test_country_scope(self):
        for q,expected,excluded in (
            ("荷兰护照要求","离开申根区后","旧护照"),
            ("挪威护照要求","旧护照","离开申根区后"),
            ("荷兰旅游保险","外交护照","往返预订"),
            ("挪威旅游保险","30,000","外交护照"),
            ("荷兰旅游照片","现场拍摄","4 × 5"),
            ("挪威旅游照片","不能修图","外部服务商"),
            ("荷兰旅游机票","无需已付款","签证颁发后"),
        ):
            with self.subTest(q=q):
                answer,row=self.run_case(q)
                self.assertIn(expected,answer)
                self.assertNotIn(excluded,answer)
                self.assertIn("历史",answer)
                self.assertEqual(row["model_calls"],0)
                self.assertEqual(len(row["published_clauses"]),1)
