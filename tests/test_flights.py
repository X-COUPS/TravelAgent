import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from travel_agent.flights import load_quotes, compare, Quotes
from travel_agent.visa_service import VisaService

FILE=Path(__file__).resolve().parents[1]/"flight_sample.json"
QUERY="北京 巴黎 里昂 2027-05-01 2027-05-07 2 6000"


class Flights(unittest.TestCase):
    def setUp(self):
        self.quotes=load_quotes(FILE)

    def test_example(self):
        reply=compare(self.quotes,None,QUERY)
        for token in ("模拟样例","全团 4700","全团 5800","130 分钟","节省 210 分钟","2027-05-08","座位不足"):
            self.assertIn(token,reply)
        self.assertNotIn("[D]",reply)
        self.assertLess(reply.index("[A] 全团"),reply.index("[B] 全团"))

    def test_order(self):
        reply=compare(self.quotes,None,QUERY+" 最快")
        self.assertLess(reply.index("[B] 全团"),reply.index("[A] 全团"))
        for flag in ("直飞","托运"):
            reply=compare(self.quotes,None,QUERY+" "+flag)
            self.assertIn("[B]",reply)
            self.assertNotIn("[A]",reply)

    def test_invalid(self):
        for change in ({"fare_cny":0},{"fare_cny":"111"},{"seats":-1},{"checked_bag":1},
                       {"currency":"USD"},{"outbound":[]},{"origin":"上海"}):
            data=json.loads(FILE.read_bytes())
            data["offers"][0].update(change)
            with self.assertRaises(ValueError):
                Quotes.model_validate_json(json.dumps(data))

    def test_connections(self):
        for change in ({"origin":"FRA"},{"depart":"2027-05-01T11:00+03:00"},
                       {"depart":"2027-05-01T13:30"},{"arrive":"2027-05-01T09:00+02:00"}):
            data=json.loads(FILE.read_bytes())
            data["offers"][0]["outbound"][1].update(change)
            with self.assertRaises(ValueError):
                Quotes.model_validate_json(json.dumps(data))

    def test_no_data(self):
        self.assertIn("未加载",compare(None,None,QUERY))
        for q in (QUERY.replace("6000","4000"),QUERY.replace("里昂","巴黎"),QUERY.replace("05-01","05-02")):
            self.assertIn("无法判断市场",compare(self.quotes,None,q))
        self.assertIn("只选",compare(self.quotes,None,QUERY+" 直飞 最多1次"))
        self.assertIn("请核对",compare(self.quotes,None,QUERY.replace(" 2 "," 0 ")))

    def test_route_state(self):
        service=VisaService(quotes=self.quotes)
        original=service.reply("/route 从北京出发去法国旅游7天，2027-05-01出发，2人，预算20000元，机票预算6000元；城市=巴黎、里昂")
        service.ask=Mock()
        first=service.reply("/flights")
        self.assertIn("推算",first)
        self.assertIn("15300",first)
        self.assertEqual(original,service.reply("/route"))
        service.reply("/edit 机票预算=4000")
        self.assertIn("超过预算",service.reply("/flights"))
        service.reply("/undo")
        self.assertEqual(first,service.reply("/flights"))
        service.reply("/reset")
        self.assertNotIn("[A]",service.reply("/flights"))
        service.ask.assert_not_called()

    def test_permutations(self):
        from itertools import permutations
        expected=compare(self.quotes,None,QUERY)
        for items in permutations(self.quotes.offers):
            actual=compare(self.quotes.model_copy(update={"offers":list(items)}),None,QUERY)
            self.assertEqual(expected,actual)
