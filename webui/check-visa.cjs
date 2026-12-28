const { chromium } = require("playwright-core");
const assert = require("node:assert");
if (!process.argv.includes("--paid")) throw Error("Requires explicit --paid. Uses the configured model.");

(async () => {
  const browser = await chromium.launch({ channel: "msedge" });
  try {
    const p = await browser.newPage({ viewport: { width: 1440, height: 960 } });
    const base = process.env.WEB_URL || "http://127.0.0.1:8765";
    assert.match(base, /^http:\/\/127\.0\.0\.1:\d+$/);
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

    p.setDefaultTimeout(35000);p.on("dialog",d=>d.message().includes("DeepSeek") ? d.accept() : d.dismiss());const say=async(q)=>{
      console.log(q);await p.waitForTimeout(400);const box=p.getByLabel("旅行需求").first();
      await box.fill(q);
      const done=p.waitForResponse(r=>r.url().endsWith("/turn"));
      await box.press("Enter");
      const res=await done;assert.equal(res.request().postDataJSON().assist,true);await res.finished();
      const obj=JSON.parse((await res.text()).trim().split("data: ").at(-1)).done;
      assert(obj);const t=obj.messages.at(-1).trace;console.log(t.worker,t.model_calls,t.events[0].ms,t.outcome);return obj;
    };
    await click("新建会话");
    await click("开启模型理解");
    await say("法国旅游签证需要哪些材料？");
    await say("十天，中国大陆普通护照，上海");
    await say("上海，成年人，在读研究生");
    const c=await say("父母，是");
    assert.equal(c.messages.at(-1).trace.worker,"checklist");
    await click("签证咨询");
    await wait("准备进度 0");
    await p.locator(".task input").first().click();
    await wait("准备进度 1");
    await click("模型理解已开启 · 关闭"); await click("开启模型理解");
    const edited=await say("预算改为15000元");assert.equal(Number(edited.trip.budget_cny),15000);assert(edited.messages.at(-1).trace.model_calls>0);
    await wait("准备进度 1");
    const fees=await say("签证费用和办理时间呢？");assert(fees.visaPage.timing!==undefined);assert.equal(fees.messages.at(-1).trace.worker,"directory");assert(fees.messages.at(-1).trace.model_calls>0);
    await wait("准备进度 1");
    await click("办理流程"); await wait("问卷");
    await click("官方来源"); await wait("中国递交统一附件摘录");
    await p.reload(); await click("签证咨询"); await wait("准备进度 1");
    await click("开启模型理解");
    const held=await say("先别改去德国玩15天");
    assert.equal(held.profile.destination,"FR");
    assert.equal(held.profile.days,10);
    await wait("准备进度 1");
    const switched=await say("改去荷兰");
    assert.equal(switched.checks.length,0);
    assert.equal(switched.profile.destination,"NL");
    await p.waitForTimeout(400);assert.equal(await p.locator(".task input").count(),0);
    assert.deepEqual(errors,[]);console.log("PASS France / progress / fee / sources / reload / switch",errors);
  } finally {await browser.close();}
 })();
