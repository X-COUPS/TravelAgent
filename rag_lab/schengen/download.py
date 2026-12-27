"""Download only explicitly registered public visa pages. No automatic redirects."""
import hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
EU = "https://home-affairs.ec.europa.eu/policies/schengen/visa-policy/applying-schengen-visa_en"
CODES = "AT BE BG HR CZ DK EE FI FR DE GR HU IS IT LV LI LT LU MT NL NO PL PT RO SK SI ES SE CH".split()
NAMES = "奥地利 比利时 保加利亚 克罗地亚 捷克 丹麦 爱沙尼亚 芬兰 法国 德国 希腊 匈牙利 冰岛 意大利 拉脱维亚 列支敦士登 立陶宛 卢森堡 马耳他 荷兰 挪威 波兰 葡萄牙 罗马尼亚 斯洛伐克 斯洛文尼亚 西班牙 瑞典 瑞士".split()


def fetch(pair):
    code,url = pair
    info = dict(country=code,url=url,retrieved_at=datetime.now(timezone.utc).isoformat())
    try:
        with requests.get(url,timeout=(6,18),allow_redirects=False,stream=True) as res:
            info["status"]=res.status_code
            if res.is_redirect:
                return dict(info, redirect=res.headers["Location"])
            if res.status_code!=200 or "text/html" not in res.headers.get("Content-Type",""):
                return info
            buf=bytearray()
            for part in res.iter_content(65536):
                buf.extend(part)
                if len(buf)>6000000:
                    return dict(info,error="oversize")
        html=BeautifulSoup(bytes(buf),"html.parser")
        info["title"]=html.title.get_text(strip=True) if html.title else ""
        body=html.select_one("main, [role=main]") or html.body
        for el in body.select("script,style,svg,nav,footer,form,iframe,noscript,button,header"):
            el.decompose()
        text="\n".join(" ".join(line.split()) for line in body.get_text(" ",strip=True).splitlines() if line.strip())
        info["size"]=len(text)
        if text:
            sha=hashlib.sha256(text.encode()).hexdigest()
            info["sha256"]=sha
            (ROOT/"snapshots"/(sha+".txt")).write_bytes(text.encode())
    except Exception as e:
        info["error"]=type(e).__name__
    return info


if __name__=="__main__":
    (ROOT/"snapshots").mkdir(exist_ok=True)
    name=sys.argv[1] if len(sys.argv)>1 else "official"
    if name not in {"official","alternate","consular","agency","extra","more","tourism","entry"}:
        raise ValueError("unknown registry")
    registry=ROOT/(name+".json")
    targets=json.loads(registry.read_text(encoding="utf-8-sig"))
    if any(urlsplit(url).scheme != "https" for url in targets.values()):
        raise ValueError("HTTPS required")
    with ThreadPoolExecutor(6) as pool:
        results=list(pool.map(fetch,targets.items()))
    (ROOT/(name+".log.json")).write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
