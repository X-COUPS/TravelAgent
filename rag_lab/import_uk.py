"""仅静态解析两份公开资料定义。不会导入源项目或读取案件数据。"""
import ast
import json
from pathlib import Path
import sys


def read(path):
    nodes = ast.parse(path.read_text(encoding="utf-8-sig")).body
    return {(n.target if isinstance(n, ast.AnnAssign) else n.targets[0]).id: n.value
            for n in nodes if isinstance(n, (ast.Assign, ast.AnnAssign)) and
            isinstance(n.target if isinstance(n, ast.AnnAssign) else n.targets[0], ast.Name)}


def extract(root):
    src = root / "src/visa_agent"
    seed = read(src / "rules/seed.py")
    for group in ("VISITOR", "STUDENT", "SKILLED_WORKER", "GRADUATE"):
        route = ast.literal_eval(seed[group + "_PACK_ID"])
        for entry in seed[group + "_REQUIREMENTS"].elts:
            fields = {k.arg: ast.literal_eval(k.value) for k in entry.keywords}
            if fields.get("severity") == "transfer_human":
                continue
            yield dict(country="GB", route=route, key=fields["key"], title=fields["title"],
                       text=fields["description"], origin="rules/seed.py",
                       url=ast.literal_eval(seed[group + "_SOURCE_URL"]),
                       retrieved_on=ast.literal_eval(seed[group + "_SOURCE_RETRIEVED_ON"]))
    reply = read(src / "ai_capabilities/customer_reply.py")
    for i, entry in enumerate(reply["_VISITOR_FUNDS_SOURCES"].elts):
        fields = {k.arg: ast.literal_eval(reply[k.value.id] if isinstance(k.value, ast.Name)
                                         else k.value) for k in entry.keywords}
        yield dict(country="GB", route="standard_visitor", key=f"visitor_funds_{i}",
                   origin="ai_capabilities/customer_reply.py", retrieved_on=None, **fields)


if __name__ == "__main__":
    rows = list(extract(Path(sys.argv[1])))
    if not rows or any(not r["url"].startswith("https://www.gov.uk/") for r in rows):
        raise ValueError("Unexpected UK source")
    target = Path(__file__).with_name("uk_reference.json")
    target.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf8")
    print(len(rows), target)
