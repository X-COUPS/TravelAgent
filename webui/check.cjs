const { chromium } = require("playwright-core");
const assert = require("node:assert");
(async () => {
  const b = await chromium.launch({ channel: "msedge", headless: true });
  try {
    const p = await b.newPage({ viewport: { width: 1440, height: 920 } });
    p.setDefaultTimeout(16000);
    p.on("pageerror", (e) => console.log("pageerror", e.message));
    p.on("response", (r) => {
      if (r.status() >= 400) console.log("error", r.status(), r.url());
    });
    const click = async (x) => p.getByText(x, { exact: true }).first().click();
    const shot = async (x) => p.screenshot({ path: "screens/" + x + ".png" });
    const wait = async (x) =>
      p.getByText(x, { exact: false }).first().waitFor();
    const send = async (q) => {
      await p.locator("textarea").fill(q);
      const r = p.waitForResponse((r) => r.url().endsWith("/turn"));
      await p.locator("textarea").press("Enter");
      const resp = await r;
      await resp.finished();
      const raw = await resp.text();
      const data = JSON.parse(raw.trim().split("data: ").at(-1));
      if (!data.done) throw Error(raw.slice(-200));
      console.log(q, data.done.messages.at(-1).answer.slice(0, 100));
      await p.waitForTimeout(300);
      return data.done;
    };
    await p.goto(process.env.WEB_URL || "http://127.0.0.1:8766");
    await wait("下一站，去哪里？");
    await shot("home");
    await click("新建会话");
    await send("法国旅游签证需要哪些材料？");
    let c = await send(
      "我持中国普通护照，常住中国大陆，在中国大陆递交，28岁在职，独自旅游10天，自费",
    );
    assert.equal(c.profile.destination, "FR");
    assert.match(c.messages.at(-1).answer, /历史/);
    console.log("PASS visa followup");
    await shot("chat");
    await click("签证咨询");
    await p.locator(".task input").first().click();
    await wait("准备进度 1");
    await shot("visa");
    await click("修改信息");
    await p
      .locator(".fields label")
      .filter({ hasText: "总预算" })
      .locator("input")
      .fill("18000");
    await click("确认");
    await wait("18000");
    const saved = await p.evaluate(
      async (id) => (await fetch("/api/chats/" + id)).json(),
      c.id,
    );
    assert.equal(saved.trip.budget_cny, "18000");
    assert.deepEqual(saved.profile, c.profile);
    assert.equal(saved.checks.length, 1);
    console.log("PASS budget patch + checklist");
    console.log("tasks", await p.locator(".task").count());
    await click("行程规划");
    await click("体验法国双城");
    await wait("第1天");
    await shot("route");
    await p.locator("article select").selectOption("edit");
    await p.locator("article input").fill("节奏=轻松");
    await click("应用");
    await wait("轻松节奏");
    await click("撤销");
    await wait("标准节奏");
    console.log("PASS itinerary edit and undo");
    await click("航班比价");
    await click("比较报价");
    await wait("4700");
    await shot("flights");
    await p.getByLabel("直飞").check();
    await click("比较报价");
    await wait("匹配 1 项");
    await p.locator("header [aria-label=主题]").click();
    await p.waitForTimeout(350);
    await shot("dark");
    await p.locator("header [aria-label=主题]").click();
    await click("新建会话");
    await wait("聊聊你的旅行计划");
    await p
      .locator(".history button")
      .filter({ hasText: "法国旅游签证" })
      .first()
      .click();
    await wait("5800");
    assert.equal(
      await p.locator(".fields").getByText("法国", { exact: true }).count(),
      1,
    );
    console.log("PASS filter, session switch, destination retained");
    await p.setViewportSize({ width: 390, height: 844 });
    await p.reload();
    await wait("下一站，去哪里？");
    await shot("mobile");
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    console.log("PASS mobile and reload");
    await p.setViewportSize({ width: 1440, height: 920 });
    await click("AI 对话");
    await p.locator('header [aria-label="设置"]').click();
    await click("开发者调试面板");
    await p.locator('header [aria-label="设置"]').click();
    await wait("model_calls");
    await shot("debug");
    await click("重新生成");
    await p.waitForTimeout(700);
    assert.equal(await p.locator(".error").count(), 0);
    await click("新建会话");
    await wait("聊聊你的旅行计划");
    p.once("dialog", (d) => d.accept());
    await p.locator(".history [aria-label=删除会话]").first().click();
    await wait("下一站，去哪里？");
    console.log("PASS debug, retry, delete");
  } finally {
    await b.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
