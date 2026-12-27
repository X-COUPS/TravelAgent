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
    await click("航班比价");
    await click("跨平台比价");
    await wait("模拟样例");
    await click("搜索航班");
    await wait("相差 ¥300");
    assert.match(await p.locator("summary").first().innerText(),/模拟乙.*¥4800.*最低价/);
    await wait("仅 1 个平台");
    await p.locator("summary").filter({hasText:/模拟丙.*¥5100/}).first().click();
    await wait("必要费用 ¥600");
    await p.getByText("相差 ¥300",{exact:false}).first().evaluate(e=>e.scrollIntoView({block:"center"}));
    await p.screenshot({path:"screens/market.png"});
    console.log("PASS ranking, single seller, fees");
    await p.getByText("04-30",{exact:false}).first().click();
    await wait("¥4700");
    await p.getByLabel("含托运").check();
    await click("搜索航班");
    await wait("匹配 2 项");
    await wait("23 kg");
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
    assert(!(await p.getByText("5660", { exact: false }).count()));
    assert.deepEqual(errors, []);
    console.log("PASS budget, no stale result, zero external requests");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
