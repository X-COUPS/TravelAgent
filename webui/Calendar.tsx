import React, { useState, useEffect } from "react";
import { Plane, ArrowRight, Clock3, Luggage } from "lucide-react";

type Config = {
  mode: "off" | "live" | "test";
  local: string;
  market: string;
  cities: Record<string, string>;
};
type Segment = {
  origin: string;
  destination: string;
  depart: string;
  arrive: string;
  flight: string;
};
type Offer = {
  platforms?: {
    name: string;
    id: string;
    total: number;
    fee: number;
    difference: number;
    captured: string;
    expires: string;
  }[];
  kg?: number;
  refund?: string;
  change?: string;
  basis?: string[];
  rules?: string;
  currency: string;
  total: string;
  average: string;
  duration: number;
  bag: boolean | null;
  legs: Segment[][];
  expires: string | null;
};
type Day = {
  start: string;
  end: string;
  count: number;
  offers: Offer[];
  cached: boolean;
  excluded: Record<string, number>;
  rejected: number;
  captured: string;
};
type Result = {
  providers?: { name: string; status: string }[];
  source: string;
  provider: string;
  days: Day[];
};
const names = {
  sample: "模拟样例",
  snapshot: "本地快照",
  test: "供应商测试环境",
  live: "在线报价",
};
const label = (key: string) => names[key as keyof typeof names];
const mins = (n: number) => Math.floor(n / 60) + " 小时 " + (n % 60) + " 分";
function Leg({ leg, title }: { leg: Segment[]; title: string }) {
  const first = leg[0],
    last = leg[leg.length - 1];
  return (
    <details>
      <summary>
        {title}　{first.origin} {first.depart.slice(11, 16)} →{" "}
        {last.destination} {last.arrive.slice(11, 16)}　
        {leg.length === 1 ? "直飞" : "转机 " + (leg.length - 1) + " 次"}{" "}
        {last.arrive.slice(0, 10) !== first.depart.slice(0, 10) && "· 跨日"}
      </summary>
      {leg.map((s, i) => (
        <div key={i} className="day">
          {i > 0 && (
            <p>
              在 {s.origin} 停留{" "}
              {mins(
                Math.round(
                  (Date.parse(s.depart) - Date.parse(leg[i - 1].arrive)) /
                    60000,
                ),
              )}
            </p>
          )}
          <b>{s.flight}</b>
          <p>
            {s.origin} {s.depart.replace("T", " ")}
            <br />
            {s.destination} {s.arrive.replace("T", " ")}
          </p>
        </div>
      ))}
    </details>
  );
}
export default function Calendar({
  market,
  trip,
  route,
}: {
  market: boolean;
  trip: any;
  route: (string | number | null)[] | null;
}) {
  const [config, C] = useState<Config | null>(null),
    [source, S] = useState("local");
  const [fields, F] = useState([
    "北京",
    "巴黎",
    "里昂",
    "2027-05-01",
    "2027-05-07",
    "2",
    "6000",
  ]);
  const [radius, R] = useState(1),
    [stops, T] = useState(3),
    [bag, B] = useState(false),
    [fast, A] = useState(false);
  const [busy, W] = useState(false),
    [error, E] = useState(""),
    [result, D] = useState<Result | null>(null),
    [day, I] = useState(1);
  useEffect(() => {
    fetch("/api/flights/config")
      .then((r) => r.json())
      .then(C)
      .catch(() => E("无法读取数据源配置，请刷新。"));
  }, []);
  const local = source === "local";
  const dayData = result?.days[day];
  const top = dayData?.offers[0];
  const other = dayData?.offers.find(
    (o) => top && o.duration !== top.duration && o.total !== top.total,
  );
  const benefit =
    top && other
      ? Math.abs(Number(top.total) - Number(other.total)).toFixed(2)
      : null;
  function reset() {
    D(null);
    E("");
  }
  async function search() {
    const [origin, arrival, back, start, end, adults, cap] = fields;
    if (
      !local &&
      !confirm(
        "向 Duffel " +
          label(source) +
          "提交城市、日期和成人人数？最多发起 " +
          (2 * radius + 1) +
          " 次查询。生产环境可能计入供应商用量。",
      )
    )
      return;
    W(true);
    reset();
    try {
      const resp = await fetch(
        market ? "/api/flights/market" : "/api/flights/search",
        {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Travel": "1" },
          body: JSON.stringify({
            source,
            origin,
            arrival,
            back,
            start,
            end,
            adults: Number(adults),
            budget: cap ? Number(cap) : null,
            radius,
            max_stops: stops,
            bag,
            fastest: fast,
            consent: !local,
          }),
        },
      );
      const data = await resp.json();
      if (!resp.ok)
        throw Error(
          resp.status === 422
            ? "请核对城市、日期、人数及预算。在线查询整个区间均不能早于今天。"
            : data.error || "查询失败",
        );
      D(data);
      I(
        data.days[radius].count
          ? radius
          : Math.max(
              0,
              data.days.findIndex((d) => d.count),
            ),
      );
    } catch (e: any) {
      E(e.message);
    } finally {
      W(false);
    }
  }
  return (
    <>
      <section>
        <fieldset
          disabled={busy}
          onChange={reset}
          style={{ border: 0, padding: 0, minWidth: 0 }}
        >
          <div className="row wrap">
            {market ? (
              <b>{config ? label(config.market) : "加载中"} · 跨平台比价</b>
            ) : (
              <select
                aria-label="数据源"
                value={source}
                onChange={(e) => {
                  S(e.target.value);
                  R(1);
                }}
              >
                <option value="local">
                  {label(config?.local || "sample")}
                </option>
                {config && config.mode !== "off" && (
                  <option value={config.mode}>
                    Duffel · {label(config.mode)}
                  </option>
                )}
              </select>
            )}
            <button
              className="outline"
              onClick={() => {
                reset();
                F([
                  trip.origin || "",
                  "",
                  "",
                  trip.departure || "",
                  trip.return_date || "",
                  String(trip.travelers || ""),
                  String(trip.flight_budget_cny || ""),
                ]);
              }}
            >
              填入旅行信息
            </button>
            {route && (
              <button
                className="outline"
                onClick={() => {
                  reset();
                  F(route.map((x) => String(x ?? "")));
                }}
              >
                带入已规划路线
              </button>
            )}
          </div>
          <p className="muted">
            {market
              ? "仅比较往返航段、票价代码、行李与退改条款一致的报价。全团往返价已含税及必要费用，仅查本地文件。"
              : config?.mode === "off"
                ? "在线服务未配置，仅查本地文件。"
                : local
                  ? "当前仅使用本地文件。"
                  : "在线搜索使用成人经济舱。可输入下拉城市或机场三字码。"}{" "}
            日期按出发地当地时间。路线未指定返程时按天数推算。非人民币报价不折算，清空人民币上限可查看原币价格。
          </p>
          <datalist id="airCities">
            {Object.entries(config?.cities || {}).map(([city, id]) => (
              <option key={city} value={city}>
                {id}
              </option>
            ))}
          </datalist>
          <div className="form">
            {[
              "出发城市",
              "到达城市",
              "返程出发城市",
              "去程日期",
              "返程日期",
              "成人人数",
              "全团上限 · 元",
            ].map((n, i) => (
              <label key={i}>
                {n}
                <input
                  value={fields[i]}
                  list={i < 3 ? "airCities" : undefined}
                  type={i < 3 ? "text" : i < 5 ? "date" : "number"}
                  placeholder={i === 6 ? "不限" : ""}
                  onChange={(e) =>
                    F(fields.map((x, j) => (i === j ? e.target.value : x)))
                  }
                />
              </label>
            ))}
          </div>
          <div className="row wrap">
            <select
              aria-label="前后天数"
              value={radius}
              onChange={(e) => R(+e.target.value)}
            >
              {(local ? [0, 1, 2, 3] : [0, 1]).map((d) => (
                <option key={d} value={d}>
                  {d ? "前后 " + d + " 天" : "指定日期"}
                </option>
              ))}
            </select>
            <select
              aria-label="转机"
              value={stops}
              onChange={(e) => T(+e.target.value)}
            >
              {[0, 1, 2, 3].map((n) => (
                <option value={n} key={n}>
                  {n ? "每程最多转 " + n + " 次" : "仅直飞"}
                </option>
              ))}
            </select>
            <label>
              <input
                type="checkbox"
                checked={bag}
                onChange={(e) => B(e.target.checked)}
              />
              含托运
            </label>
            <label>
              <input
                type="checkbox"
                checked={fast}
                onChange={(e) => A(e.target.checked)}
              />
              最快优先
            </label>
            <button className="primary" disabled={!config} onClick={search}>
              <Plane />
              {busy ? "正在比价…" : "搜索航班"}
            </button>
          </div>
        </fieldset>
      </section>
      {error && <div className="error">{error}</div>}
      {result && dayData && (
        <>
          <section>
            <div className="bar">
              <b>
                {label(result.source)} · {result.provider}
              </b>
              <span className="badge">{fast ? "按时长" : "按全团价格"}</span>
            </div>
            <p className="muted">
              {result.providers
                ?.map((p) => p.name + " · " + p.status)
                .join("　")}
              {market && <br />}
              保持旅行天数，往返同步平移。卡片显示各日排序第一项的全团价格。
            </p>
            <div className="row wrap">
              {result.days.map((d, i) => (
                <button
                  className={i === day ? "primary" : "outline"}
                  key={d.start}
                  onClick={() => I(i)}
                >
                  <span>
                    {d.start.slice(5)} → {d.end.slice(5)}
                    <br />
                    <b>
                      {d.count
                        ? d.offers[0].currency + " " + d.offers[0].total
                        : "无匹配"}
                    </b>
                  </span>
                </button>
              ))}
            </div>
            <p>
              {dayData.start} 至 {dayData.end} · 匹配 {dayData.count}{" "}
              项，最多展示 8 项
            </p>
            <p className="muted">
              数据时间 {new Date(dayData.captured).toLocaleString()}{" "}
              {dayData.cached ? " · 缓存" : ""}{" "}
              {dayData.rejected
                ? " · 未通过校验或超出处理上限 " + dayData.rejected + " 项"
                : ""}
            </p>
            <p>
              {Object.entries(dayData.excluded)
                .map(([k, v]) => k + " " + v + " 项")
                .join(" · ")}
            </p>
            {!market && top && other && benefit && (
              <div className="note">
                对比第 1 项和第 {dayData.offers.indexOf(other) + 1} 项：全团差价{" "}
                {top.currency} {benefit}，往返用时相差{" "}
                {mins(Math.abs(top.duration - other.duration))}。
              </div>
            )}
            {result.source === "snapshot" && (
              <p>本地快照只供历史比较，实际余票与价格待核实。</p>
            )}
            {!dayData.count && (
              <p>当前数据源没有可展示的匹配结果，不能据此判断市场无票。</p>
            )}
          </section>
          {dayData.offers.map((o, i) => (
            <section key={dayData.start + i}>
              <div className="bar">
                <b className="fare">
                  {o.currency} {o.total} / 全团
                </b>
                <span>
                  人均 {o.currency} {o.average}
                </span>
              </div>
              <p>
                <Clock3 /> 往返 {mins(o.duration)}　<Luggage />{" "}
                {o.bag === null
                  ? "托运待核实"
                  : o.bag
                    ? "含托运"
                    : "不含全程托运"}
              </p>
              {o.platforms && (
                <>
                  <p>
                    每人托运 {o.kg} kg · 退票 {o.refund} · 改签 {o.change}
                  </p>
                  <div className="note">
                    {o.platforms.length === 1
                      ? "仅 1 个平台符合筛选，无法比价"
                      : o.platforms.length +
                        " 个平台符合筛选，同票全团最高与最低相差 ¥" +
                        o.platforms[o.platforms.length - 1].difference}
                  </div>
                  {o.platforms.map((s) => (
                    <details key={s.name}>
                      <summary>
                        {s.name}　<b>¥{s.total}</b>{" · "}
                        {o.platforms!.length > 1
                          ? s.difference
                            ? "高 ¥" + s.difference
                            : "最低价"
                          : "单一报价"}
                      </summary>
                      <p>
                        全团含税票价 ¥{s.total - s.fee} + 必要费用 ¥{s.fee}
                      </p>
                      <p className="muted">
                        报价 {s.id} · 票价代码 {o.basis?.join(" / ")} · 规则{" "}
                        {o.rules}
                        <br />
                        采集 {new Date(s.captured).toLocaleString()} · 截止{" "}
                        {new Date(s.expires).toLocaleString()}
                      </p>
                    </details>
                  ))}
                </>
              )}
              {o.legs.some((l) => l.length > 1) && (
                <p className="muted">
                  请核对中转手续、行李直挂和最短衔接时间。
                </p>
              )}
              <Leg leg={o.legs[0]} title="去程" />
              <Leg leg={o.legs[1]} title="返程" />
              {o.expires && (
                <p>报价失效时间 {new Date(o.expires).toLocaleString()}</p>
              )}
            </section>
          ))}
          <p className="muted">
            样例和测试环境不能用于购票。快照及在线报价均须再次核价。请核对跨日抵达、转机手续和行李规则。
          </p>
        </>
      )}
    </>
  );
}
