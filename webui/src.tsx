import Serp, { Shortlist } from "./Serp";
import Calendar from "./Calendar";
import PersonalChecklist from "./PersonalChecklist";
import React, { useState as state, useEffect as effect, useRef } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import {
  Compass,
  House,
  MessagesSquare,
  BookOpenCheck,
  Plane,
  MapPinned,
  Hotel,
  Bell,
  Map,
  FileText,
  Plus,
  Trash2,
  Settings2,
  PanelRight,
  ArrowUp,
  Square,
  Copy,
  RotateCcw,
  X,
  Menu,
  ArrowRight,
  ChevronRight,
  Clock3,
  SlidersHorizontal,
  Sun,
  Moon,
  Terminal,
  Check,
  Globe2,
  Route,
} from "lucide-react";
import "./style.css";

const pages = [
  "首页",
  "AI 对话",
  "签证咨询",
  "航班比价",
  "行程规划",
  "酒店",
  "价格监测",
  "地图",
  "旅行报告",
];
const icons = [
  House,
  MessagesSquare,
  BookOpenCheck,
  Plane,
  MapPinned,
  Hotel,
  Bell,
  Map,
  FileText,
];
const examples = [
  "法国旅游签证需要哪些材料？",
  "/route 从北京出发去法国旅游7天，2027-05-01出发，2人，预算20000元，机票预算6000元；城市=巴黎、里昂；偏好=艺术、美食",
  "/flights 北京 巴黎 里昂 2027-05-01 2027-05-07 2 6000",
];
const api = async (path = "", method = "GET", body?: any) => {
  const r = await fetch("/api/chats" + path, {
    method,
    headers: { "X-Travel": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const d = await r.json();
  if (!r.ok) throw Error(d.error || "请求失败");
  return d;
};
const specs: any = {
  origin: ["出发地"],
  destination: ["目的地"],
  departure: ["出发日期", "date"],
  return_date: ["返程日期", "date"],
  stay_days: ["旅行天数", "number"],
  travelers: ["旅行人数", "number"],
  budget_cny: ["总预算 · 元", "number"],
  flight_budget_cny: ["机票预算 · 元", "number"],
  purpose: ["旅行目的", ["旅游", "其他"]],
  nationality: ["国籍"],
  passport: ["护照类型", ["中国普通护照", "其他"]],
  residence: ["常住地", ["中国大陆", "其他"]],
  application: ["申请地", ["中国大陆", "其他"]],
  age: ["年龄类别", ["成年", "未成年"]],
  occupation: ["职业身份", ["在读学生", "在职", "退休", "自由职业", "无业"]],
  funding: ["出资方式", ["自费", "父母出资", "他人资助"]],
  alone: ["独自出行", ["true", "false"]],
};
const tr = (v: any) =>
  String(v) === "true" ? "是" : String(v) === "false" ? "否" : v;
function Panel({ c, countries, patch, close, busy }: any) {
  const [tab, T] = state(0),
    [changes, C] = state<any>({}),
    [editing, E] = state(false);
  effect(() => {
    C({});
    E(false);
  }, [c?.version]);
  const keys = Object.keys(specs).slice(tab ? 9 : 0, tab ? undefined : 9);
  const vals = {
    ...c?.trip,
    ...c?.profile,
    nationality: c?.nationality,
    ...changes,
  };
  const cancel = () => {
    C({});
    E(false);
  };
  return (
    <aside className="right">
      <div className="bar">
        <b>旅行信息</b>
        <button onClick={close}>
          <X />
        </button>
      </div>
      <div className="tabs">
        {["行程", "申请人"].map((v, i) => (
          <button
            key={v}
            className={tab === i ? "on" : ""}
            onClick={() => {
              T(i);
              cancel();
            }}
          >
            {v}
          </button>
        ))}
      </div>
      <div className="fields">
        {keys.map((k) => {
          const [name, type] = specs[k],
            v = vals[k] ?? "",
            opts =
              k === "destination"
                ? countries
                : Array.isArray(type)
                  ? Object.fromEntries(type.map((x) => [x, tr(x)]))
                  : null;
          const props = {
            value: v,
            onChange: (e: any) =>
              C({ ...changes, [k]: e.target.value || null }),
          };
          return (
            <label key={k}>
              {name}
              {editing ? (
                opts ? (
                  <select {...props}>
                    <option value="">未填写</option>
                    {Object.keys(opts).map((x) => (
                      <option key={x} value={x}>
                        {opts[x]}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input {...props} type={type || "text"} />
                )
              ) : (
                <strong>{opts?.[v] || tr(v) || "未填写"}</strong>
              )}
            </label>
          );
        })}
      </div>
      {editing ? (
        <>
          <p className="muted">
            保存会清除待确认修改。独立路线保留，需在行程页重新应用。
          </p>
          <div className="row">
            <button onClick={cancel}>取消</button>
            <button
              onClick={() => C(Object.fromEntries(keys.map((k) => [k, null])))}
            >
              重置
            </button>
            <button
              className="primary"
              disabled={busy}
              onClick={async () => {
                if (await patch({ fields: changes })) cancel();
              }}
            >
              确认
            </button>
          </div>
        </>
      ) : (
        <button
          className="outline wide"
          onClick={() => E(true)}
          disabled={busy}
        >
          <SlidersHorizontal />
          修改信息
        </button>
      )}
      {tab === 1 && (
        <>
          <p className="muted">
            国籍仅用于记录。签证咨询限中国普通护照、中国大陆常住及递交。请勿填写证件号码。
          </p>
          <div className="note">{c?.clarify || "暂无待补充的信息"}</div>
        </>
      )}
      {!tab && (
        <div className="note">
          <Compass /> 规划提示
          <p>
            先确认目的地与出发时间，再安排路线和预算。独立路线保存在行程规划页。
          </p>
        </div>
      )}
    </aside>
  );
}
function Answer({ text }: { text: string }) {
  return (
    <div className="answer">
      <Markdown
        components={{
          img: () => null,
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          ),
        }}
      >
        {text.replace(/\n/g, "  \n")}
      </Markdown>
    </div>
  );
}
function Visa({ c, countries, patch, send, busy }: any) {
  const page=c.visaPage || {};
  const at=(key:string) => c.messages[page[key]];
  const latest=at("latest");
  const list=at("list")?.visaReport;
  const process=at("process")?.visaReport;
  const official=at("official");
  const isProcess=latest && c.profile.topics?.includes("办理流程") && c.profile.topics.length===1;
  const items:any[]=list?.materials || [];
  const reports=[...new Set([latest?.visaReport,list,process,at("timing")?.visaReport,official?.visaReport].filter(Boolean))];
  const [section, S] = state("材料清单");
  const [choice, choose] = state("");
  const mostRecent=c.messages.at(-1);
  const feedback=mostRecent && mostRecent!==at("list") && mostRecent!==at("timing") && !(isProcess && mostRecent===latest && process?.procedures.length) && c.messages.length > (c.invalidated || 0)
    ? mostRecent.visaAnswer || mostRecent.answer : null;
  const country=countries[c.profile.destination];
  effect(()=>{
    if (mostRecent?.visaReport && mostRecent===at("timing")) S("费用与时间");
    else if (mostRecent===latest && isProcess) S("办理流程");
    else if (mostRecent?.visaReport || !latest) S("材料清单");
    document.querySelector(".scroll")?.scrollTo(0,0);
  },[mostRecent?.q,c.messages.length]);
  const sourceLabel=(src:any) => src.navigation_only ? src.label+" · 官网入口，本轮未读取" : src.label+" · "+(src.live ? "当次网页 " : "历史快照 ")+(src.date || "日期未知")+(src.document_date ? " · 文档日期 "+src.document_date : "");
  const entry=(item:any,report:any) => (
    <details className="visaRefs">
      <summary>{item.status==="locator" ? "原文线索" : item.status==="historical" ? "历史条款" : "当次来源支持"} · 查看依据</summary>
      {item.refs.map((id:string) => {
        const src=report.sources[id];
        return <a key={id} target="_blank" rel="noreferrer" href={src.url}>[{id}] {sourceLabel(src)} ↗</a>;
      })}
    </details>
  );
  return (
    <>
      <h1>{country ? country+" · 签证咨询" : "签证咨询"}</h1>
      {country && <p className="muted">{[c.profile.purpose,c.profile.days && c.profile.days+"天",c.profile.occupation,c.profile.funding].filter(Boolean).join(" · ")}</p>}
      {feedback && <section aria-live="polite" className="visaFeedback">
        <strong>本轮回复</strong>
        <Answer text={feedback}/>
      </section>}
      {!country && <p className="muted">当前仅支持部分申根目的地。在下方选择国家，或直接输入你的签证问题。</p>}
      {list?.guidance?.map((line:string)=><p key={line} className="visaAdvice">{line}</p>)}
      {reports.some(r=>Object.values(r.sources).some((src:any)=>!src.live && !src.navigation_only)) &&
        <p className="note">历史资料仅供查找和准备，不代表现行政策或个人必交清单。勾选只记录准备进度。</p>}
      {[...new Set<string>(reports.flatMap(r=>r.warnings))].map(w=><p key={w} className="note">{w}</p>)}
      {section!=="材料清单" && section!=="个人 PDF" && items.length>0 &&
        <button className="outline" onClick={()=>S("材料清单")}>材料准备进度 {c.checks.length} / {items.length}</button>}
      <div className="row wrap">
        {["材料清单", "个人 PDF", "办理流程", "费用与时间", "官方来源"].map((x) => (
          <button
            className={section === x ? "primary" : "outline"}
            key={x}
            onClick={() => S(x)}
          >
            {x}
          </button>
        ))}
      </div>
      <section>
        <h3>{section==="个人 PDF"?"个人材料清单":section}</h3>
        {section === "个人 PDF" && <PersonalChecklist
          key={JSON.stringify([c.id,c.profile,c.nationality])}
          {...{c,country,busy,patch}} gaps={list?.gaps || []} />}
        {section === "材料清单" && (
          <>
            {at("retained") && <p className="note">上次查询未取得新清单。下方保留此前的参考和勾选记录，请勿作为最新要求。</p>}
            {c.personal && <button className="outline" onClick={()=>S("个人 PDF")}>个人清单进度 {c.personal.done.length} / {Object.keys(c.personal.items).length} · 查看</button>}
            {!!list?.gaps?.length && <div className="note">
              <strong>历史参考尚未单列</strong>
              <p>{list.gaps.join("、")}</p>
              这些类别不代表一定要交，也不计入下方参考进度。
              {!c.personal && <p><button className="outline" onClick={()=>S("个人 PDF")}>导入个人清单 PDF</button></p>}
            </div>}
            {items.length > 0 ? (
              <>
                <p>
                  准备进度 {items.filter((_, i) => c.checks.includes(i)).length}{" "}
                  / {items.length}
                </p>
                {items.map((x, i) => (
                  <div className="visaItem" key={x.key}>
                  <label className="task">
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={c.checks.includes(i)}
                      onChange={(e) =>
                        patch({
                          checks: e.target.checked
                            ? [...c.checks, i]
                            : c.checks.filter((j) => j !== i),
                        })
                      }
                    />
                    <span>{x.name}</span>
                  </label>
                  {entry(x,list)}
                  </div>
                ))}
              </>
            ) : (
              country ? <div>
                {c.visaCatalogued===false ? <p>暂无{country}签证正文。可导入官方清单，在本地逐项核对。</p>
                  : list ? <p>本轮没有可列出的材料，请查阅官方来源或导入个人清单。</p>
                  : c.clarify ? <p>可在下方对话框补充申请条件。</p> : <p>点击查询，按当前资料生成材料参考。</p>}
                {!c.personal && <button className="outline" onClick={()=>S("个人 PDF")}>导入个人清单 PDF</button>}
              </div> :
              <select aria-label="签证目的地" value={choice} disabled={busy} onChange={e=>choose(e.target.value)}>
                <option value="">请选择目的地</option>
                {Object.keys(countries).map(code=><option key={code} value={code}>{countries[code]}</option>)}
              </select>
            )}
            <button
              className="outline"
              disabled={busy || c.visaCatalogued===false || (!country && !choice)}
              onClick={() => send(country ? "查询签证申请材料" : countries[choice]+"签证申请材料")}
            >
              查询材料 <ArrowRight />
            </button>
          </>
        )}
        {section === "官方来源" && (
          reports.some(r=>Object.keys(r.sources).length) ?
            Array.from(new globalThis.Map<string,any>(reports.flatMap(r=>Object.values(r.sources).map((src:any)=>[src.url+src.date,src] as const))).values())
              .map(src=><details key={src.url+src.date}>
                <summary>{sourceLabel(src)}</summary>
                <a target="_blank" rel="noreferrer" href={src.url}>{src.url}</a>
              </details>) : "本轮暂无官方引用。")}
        {section === "办理流程" && (
          process?.procedures.length ? <ol>{process.procedures.map((x:any)=><li className="visaItem" key={x.key}>{x.name}{entry(x,process)}</li>)}</ol> :
            <><p>本轮暂无可核实的办理流程。</p>
            {country && c.visaCatalogued && !isProcess && <button className="outline" disabled={busy} onClick={()=>send("签证办理流程是什么？")}>查询办理流程</button>}</>)}
        {section === "费用与时间" && c.visaOnline && country && c.profile.purpose==="旅游" && (c.profile.days || 0)<=90 &&
          <p><button className="outline" disabled={busy} onClick={()=>{
            if (confirm("将访问欧盟官网，法国在中国大陆递交时还会访问法国在华指引。不发送个人资料，不调用付费模型。继续吗？"))
              send("联网核对签证费用和办理时间",false,false,true)
          }}>联网核对费用与时间</button></p>}
        {section==="费用与时间" && official && official!==at("timing") &&
          <div className="note"><strong>上次官网核对记录 · 本轮未更新</strong><Answer text={official.answer}/></div>}
        {section === "费用与时间" && (
          at("timing") ? <Answer text={at("timing").visaAnswer || at("timing").answer}/> :
            "暂无费用或办理时间查询结果，请向官方受理机构核对。")}
        {(process?.wizard || list?.wizard) && <p><a target="_blank" rel="noreferrer"
          href={process?.wizard || list?.wizard}>打开 France-Visas 签证助手核对个人清单 ↗</a></p>}
      </section>
      {latest && section!=="费用与时间" && <details className="visaOriginal">
        <summary>咨询原文与待核实事项</summary>
        <Answer text={latest.visaAnswer || latest.answer}/>
      </details>}
      {!latest && !feedback && country && c.visaCatalogued && c.clarify && <Answer text={c.clarify}/>}
    </>
  );
}
function Flights({ c, send, busy, patch }: any) {
  const [f, F] = state([
    "北京",
    "巴黎",
    "里昂",
    "2027-05-01",
    "2027-05-07",
    "2",
    "6000",
  ]);
  const [flags, G] = state<string[]>([]);
  const msg = c.messages
    .slice(c.invalidated)
    .filter((m) => m.kind === "flight_compare")
    .at(-1);
  const lines = (msg?.answer || "").split("\n");
  const [fromRoute, R] = state(false);
  const [calendar, setCalendar] = state(0);
  return (
    <>
      <h1>航班比价</h1>
      <div className="tabs" style={{ flexWrap: "wrap" }}>
        <button
          className={!calendar ? "on" : ""}
          onClick={() => setCalendar(0)}
        >
          路线比价
        </button>
        <button
          className={calendar === 1 ? "on" : ""}
          onClick={() => setCalendar(1)}
        >
          日期比价与在线搜索
        </button>
        <button
          className={calendar === 2 ? "on" : ""}
          onClick={() => setCalendar(2)}
        >
          跨平台比价
        </button>
        <button
          className={calendar === 3 ? "on" : ""}
          onClick={() => setCalendar(3)}
        >
          Google 航班
        </button>
      </div>
      {calendar === 3 ? (
        <Serp
          chatId={c.id}
          saved={c.savedFlights || []}
          patch={patch}
          key={c.id}
          trip={c.trip}
          route={c.routeArgs}
        />
      ) : calendar ? (
        <Calendar
          key={c.id + ":" + calendar}
          market={calendar === 2}
          trip={c.trip}
          route={c.routeArgs}
        />
      ) : (
        <>
          <p className="badge">模拟报价 · 不代表实际航班与库存</p>
          <section>
            <label className="task">
              <input
                type="checkbox"
                checked={fromRoute}
                onChange={(e) => R(e.target.checked)}
              />
              按已生成的路线查询
            </label>
            {!fromRoute && (
              <div className="form">
                {[
                  "出发城市",
                  "到达城市",
                  "返程出发城市",
                  "出发日期",
                  "返程日期",
                  "人数",
                  "全团上限 · 元",
                ].map((n, i) => (
                  <label key={i}>
                    {n}
                    <input
                      type={i < 3 ? "text" : i < 5 ? "date" : "number"}
                      value={f[i]}
                      onChange={(e) =>
                        F(f.map((x, j) => (i === j ? e.target.value : x)))
                      }
                    />
                  </label>
                ))}
              </div>
            )}
            <div className="row wrap">
              {["直飞", "托运", "最快"].map((k) => (
                <label key={k}>
                  <input
                    type="checkbox"
                    checked={flags.includes(k)}
                    onChange={(e) =>
                      G(
                        e.target.checked
                          ? [...flags, k]
                          : flags.filter((x) => x !== k),
                      )
                    }
                  />
                  {k === "最快" ? "最快优先（默认最低价）" : k}
                </label>
              ))}
              <button
                className="primary"
                disabled={busy || (!fromRoute && f.some((x) => !x.trim()))}
                onClick={() =>
                  send(
                    ["/flights", ...(fromRoute ? [] : f), ...flags].join(" "),
                  )
                }
              >
                比较报价
              </button>
            </div>
          </section>
          {msg ? (
            <section>
              <h3>上次查询结果</h3>
              <p className="muted">修改条件或路线后请重新比较。</p>
              {lines.map((l, i) =>
                /^(去程 |回程 )/.test(l) ? (
                  <details key={i}>
                    <summary>{l.slice(0, 2)}航段与转机</summary>
                    {l}
                  </details>
                ) : (
                  <p className={l.startsWith("[") ? "fare" : ""} key={i}>
                    {l}
                  </p>
                ),
              )}
            </section>
          ) : (
            <p>已填入示例条件，点击比较报价开始。</p>
          )}
        </>
      )}
    </>
  );
}
function Timeline({ c, send, busy }: any) {
  const [city, C] = state("全部"),
    [arg, A] = state(""),
    [edit, E] = state(false);
  const lines: string[] = c.route.split("\n"),
    days = lines.filter((x) => /^第\d+天/.test(x));
  const name = (x: string) => x.split("｜")[0].split(" · ").at(-1);
  return (
    <>
      <h1>行程规划</h1>
      <section>
        <div className="row wrap">
          <button
            className="outline"
            disabled={busy}
            onClick={() => send("/route current")}
          >
            使用旅行信息
          </button>
          {c.flightRoute && (
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                if (
                  !c.route ||
                  confirm("将用已选航班生成单城路线，可撤销。继续吗？")
                )
                  send(c.flightRoute);
              }}
            >
              按已选航班规划
            </button>
          )}
          <button disabled={busy} onClick={() => send(examples[1])}>
            体验法国双城
          </button>
          {c.route && (
            <button disabled={busy} onClick={() => send("/undo")}>
              <RotateCcw />
              撤销
            </button>
          )}
        </div>
        <div className="row">
          <select
            value={edit ? "edit" : "new"}
            onChange={(e) => E(e.target.value === "edit")}
          >
            <option value="new">新建</option>
            <option value="edit">修改</option>
          </select>
          <input
            style={{ flex: 1 }}
            value={arg}
            onChange={(e) => A(e.target.value)}
            placeholder={
              edit ? "节奏=轻松；偏好=自然" : "去法国旅游7天；城市=巴黎、里昂"
            }
          />
          <button
            className="primary"
            disabled={busy || !arg}
            onClick={() => send((edit ? "/edit " : "/route ") + arg)}
          >
            应用
          </button>
        </div>
        {c.budget?.selected && (
          <div className="note">
            已选择历史航班报价，按匹配的单城路线预览。{c.budget.note}
          </div>
        )}
        <p className="muted">
          路线独立保存。右侧行程有变化时，点击“使用旅行信息”重新规划。
        </p>
        <details>
          <summary>城市、节奏与修改格式</summary>巴黎、里昂 / 阿姆斯特丹、鹿特丹
          / 奥斯陆、卑尔根。3–14
          天。修改示例：城市=巴黎4天、里昂3天；偏好=艺术、美食；节奏=标准；预算=20000
        </details>
      </section>
      {c.messages.at(-1)?.kind === "itinerary" &&
        !c.messages.at(-1)?.renderedRoute &&
        c.messages.at(-1)?.answer !== c.route && (
          <div className="note">{c.messages.at(-1).answer}</div>
        )}
      {c.route && (
        <section>
          {lines
            .filter((x) => !days.includes(x))
            .map((x, i) => (
              <p key={i}>{x}</p>
            ))}
          <div className="row wrap">
            {["全部", ...new Set(days.map(name))].map((x) => (
              <button
                key={x}
                className={city === x ? "primary" : "outline"}
                onClick={() => C(x)}
              >
                {x}
              </button>
            ))}
          </div>
          {days
            .filter((d) => city === "全部" || name(d) === city)
            .map((d) => (
              <div className="day" key={d}>
                <b>{d.split("｜")[0]}</b>
                <p>{d.split("｜")[1]}</p>
              </div>
            ))}
        </section>
      )}
    </>
  );
}

const labels: any = {
  turn: "开始处理",
  "model.interpret": "理解需求",
  "model.semantic": "复核申请条件",
  "model.scope": "核对预算条件",
  task_plan: "拆解旅行任务",
  task_visa: "核对签证条件",
  task_flight: "整理航班草稿",
  task_route: "安排每日路线",
  task_hotel: "检查住宿服务",
  task_budget: "核算预算",
  task_check: "汇总与核对",
  consultation: "分析咨询条件",
  retrieval: "检索本地资料",
  itinerary: "编排行程",
  flight_saved: "比较已保存的航班",
  flight_draft: "整理航班查询条件",
  flight_compare: "比较航班",
  plan: "计算预算",
  validation: "校验依据",
  "refresh.eu_schengen": "读取欧盟官网",
  "refresh.france_china": "读取法国在华指引",
};
function App() {
  const [list, L] = state<any[]>([]),
    [countries, K] = state({}),
    [c, D] = state<any>(null),
    [page, P] = state(0);
  const [q, Q] = state(""),
    [busy, B] = state(false),
    [understand, setUnderstand] = state(false),
    [progress, H] = state<string[]>([]),
    [err, Err] = state(""),
    [debug, J] = state(false),
    [settings, S] = state(false),
    [dark, M] = state(localStorage.theme === "dark");
  const [left, U] = state(false),
    [right, V] = state(window.innerWidth > 1100),
    [copy, Y] = state(-1);
  effect(() => {
    const closeOnCompact = () => {
      if (window.innerWidth <= 1100) V(false);
    };
    window.addEventListener("resize", closeOnCompact);
    return () => window.removeEventListener("resize", closeOnCompact);
  }, []);
  const ctrl = useRef<AbortController | null>(null),
    bottom = useRef<HTMLDivElement>(null),
    last = useRef<any>(null);
  const alert = (e: any) => Err(e.message || "无法连接本地服务");
  async function refresh() {
    const r = await api();
    L(r.chats);
    K(r.countries);
    return r.chats;
  }
  async function open(id?: string, p = 1) {
    if (busy) return;
    B(true);
    Err("");
    Q("");
    U(false);
    H([]);
    last.current = null;
    setUnderstand(false);
    try {
      const selected = await api(id ? "/" + id : "", id ? "GET" : "POST");
      sessionStorage.activeChat = selected.id;
      D(selected);
      P(p);
      await refresh();
    } catch (e) {
      alert(e);
    } finally {
      B(false);
    }
  }
  effect(() => {
    refresh()
      .then((rows) =>
        open(
          rows.find((r) => r.id === sessionStorage.activeChat)?.id ||
            rows[0]?.id,
          sessionStorage.visaChat && rows.some(r=>r.id===sessionStorage.activeChat && r.id===sessionStorage.visaChat) ? 2 : 0,
        ),
      )
      .catch(alert);
  }, []);
  effect(() => {
    if (c) sessionStorage.visaChat = page===2 ? c.id : "";
    document.querySelector(".scroll")?.scrollTo(0, 0);
  }, [page, c?.id]);
  effect(() => {
    if (page === 1) bottom.current?.scrollIntoView({ block: "end" });
  }, [c, page, busy]);
  async function remove(id: string) {
    if (busy || !confirm("删除此会话及其所有记录？")) return;
    try {
      await api("/" + id, "DELETE");
      const rows = await refresh();
      if (c.id === id) await open(rows[0]?.id, 0);
    } catch (e) {
      alert(e);
    }
  }
  async function patch(body: any) {
    if (busy) return false;
    B(true);
    Err("");
    try {
      D(await api("/" + c.id, "PATCH", { version: c.version, ...body }));
      return true;
    } catch (e) {
      alert(e);
      return false;
    } finally {
      B(false);
    }
  }
  function nav(n: number) {
    P(n);
    U(false);
    S(false);
    if (window.innerWidth < 1100) V(false);
  }
  async function send(text: string, retry = false, assist = understand && !!c?.assist, online = false) {
    if (!text.trim() || busy || !c) return;
    last.current = online ? null : { text, retry };
    B(true);
    H([]);
    Err("");
    if (q.trim() === text.trim()) Q("");
    if (page === 0)
      nav(text.startsWith("/route") ? 4 : text.startsWith("/flights") ? 3 : 1);
    const ac = new AbortController();
    ctrl.current = ac;
    try {
      const res = await fetch("/api/chats/" + c.id + "/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Travel": "1" },
        body: JSON.stringify({ text, version: c.version, retry, assist, online }),
        signal: ac.signal,
      });
      if (!res.ok) throw Error((await res.json()).error);
      const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "",
        done = false;
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buf += chunk.value;
        const frames = buf.split("\n\n");
        buf = frames.pop()!;
        for (const frame of frames) {
          const d = JSON.parse(frame.slice(6));
          if (d.error) throw Error(d.error);
          if (d.stage) H((v) => [...v, d.stage]);
          if (d.done) {
            D(d.done);
            done = true;
            last.current = null;
            if (text.trim() === "/reset") setUnderstand(false);
          }
        }
      }
      if (!done) throw Error("连接中断，请刷新后检查会话");
      await refresh();
    } catch (e: any) {
      if (ac.signal.aborted) {
        Err("已停止生成");
        Q(text);
      } else alert(e);
    } finally {
      ctrl.current = null;
      B(false);
    }
  }
  async function stop() {
    const ac = ctrl.current;
    if (!ac) return;
    try {
      await api("/" + c.id + "/cancel", "POST", {});
    } catch {}
    ac.abort();
  }
  const chat = c?.messages || [],
    visa = chat
      .slice(c?.invalidated)
      .filter((m) => m.kind === "consultation")
      .at(-1);
  const shortlist = c && (
    <Shortlist
      saved={c.savedFlights}
      budget={c.budget}
      weights={c.weights}
      total={c.trip.budget_cny}
      busy={busy}
      patch={patch}
      compare={() => {
        nav(1);
        send("比较已保存的航班备选");
      }}
    />
  );
  const composer = (
    <div className={page===2 ? "composer visaComposer" : "composer"}>
      {(page === 1 || (page === 2 && c?.assist)) && (
        <div className="row wrap">
          {page === 1 && c?.canResume && !chat.at(-1)?.lookup && (
            <button disabled={busy} onClick={() => send("继续查机票")}>
              继续查机票
            </button>
          )}
          {page === 1 && visa && chat.at(-1)?.kind !== "consultation" && (
            <button disabled={busy} onClick={() => send("继续签证")}>
              继续签证
            </button>
          )}
          {page === 1 && c?.route && (
            <button disabled={busy} onClick={() => send("继续行程")}>
              继续行程
            </button>
          )}
          {page === 1 && c && (
            <button disabled={busy} onClick={() => send("/bundle")}>
              汇总当前旅行方案
            </button>
          )}
          {c?.assist && (
            <button
              disabled={busy}
              aria-pressed={understand}
              onClick={() => {
                if (understand || confirm(
                  "本会话后续消息可将当前输入、行程和申请字段及追问项发给 DeepSeek 理解，可能计费。请勿输入个人标识。切换会话或刷新后关闭。",
                )) setUnderstand(!understand);
              }}
            >
              {understand ? "模型理解已开启 · 关闭" : "开启模型理解"}
            </button>
          )}
        </div>
      )}
      <textarea
        aria-label="旅行需求"
        disabled={busy && !ctrl.current}
        value={q}
        maxLength={1500}
        placeholder={
          page === 2
            ? "补充申请信息，或询问签证材料…"
            : "想去哪里？告诉我你的出发地、天数和预算…"
        }
        onChange={(e) => Q(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            send(q);
          }
        }}
      />
      <div className="bar">
        <span className="muted">
          <Globe2 /> {understand && c?.assist ? "DeepSeek 理解已开启 · 可能计费" : "默认本地处理 · 联网需确认"}
        </span>
        <button
          aria-label={busy ? "停止生成" : "发送"}
          className="primary send"
          disabled={busy ? !ctrl.current : !q.trim()}
          onClick={() => (busy ? stop() : send(q))}
        >
          {busy ? <Square /> : <ArrowUp />}
        </button>
      </div>
    </div>
  );
  const title = pages[page];
  const reserved = [
    ["hotels", "入住城市、日期、人数与房间数", "酒店报价、房型与取消政策"],
    ["alerts", "航线、日期与价格阈值", "航线价格跟踪和通知"],
    ["map", "出发地、城市与每日路线", "景点位置与交通路线"],
    ["report", "已确认的行程与预算", "行程与费用汇总导出"],
  ];
  const placeholder = reserved[page - 5];
  return (
    <div className={"shell " + (dark ? "dark" : "")}>
      {left && <div className="shade" onClick={() => U(false)} />}
      <aside className={"left " + (left ? "show" : "")}>
        <div className="brand">
          <span>
            <Compass />
          </span>
          TravelAgent
        </div>
        <button className="primary wide" disabled={busy} onClick={() => open()}>
          <Plus /> 新建会话
        </button>
        <nav>
          {pages.map((x, i) => {
            const I = icons[i];
            return (
              <button
                className={page === i ? "active" : ""}
                key={x}
                onClick={() => nav(i)}
              >
                <I />
                {x}
                {i > 4 && <small>待开放</small>}
              </button>
            );
          })}
        </nav>
        <div className="sub">最近会话</div>
        <div className="history">
          {list.map((a) => (
            <div key={a.id} className={c?.id === a.id ? "chosen" : ""}>
              <button onClick={() => open(a.id)}>{a.title}</button>
              <button aria-label="删除会话" onClick={() => remove(a.id)}>
                <Trash2 />
              </button>
            </div>
          ))}
        </div>
        <button onClick={() => S(!settings)}>
          <Settings2 />
          设置
        </button>
      </aside>
      <main>
        <header>
          <div className="row">
            <button
              className="mobile"
              aria-label="菜单"
              onClick={() => U(true)}
            >
              <Menu />
            </button>
            <b>{title}</b>
            <span className="muted desktop"> / 旅行工作台</span>
          </div>
          <div className="row">
            <button
              aria-label="主题"
              onClick={() => {
                localStorage.theme = dark ? "light" : "dark";
                M(!dark);
              }}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button aria-label="设置" onClick={() => S(!settings)}>
              <Settings2 />
            </button>
            <button aria-label="旅行信息" onClick={() => V(!right)}>
              <PanelRight />
            </button>
          </div>
        </header>
        {settings && (
          <section className="settings">
            <div className="bar">
              <b>设置</b>
              <button onClick={() => S(false)}>
                <X />
              </button>
            </div>
            <label className="task">
              <input
                type="checkbox"
                checked={debug}
                onChange={(e) => J(e.target.checked)}
              />
              开发者调试面板
            </label>
            <button
              onClick={() => {
                localStorage.theme = dark ? "light" : "dark";
                M(!dark);
              }}
            >
              {dark ? "浅色" : "深色"}模式
            </button>
          </section>
        )}
        {err && (
          <div className="error">
            {err}{" "}
            <button
              onClick={() =>
                last.current
                  ? send(last.current.text, last.current.retry)
                  : location.reload()
              }
            >
              重试
            </button>
            <button onClick={() => Err("")}>
              <X />
            </button>
          </div>
        )}
        <div className="scroll" key={page}>
          <article>
            {!c ? (
              "正在打开工作台…"
            ) : page === 0 ? (
              <>
                <div className="hero">
                  <div>TRAVELAGENT &nbsp; / &nbsp; 01</div>
                  <h1>下一站，去哪里？</h1>
                  <p>从旅行灵感到出发准备，在这里一起规划。</p>
                </div>
                <div className="homeInput">{composer}</div>
                <div className="shortcuts">
                  {[2, 3, 4].map((n, i) => {
                    const I = icons[n];
                    return (
                      <button key={n} onClick={() => nav(n)}>
                        <span>
                          <I />
                        </span>
                        <b>{pages[n]}</b>
                        <small>
                          {
                            [
                              "核对材料与来源",
                              "对比价格与耗时",
                              "安排每日路线",
                            ][i]
                          }
                        </small>
                        <ChevronRight />
                      </button>
                    );
                  })}
                </div>
                <h3>试试这些问题</h3>
                <section className="examples">
                  {[
                    "法国旅游签证需要哪些材料？",
                    "从北京去法国 7 天，怎样安排巴黎和里昂？",
                    "两个人 6,000 元内，比较往返法国的模拟机票",
                  ].map((x, i) => (
                    <button
                      key={x}
                      onClick={() => {
                        nav([2, 4, 3][i]);
                        send(examples[i]);
                      }}
                    >
                      {x}
                      <ArrowRight />
                    </button>
                  ))}
                </section>
                <h3>最近旅行计划</h3>
                {list.some((a) => a.plan) ? (
                  list
                    .filter((a) => a.plan)
                    .slice(0, 4)
                    .map((a) => (
                      <button
                        className="outline wide"
                        key={a.id}
                        onClick={() => open(a.id, 4)}
                      >
                        <Route />
                        {a.plan} ·{" "}
                        {new Date(a.stamp * 1000).toLocaleDateString()}
                      </button>
                    ))
                ) : (
                  <div className="muted">
                    <Clock3 /> 生成路线后，可在这里继续编辑。
                  </div>
                )}
              </>
            ) : page === 1 ? (
              <>
                {!chat.length && !busy && (
                  <div className="empty">
                    <Compass />
                    <h2>聊聊你的旅行计划</h2>
                    <p>可以先说目的地，也可以从签证材料开始。</p>
                    <button
                      className="outline"
                      onClick={() => send(examples[0])}
                    >
                      {examples[0]}
                    </button>
                  </div>
                )}
                {chat.map((m, i) => (
                  <div key={i}>
                    <div className="question">{m.q}</div>
                    <div className="bot">
                      <Compass /> TravelAgent
                    </div>
                    <Answer text={m.answer} />
                    <div className="row">
                      <button
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(m.answer);
                            Y(i);
                            setTimeout(() => Y(-1), 1800);
                          } catch {
                            Err("浏览器不允许复制");
                          }
                        }}
                      >
                        {copy === i ? <Check /> : <Copy />}复制
                      </button>
                      {i === chat.length - 1 && c.retry && (
                        <button disabled={busy} onClick={() => send(m.q, true)}>
                          <RotateCcw />
                          重新生成
                        </button>
                      )}
                    </div>
                  </div>
                ))}
                {busy && last.current && (
                  <div className="question">{last.current.text}</div>
                )}
                {chat.at(-1)?.lookup && (
                  <Serp
                    key={c.id + ":" + (chat.at(-1).lookup.flow || chat.length)}
                    trip={c.trip}
                    route={null}
                    chatId={c.id}
                    saved={c.savedFlights || []}
                    patch={patch}
                    draft={chat.at(-1).lookup}
                    revision={chat.length}
                  />
                )}
                {shortlist}
                <div ref={bottom} />
              </>
            ) : page === 2 ? (
              <Visa key={c.id} {...{ c, countries, patch, busy, send }} />
            ) : page === 3 ? (
              <>
                {shortlist}
                <Flights {...{ c, busy, send, patch }} />
              </>
            ) : page === 4 ? (
              <Timeline key={c.id + c.route} {...{ c, busy, send }} />
            ) : (
              <>
                <h1>{title}</h1>
                <section className="empty">
                  {React.createElement(icons[page])}
                  <h2>尚未开放</h2>
                  <p>{placeholder[2]}</p>
                  <button disabled className="outline">
                    等待服务接入
                  </button>
                </section>
                <section>
                  <h3>计划使用的信息</h3>
                  {placeholder[1]}
                  <p className="muted">服务未启用，不会提交数据或发送通知。</p>
                  <a
                    href={"/api/capabilities/" + placeholder[0]}
                    target="_blank"
                    rel="noreferrer"
                  >
                    查看接口状态
                  </a>
                </section>
              </>
            )}
          </article>
        </div>
        {busy && (
          <div className="status">
            {progress.map((x) => labels[x] || x).join(" → ") || "处理中…"}
            {ctrl.current && <button onClick={stop}>停止</button>}
          </div>
        )}
        {debug && (
          <details open className="debug">
            <summary>
              <Terminal /> 执行追踪 · {progress.at(-1) || "等待请求"}
            </summary>
            <pre>{JSON.stringify(chat.at(-1)?.trace || {}, null, 2)}</pre>
          </details>
        )}
        {(page === 1 || page === 2) && <footer>{composer}</footer>}
      </main>
      {right && (
        <Panel
          key={c?.id}
          {...{ c, countries, patch, busy }}
          close={() => V(false)}
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
