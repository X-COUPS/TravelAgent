import React, { useState, useEffect } from "react";
type Result = {
  adults: number;
  insight?: { low: number; high: number; lowest: number };
  stage: number;
  remaining: number;
  received: string;
  cached: boolean;
  selected: string[][];
  rows: {
    duration?: number;
    choice?: string;
    lines?: string[];
    price: number;
    seller?: string;
    ref?: string;
  }[];
};
type Trip = {
  origin?: string;
  departure?: string;
  return_date?: string;
  travelers?: number;
  flight_budget_cny?: number;
};
const airports: Record<string, string> = {
  PEK: "北京首都",
  PKX: "北京大兴",
  PVG: "上海浦东",
  SHA: "上海虹桥",
  CAN: "广州白云",
  SZX: "深圳宝安",
  HKG: "香港",
  CDG: "巴黎戴高乐",
  ORY: "巴黎奥利",
  LYS: "里昂",
  AMS: "阿姆斯特丹",
  FRA: "法兰克福",
  LHR: "伦敦希思罗",
  FCO: "罗马菲乌米奇诺",
};
function duration(n: number) {
  return Math.floor(n / 60) + " 小时 " + (n % 60) + " 分";
}
export default function Serp({
  trip,
  route,
  draft,
  revision,
  chatId,
  saved,
  patch,
}: {
  chatId: string;
  saved: Saved[];
  patch: (body: any) => Promise<boolean>;
  revision?: number;
  draft?: {
    flow?: string;
    edits?: string[];
    fast?: boolean;
    stops?: number;
    origin: string[];
    destination: string[];
    start: string;
    end: string;
    adults: string;
    budget: string;
  };
  trip: Trip;
  route: (string | number | null)[] | null;
}) {
  const formKey = draft?.flow ? "flight-form:" + chatId + ":" + draft.flow : "";
  const [prior] = useState(() => {
    try {
      if (formKey) return JSON.parse(sessionStorage.getItem(formKey) || "null");
    } catch {}
    return null;
  });
  function initial<T>(key: string, value: T): T {
    return prior?.base?.[key] === value &&
      typeof prior?.fields?.[key] === typeof value
      ? prior.fields[key]
      : value;
  }
  const [adults, A] = useState(initial("adults", draft?.adults ?? "1")),
    [budget, M] = useState(initial("budget", draft?.budget ?? "")),
    [fast, F] = useState(initial("fast", draft?.fast ?? false)),
    [stops, T] = useState(initial("stops", draft?.stops ?? 3)),
    [limit, L] = useState(10);
  function fill() {
    const n = route ? route[5] : trip.travelers;
    const airport = (city: unknown) =>
      typeof city === "string" && /^[A-Z]{3}$/.test(city) ? city : "";
    set([
      airport(route ? route[0] : trip.origin),
      route && route[1] !== route[2] ? "" : airport(route?.[1]),
      String((route ? route[3] : trip.departure) || ""),
      String((route ? route[4] : trip.return_date) || ""),
    ]);
    A(String(n || ""));
    M(String((route ? route[6] : trip.flight_budget_cny) || ""));
    H([]);
    E("");
  }
  const [values, set] = useState<string[]>(() =>
      draft
        ? [
            initial("origin", draft.origin.length === 1 ? draft.origin[0] : ""),
            initial(
              "destination",
              draft.destination.length === 1 ? draft.destination[0] : "",
            ),
            initial("start", draft.start),
            initial("end", draft.end),
          ]
        : ["PEK", "CDG", "", ""],
    ),
    [history, H] = useState<Result[]>([]),
    [busy, B] = useState(false),
    [error, E] = useState(""),
    [ready, R] = useState<boolean | null>(null);
  useEffect(() => {
    if (formKey)
      try {
        sessionStorage.setItem(
          formKey,
          JSON.stringify({
            base: {
              origin: draft?.origin.length === 1 ? draft.origin[0] : "",
              destination:
                draft?.destination.length === 1 ? draft.destination[0] : "",
              start: draft?.start,
              end: draft?.end,
              adults: draft?.adults,
              budget: draft?.budget,
              fast: draft?.fast ?? false,
              stops: draft?.stops ?? 3,
            },
            fields: {
              origin: values[0],
              destination: values[1],
              start: values[2],
              end: values[3],
              adults,
              budget,
              fast,
              stops,
            },
          }),
        );
      } catch {}
  }, [formKey, values, draft, adults, budget, fast, stops]);
  const previousRevision = React.useRef(revision);
  const requestId = React.useRef(0);
  useEffect(() => {
    if (!draft || previousRevision.current === revision) return;
    previousRevision.current = revision;
    const changed = draft.edits || [];
    if (changed.includes("budget")) M(draft.budget);
    if (changed.includes("fast")) F(!!draft.fast);
    if (changed.includes("stops")) {
      T(draft.stops ?? 3);
      H((old) => old.slice(0, 1));
    }
    if (changed.includes("start") || changed.includes("adults")) {
      if (changed.includes("start"))
        set((old) => [
          old[0],
          old[1],
          draft.start,
          old[3] > draft.start ? old[3] : "",
        ]);
      if (changed.includes("adults")) A(draft.adults);
      H([]);
    }
    if (changed.some((k) => ["start", "adults", "stops"].includes(k))) {
      requestId.current++;
      B(false);
    }
    E("");
  }, [revision, draft]);
  const page = history.at(-1);
  const legs = page && page.stage < 2;
  const rows = (page?.rows || []).filter(
    (r) =>
      !legs ||
      ((r.lines?.length || 1) - 1 <= stops &&
        (adults !== "1" || !budget || r.price <= Number(budget))),
  );
  if (legs)
    rows.sort(
      (a, b) =>
        (fast ? (a.duration ?? Infinity) - (b.duration ?? Infinity) : 0) ||
        a.price - b.price,
    );
  const cheapest = rows.reduce<(typeof rows)[number] | undefined>(
    (a, b) => (!a || a.price > b.price ? b : a),
    undefined,
  );
  const quickest = rows.reduce<(typeof rows)[number] | undefined>(
    (a, b) => (b.duration && (!a || a.duration! > b.duration) ? b : a),
    undefined,
  );
  const suggested =
    legs && cheapest && adults === "1"
      ? rows
          .filter((r) => r.duration && r.price <= cheapest.price * 1.1)
          .sort(
            (a, b) =>
              a.lines!.length - b.lines!.length ||
              a.duration! - b.duration! ||
              a.price - b.price,
          )[0]
      : null;
  useEffect(() => L(10), [page, stops, budget, fast]);
  useEffect(() => {
    fetch("/api/flights/config")
      .then((r) => r.json())
      .then((d) => R(!!d.serp))
      .catch(() => E("无法读取配置，请刷新"));
  }, []);
  async function run(choice?: string) {
    if (
      !confirm(
        values.join(" · ") +
          " · " +
          adults +
          " 位成人，向 SerpApi 提交查询及当前选择？本步最多消耗一次搜索额度。",
      )
    )
      return;
    const id = ++requestId.current;
    B(true);
    E("");
    try {
      const [origin, destination, start, end] = values;
      const r = await fetch("/api/flights/serp", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Travel": "1" },
        body: JSON.stringify({
          origin,
          destination,
          start,
          end,
          choice,
          adults: Number(adults),
          consent: true,
          chat_id: chatId,
        }),
      });
      const data = await r.json();
      if (!r.ok) throw Error(data.error || "查询失败");
      if (id !== requestId.current) return;
      H(choice ? [...history, data] : [data]);
    } catch (e: any) {
      if (id === requestId.current) E(e.message);
    } finally {
      if (id === requestId.current) B(false);
    }
  }
  return (
    <>
      <section>
        <b>Google Flights · SerpApi</b>
        <p>成人经济舱往返 · 人民币参考价 · 机场当地时间</p>
        {ready === false && (
          <div className="note">
            未启用。请在本机运行 start_serp.cmd，密钥仅在终端输入。
          </div>
        )}
        <fieldset
          disabled={busy}
          style={{ border: 0, padding: 0, minWidth: 0 }}
        >
          {!draft && (
            <button className="outline" onClick={fill}>
              {route ? "带入计划日期与人数" : "填入旅行信息"}
            </button>
          )}
          <p className="muted">
            仅支持原机场往返。请手动选择机场并确认同行者均为成人。
            {route && route[1] !== route[2]
              ? "原计划到达与返程城市不同，请改用日期比价与在线搜索。"
              : ""}
          </p>
          <datalist id="serp-airports">
            {Object.entries(airports).map(([code, city]) => (
              <option key={code} value={code}>
                {city}
              </option>
            ))}
          </datalist>
          {draft &&
            [draft.origin, draft.destination].map(
              (list, i) =>
                list.length > 1 && (
                  <div key={i} className="row wrap">
                    {i ? "到达" : "出发"}机场
                    {list.map((code) => (
                      <button
                        className={values[i] === code ? "primary" : "outline"}
                        key={code}
                        onClick={() => {
                          set(values.map((v, j) => (i === j ? code : v)));
                          H([]);
                          E("");
                        }}
                      >
                        {airports[code]} {code}
                      </button>
                    ))}
                  </div>
                ),
            )}
          <div className="form">
            {["出发机场三字码", "到达机场三字码", "去程日期", "返程日期"].map(
              (title, i) => (
                <label key={title}>
                  {title}
                  <input
                    type={i < 2 ? "text" : "date"}
                    list={i < 2 ? "serp-airports" : undefined}
                    maxLength={i < 2 ? 3 : undefined}
                    value={values[i]}
                    onChange={(e) => {
                      set(
                        values.map((v, j) =>
                          i === j ? e.target.value.toUpperCase() : v,
                        ),
                      );
                      H([]);
                      E("");
                    }}
                  />
                  {i < 2 && airports[values[i]]}
                </label>
              ),
            )}
            <label>
              成人人数
              <input
                type="number"
                min={1}
                max={9}
                value={adults}
                onChange={(e) => {
                  A(e.target.value);
                  H([]);
                  E("");
                }}
              />
            </label>
          </div>
          {adults && adults !== "1" && (
            <p className="note">
              多人查询仅展示供应商原始价格，需核实是人均价还是全团价。预算筛选暂停。
            </p>
          )}
          {draft && adults === "1" && !page && (
            <label>
              往返参考价上限
              <input
                type="number"
                min="1"
                value={budget}
                onChange={(e) => M(e.target.value)}
                placeholder="不限"
              />
            </label>
          )}
          <button
            className="primary"
            disabled={
              !ready ||
              !/^[1-9]$/.test(adults) ||
              !values.slice(0, 2).every((v) => /^[A-Z]{3}$/.test(v)) ||
              values[0] === values[1] ||
              !values.every(Boolean) ||
              values[2] >= values[3]
            }
            onClick={() => run()}
          >
            搜索去程
          </button>
          {history.length > 1 && (
            <button
              className="outline"
              onClick={() => {
                H(history.slice(0, -1));
                E("");
              }}
            >
              返回上一步
            </button>
          )}
        </fieldset>
        <p className="muted">
          完整查询通常需 3 次请求。每次启动最多 6 次，重复查询缓存 3 分钟。
        </p>
        {busy && <p>正在获取报价…</p>}
        {error && <div className="error">{error}</div>}
      </section>
      {page && (
        <section>
          <b>{["选择去程", "选择返程", "卖家参考报价"][page.stage]}</b>
          {page.selected.flat().map((v, i) => (
            <p key={i}>{v}</p>
          ))}
          <p className="muted">
            {page.cached ? "缓存" : "收到数据"} ·{" "}
            {new Date(page.received).toLocaleString()} · 查询时本机剩余{" "}
            {page.remaining} 次 · {page.adults} 位成人
          </p>
          <div className="note">
            行李、退改和附加费用待核实。仅供参考，不计入同票最低价。
          </div>
          {page.insight && (
            <p>
              Google 航线价格参考 · 最低 ¥{page.insight.lowest} · 通常 ¥
              {page.insight.low} – ¥{page.insight.high}（未应用本地筛选）
            </p>
          )}
          {legs && (
            <>
              <div className="form">
                <label>
                  转机次数
                  <select
                    value={stops}
                    onChange={(e) => T(Number(e.target.value))}
                  >
                    {[0, 1, 2, 3].map((n) => (
                      <option key={n} value={n}>
                        {n ? "最多 " + n + " 次" : "单航段"}
                      </option>
                    ))}
                  </select>
                </label>
                {adults === "1" && (
                  <label>
                    往返参考价上限
                    <input
                      type="number"
                      min="1"
                      value={budget}
                      placeholder="不限"
                      onChange={(e) => M(e.target.value)}
                    />
                  </label>
                )}
                <label>
                  排序
                  <select
                    value={fast ? "time" : "price"}
                    onChange={(e) => F(e.target.value === "time")}
                  >
                    <option value="price">参考价优先</option>
                    <option value="time">本程最快优先</option>
                  </select>
                </label>
              </div>
              <p className="muted">
                本地筛选 · 匹配 {rows.length} / {page.rows.length}
                ，不消耗额度。去程价格可能随返程选择变化。
              </p>
              {suggested && rows.length > 1 && (
                <div className="note">
                  <b>
                    本程推荐 ·{" "}
                    {suggested.lines?.map((l) => l.split(" ")[0]).join(" / ")} ·
                    ¥{suggested.price}
                  </b>
                  <p>
                    在最低参考价上浮 10%
                    以内且时长已知的选项中，优先少转机，再选用时短的航班。此方案转机{" "}
                    {suggested.lines!.length - 1} 次，用时{" "}
                    {duration(suggested.duration!)}。
                  </p>
                  <button
                    className="outline"
                    disabled={busy}
                    onClick={() => run(suggested.choice)}
                  >
                    {page.stage ? "查看推荐卖家报价" : "查询推荐航班的返程"}
                  </button>
                </div>
              )}
              {cheapest &&
                quickest &&
                quickest.duration &&
                cheapest.duration &&
                cheapest.duration > quickest.duration && (
                  <div className="note">
                    与最低参考价方案相比，本程最快方案节省{" "}
                    {duration(cheapest.duration - quickest.duration)}，参考价高
                    ¥{quickest.price - cheapest.price}。
                  </div>
                )}
              {!!page.rows.length && !rows.length && (
                <p>没有符合筛选条件的航班，请放宽转机或预算限制。</p>
              )}
            </>
          )}
          {!page.rows.length && <p>未找到可核实的选项，不能据此判断无票。</p>}
          {rows.slice(0, limit).map((row, i) => (
            <div className="day" key={i}>
              {row.lines && (
                <p className="muted">
                  {row.lines.length === 1
                    ? "单航段"
                    : "转机 " + (row.lines.length - 1) + " 次"}{" "}
                  · {row.duration ? duration(row.duration) : "时长待核实"}
                </p>
              )}
              {row.lines?.map((l) => (
                <p key={l}>{l}</p>
              ))}
              <div className="row wrap">
                <b>
                  {row.seller} ¥{row.price}
                  {row.seller &&
                  adults === "1" &&
                  budget &&
                  row.price > Number(budget)
                    ? " · 超出预算"
                    : ""}
                </b>
                {row.ref && (
                  <button
                    className="outline"
                    disabled={busy || saved.some((x) => x.id === row.ref)}
                    onClick={() =>
                      patch({ fare: { action: "save", ref: row.ref } })
                    }
                  >
                    {saved.some((x) => x.id === row.ref)
                      ? "已加入备选"
                      : "加入备选"}
                  </button>
                )}
                {row.choice && (
                  <button
                    className="outline"
                    disabled={busy}
                    onClick={() => run(row.choice)}
                  >
                    {page.stage ? "查看卖家" : "查询返程"}
                  </button>
                )}
              </div>
            </div>
          ))}
          {rows.length > limit && (
            <button className="outline" onClick={() => L(limit + 10)}>
              显示更多
            </button>
          )}
        </section>
      )}
    </>
  );
}

type Saved = {
  id: string;
  origin: string;
  destination: string;
  start: string;
  end: string;
  adults: number;
  seller: string;
  price: number;
  received: string;
  legs: string[][];
};
function Split({ budget, weights, patch, total, busy }: any) {
  const [pct, P] = useState(weights.map(String)),
    [amount, A] = useState(String(total || ""));
  const names = ["住宿", "餐饮", "当地交通", "游玩"];
  return (
    <div className="note">
      <b>旅行预算试算</b>
      <p>{budget.note}</p>
      {budget.paris && (
        <div>
          <b>
            巴黎 · {budget.paris.days} 天 {budget.paris.nights} 晚 ·
            历史成本对照
          </b>
          <p>{budget.paris.note}</p>
          <details>
            <summary>查看假设、单价和来源</summary>
            <p>
              住宿 €{budget.paris.hotel} · 每晚一间 €197，采用{" "}
              <a
                target="_blank"
                rel="noreferrer"
                href="https://files.parisjetaime.com/media/Barome%CC%80tre%20Mars%202025.pdf"
              >
                巴黎旅游局 2025 年 1 月市区均价
              </a>
              ，不代表指定日期可订。
            </p>
            <p>
              餐饮 €{budget.paris.food} · 每天两顿，每顿 €18，来自{" "}
              <a
                target="_blank"
                rel="noreferrer"
                href="https://fr.numbeo.com/co%C3%BBt-de-la-vie/ville/Paris"
              >
                Numbeo 平价餐厅众包样本
              </a>
              ，2026-12-27 查阅。
            </p>
            <p>
              交通 €{budget.paris.transit} · 机场轨道交通两次，每次
              €14，另每天两张 €2.55 单程票。
              <a
                target="_blank"
                rel="noreferrer"
                href="https://www.iledefrance-mobilites.fr/tarifs-titre-de-transport-en-commun-2026"
              >
                法兰西岛 2026 年票价
              </a>
            </p>
            <p>
              按{" "}
              <a
                target="_blank"
                rel="noreferrer"
                href="https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3AC%2F2026%2F02844"
              >
                2026-06-01 欧元参考汇率
              </a>{" "}
              1 欧元兑 {budget.paris.rate}{" "}
              元。仅扣上述餐饮与交通后，住宿每晚最多 €{budget.paris.room}
              ，仍需另留其他费用。
            </p>
            <p>以下百分比分配独立试算，不会再次扣除参考成本。</p>
          </details>
        </div>
      )}
      <div className="row wrap">
        <label>
          旅行总预算（元）
          <input
            type="number"
            min="1"
            value={amount}
            onChange={(e) => A(e.target.value)}
          />
        </label>
        <button
          className="outline"
          disabled={busy || !(+amount > 0) || +amount === +total}
          onClick={() => patch({ fields: { budget_cny: amount } })}
        >
          更新总预算
        </button>
      </div>
      {Object.keys(budget.allocations).length > 0 && (
        <>
          <div className="form">
            {names.map((name, i) => (
              <label key={name}>
                {name} · ¥{budget.allocations[name]}（%）
                <input
                  aria-label={name + "比例"}
                  type="number"
                  min="0"
                  max="100"
                  value={pct[i]}
                  onChange={(e) =>
                    P(
                      pct.map((v: string, j: number) =>
                        i === j ? e.target.value : v,
                      ),
                    )
                  }
                />
              </label>
            ))}
          </div>
          <button
            className="outline"
            disabled={
              busy ||
              pct.some((v: string) => !/^\d+$/.test(v)) ||
              pct.reduce((a: number, b: string) => a + Number(b), 0) !== 100
            }
            onClick={() => patch({ weights: pct.map(Number) })}
          >
            应用比例
          </button>
          <p>建议分配，比例合计须为 100%。未扣除签证、保险及其他费用。</p>
        </>
      )}
    </div>
  );
}
export function Shortlist({
  budget,
  weights,
  total,
  saved,
  patch,
  busy,
  compare,
}: {
  budget: any;
  weights: number[];
  total?: string;
  saved: Saved[];
  patch: (body: any) => Promise<boolean>;
  busy: boolean;
  compare: () => void;
}) {
  if (!saved?.length) return null;
  return (
    <section>
      <div className="bar">
        <b>航班备选 · {saved.length}/8</b>
        <button className="outline" disabled={busy} onClick={compare}>
          在对话中比较
        </button>
      </div>
      <p className="muted">
        历史报价 ·
        未预订，需核对余票及票规。选中试算后，可在行程规划页按航班生成路线。
      </p>
      {budget?.selected && (
        <Split
          key={budget.selected + ":" + total + ":" + weights.join()}
          {...{ budget, weights, total, patch, busy }}
        />
      )}
      {saved.map((x) => (
        <div key={x.id} className="day">
          <div className="row wrap">
            <b>
              {x.origin} ⇄ {x.destination}
            </b>
            <span>
              {x.seller} ¥{x.price}
            </span>
            <button
              className="outline"
              disabled={busy}
              onClick={() =>
                patch({
                  fare: {
                    action: budget?.selected === x.id ? "unselect" : "select",
                    ref: x.id,
                  },
                })
              }
            >
              {budget?.selected === x.id ? "取消试算" : "用于预算试算"}
            </button>
            <button
              className="outline"
              disabled={busy}
              onClick={() => patch({ fare: { action: "remove", ref: x.id } })}
            >
              移除
            </button>
          </div>
          <details>
            <summary>
              {x.start} 至 {x.end} · {x.adults} 位成人
            </summary>
            {x.legs.map((leg, i) => (
              <p key={i}>
                {i ? "返程" : "去程"} {leg.join(" / ")}
              </p>
            ))}
            <p>
              接收于 {new Date(x.received).toLocaleString()}{" "}
              {x.adults > 1 && "· 多人价格口径待核实"}
            </p>
          </details>
        </div>
      ))}
    </section>
  );
}
