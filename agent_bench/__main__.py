"""python -m agent_bench; network is opt-in. Reports never contain prompts or evidence."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
from .common import ROOT


def render(report):
    lines=["# TravelAgent 评测", "", "运行模式 "+report["mode"]+" · "+report["utc"],""]
    def section(label,scores):
        for name,values in scores.items():
            if isinstance(values,dict):
                lines.extend(["## "+label+" / "+name,"","| 指标 | 数值 |","|---|---:|"])
                for k,v in values.items():
                    if isinstance(v,dict):
                        continue
                    lines.append(f"| {k} | {v if v is not None else '未取得'} |")
                lines.append("")
                section(name,values)
    for key,data in report["runs"].items():
        section(key,{"总体":data["summary"]} if key=="challenge" else data["summary"])
        if key=="dialogue":
            for group,rows in data["details"].items():
                if rows:
                    lines.append(group+" 未通过编号 "+("、".join(r["id"] for r in rows if not r["ok"]) or "无"))
        if key=="rag":
            lines.append("历史选择题不等同于开放问答。validated 与 hybrid 共享草稿，不能重复累加费用。")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p=argparse.ArgumentParser(description="默认仅运行本地状态与多轮评测。")
    p.add_argument("--suite",choices=("dialogue","rag","challenge"),default="dialogue")
    p.add_argument("--sample",action="store_true",help="固定24条状态子集，多轮及意图不抽样")
    p.add_argument("--paid",action="store_true",help="允许真实模型调用，可能产生费用")
    args=p.parse_args(argv)
    if args.sample and args.suite!="dialogue":
        p.error("--sample 仅适用于 dialogue")
    if args.suite=="challenge" and not args.paid:
        p.error("对抗复核需要 --paid")
    ask=None
    if args.paid:
        from travel_agent.schengen_agent import configured_ask
        ask=configured_ask(18)
    if args.suite=="dialogue":
        from .dialogue import run
        data=run(ask,args.sample)
    elif args.suite=="rag":
        from .common import retrieval_suite
        data=retrieval_suite(ask)
    else:
        from .common import rag_rows
        from .ablation import challenge
        data=challenge(rag_rows(),ask)
    now=datetime.now(timezone.utc)
    mode="DeepSeek" if ask else "offline"
    report=dict(version=1,utc=now.isoformat(),mode=mode,sample=args.sample,runs={args.suite:data})
    directory=ROOT/"agent_bench"/"runs"
    directory.mkdir(exist_ok=True)
    base=directory/(now.strftime("%Y%m%dT%H%M%S%f")+"-"+mode+"-"+args.suite)
    base.with_suffix(".json").write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
    base.with_suffix(".md").write_text(render(report),"utf8")
    print(json.dumps(data["summary"],ensure_ascii=False,indent=2))
    print(base.with_suffix(".md"))


if __name__=="__main__":
    main()
