const { chromium } = require("playwright-core");
const assert = require("node:assert");
(async () => {
  const browser = await chromium.launch({ channel: "msedge" });
  try {
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 } });
    const base = process.env.WEB_URL || "http://127.0.0.1:8766";
    p.setDefaultTimeout(8000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.on("request", (r) => {
      if (!r.url().startsWith(base)) errors.push("nonlocal");
    });
    const click = async (x) => p.getByText(x, { exact: true }).first().click();
    const wait = async (x) =>
      p.getByText(x, { exact: false }).first().waitFor();
    await p.goto(base);
    await click("行程规划");
    await click("体验法国双城");
    await wait("第1天");
    await click("航班比价");
    await click("日期比价与在线搜索");
    await click("带入已规划路线");
    await wait("仅查本地文件");
    await click("搜索航班");
    await wait("匹配 2 项");
    await wait("1100.00");
    await wait("3 小时 30 分");
    console.log("PASS open-jaw route, dates, group budget, duration, diffs");
    await p.screenshot({ path: "screens/calendar.png", fullPage: true });
    await p.getByText("04-30", { exact: false }).first().click();
    await wait("不能据此判断市场无票");
    console.log("PASS no-match date");
    await p.getByLabel("含托运").check();
    await click("搜索航班");
    await wait("匹配 1 项");
    await wait("5800");
    await p.setViewportSize({ width: 390, height: 844 });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    console.log("PASS bag, mobile");
    await p.getByLabel("全团上限 · 元").fill("4000");
    await click("搜索航班");
    await wait("不能据此判断市场无票");
    assert(!(await p.getByText("5800", { exact: false }).count()));
    assert.deepEqual(errors, []);
    console.log("PASS budget, no stale result, zero external requests");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
