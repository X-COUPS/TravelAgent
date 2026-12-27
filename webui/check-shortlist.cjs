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
    let count=0;
    p.on("request",r=>{if(r.url().endsWith("/flights/serp"))count++});
    await p.getByLabel("旅行需求").fill("查北京到巴黎的往返机票，2032年4月10日出发，2032年4月17日返回，1人，机票预算4500元");
    await p.getByLabel("旅行需求").press("Enter");
    await click("北京首都 PEK");
    await click("巴黎戴高乐 CDG");
    assert.equal(await p.getByLabel("往返参考价上限").inputValue(),"4500");
    assert.equal(count,0);
    await p.evaluate(()=>Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{}))));
    await p.screenshot({path:"screens/flight_chat.png"});
    p.once("dialog",d=>d.dismiss());
    await click("搜索去程");
    assert.equal(count,0);
    p.on("dialog",d=>d.accept());
    await click("搜索去程");
    await click("查询返程");
    await click("查看卖家");
    await wait("Demo ¥4300");
    await click("加入备选");
    await wait("航班备选 · 1/8");
    await p.reload();
    await click("航班比价");
    await click("在对话中比较");
    await wait("历史参考价，未重新联网核价");
    await click("移除");
    await p.getByText("在对话中比较",{exact:true}).waitFor({state:"hidden"});
    assert.equal(count,3);
    console.log("PASS save, reload, compare, remove without extra searches");
    assert.deepEqual(errors,[]);
    console.log("PASS chat, airport choices, budget, cancel, confirmed three-step mock, no external requests");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
