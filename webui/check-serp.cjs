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
    await click("Google 航班");
    p.on("dialog", dialog=>dialog.accept());
    await p.getByLabel("去程日期").fill("2032-04-10");
    await p.getByLabel("返程日期").fill("2032-04-17");
    await click("搜索去程");
    await wait("通常 ¥4000");
    await wait("节省 1 小时 40 分");
    await p.getByLabel("往返参考价上限").fill("4000");
    await wait("没有符合筛选条件");
    await p.getByLabel("往返参考价上限").fill("");
    await p.getByRole("combobox",{name:/排序/}).selectOption("time");
    assert.match(await p.locator(".day").first().innerText(),/XX222/);
    await p.getByLabel("成人人数").fill("2");
    await wait("多人查询");
    assert.equal(await p.getByText("查询返程").count(),0);
    await click("搜索去程");
    await wait("2 位成人");
    await p.getByRole("combobox",{name:/排序/}).selectOption("price");
    await click("查询返程");
    await click("查看卖家");
    await wait("Demo ¥4300");
    assert.deepEqual(errors, []);
    console.log("PASS mock price insight, sorting, budget, party, outbound, return, seller");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
