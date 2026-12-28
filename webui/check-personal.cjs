// Run against a disposable local demo database. No model or external calls.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const url = process.env.WEB_URL;
assert.match(url || "", /^http:\/\/127\.0\.0\.1:\d+$/);
function sample(text, image) {
  const stream = "BT /F1 12 Tf 30 540 Td (" + text + ") Tj ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 600] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    "<< /Length " + stream.length + " >>\nstream\n" + stream + "\nendstream",
  ];
  if (image) {
    const content = "q 600 0 0 300 0 0 cm /Scan Do Q";
    objects[2] =
      "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 300] /Resources << /XObject << /Scan 4 0 R >> >> /Contents 5 0 R >>";
    objects[3] =
      "<< /Type /XObject /Subtype /Image /Width 1600 /Height 800 /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter [/ASCIIHexDecode /DCTDecode] /Length " +
      (image.length + 1) +
      " >>\nstream\n" +
      image +
      ">\nendstream";
    objects[4] =
      "<< /Length " +
      content.length +
      " >>\nstream\n" +
      content +
      "\nendstream";
  }
  let data = "%PDF-1.4\n",
    table = "xref\n0 6\n0000000000 65535 f \n";
  objects.forEach((obj, i) => {
    table += String(data.length).padStart(10, "0") + " 00000 n \n";
    data += i + 1 + " 0 obj\n" + obj + "\nendobj\n";
  });
  return Buffer.from(
    data +
      table +
      "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" +
      data.length +
      "\n%%EOF",
  );
}
(async () => {
  const b = await chromium.launch({ channel: "msedge" });
  try {
    const p = await b.newPage();
    p.setDefaultTimeout(14000);
    p.on("response", (r) => {
      if (r.url().includes("/ocr/") && r.status() >= 400)
        errors.push("ocr asset unavailable");
    });
    const errors = [],
      writes = [];
    p.on("pageerror", (e) => errors.push(e.name));
    p.on("request", (r) => {
      if (!r.url().startsWith(url + "/")) errors.push("not local");
      if (r.postData()) {
        if (/private-fixture|PRIVATE_TOKEN|%PDF/.test(r.postData()))
          errors.push("raw data");
        if (r.method() === "PATCH") writes.push(r.postDataJSON());
      }
    });
    p.on("dialog", (d) => d.accept());
    const click = (t) => p.getByText(t, { exact: true }).first().click();
    const see = (t) => p.getByText(t).first().waitFor();
    const upload = (buffer) =>
      p
        .getByLabel("选择个人清单文件")
        .setInputFiles({
          name: "private-fixture.pdf",
          mimeType: "application/pdf",
          buffer,
        });
    await p.goto(url);
    await see("下一站，去哪里");
    await click("新建会话");
    await click("签证咨询");
    const box = p.getByLabel("旅行需求").first();
    await box.fill(
      "法国旅游10天，中国普通护照，常住上海，上海递交，成年在职，自费，独自出行，申请材料",
    );
    await box.press("Enter");
    await see("法国 · 签证咨询");
    await click("个人 PDF");
    await upload(Buffer.from("invalid"));
    await see("请选择有效");
    await upload(sample(""));
    await see("没有可读取的文字");
    const scan = async (lines) => {
      const raw = await p.evaluate((lines) => {
        const canvas = document.createElement("canvas");
        canvas.width = 1600;
        canvas.height = 800;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "white";
        ctx.fillRect(0, 0, 1600, 800);
        ctx.fillStyle = "black";
        ctx.font = "46px Arial";
        lines.forEach((s, i) => ctx.fillText(s, 80, 100 + i * 100));
        return canvas.toDataURL("image/jpeg", 0.95).split(",")[1];
      }, lines);
      return sample("", Buffer.from(raw, "base64").toString("hex"));
    };
    const fixture = await scan([
      "France-Visas",
      "Passport is required.",
      "For students only: school certificate.",
      "A photo is not required for minors.",
      "Travel medical insurance.",
      "Bank statements.",
    ]);
    await upload(fixture);
    await click("停止读取");
    await upload(fixture);
    await see("使用了本地 OCR");
    await see("可能有豁免");
    await see("与当前资料不同");
    await see("有提交要求措辞");
    assert.equal(await p.locator(".personal .visaItem").count(), 5);
    await p
      .locator(".personal .visaItem")
      .filter({ hasText: "照片" })
      .locator("summary")
      .click();
    await see("not required for minors");
    await click("取消导入");
    await upload(
      await scan([
        "法国签证申请材料清单",
        "护照必须提供。",
        "未成年人无需提交照片。",
        "仅限学生提供在读证明。",
        "旅行医疗保险和银行流水。",
      ]),
    );
    await see("使用了本地 OCR");
    await see("可能有豁免");
    await see("核对在读身份");
    assert.equal(await p.locator(".personal .visaItem").count(), 5);
    await click("取消导入");
    await upload(
      sample(
        "France-Visas. Passeport obligatoire. Photo non requise pour les mineurs.",
      ),
    );
    await see("可能有豁免");
    await see("未成年人");
    await click("取消导入");
    await upload(
      sample(
        "France-Visas. Bank statements for the last 3 months. Original passport required. Photo must not be edited.",
      ),
    );
    await see("留意期限");
    await see("涉及原件");
    await see("涉及禁止或限制");
    assert(!(await p.locator(".visaItem").filter({hasText:"照片"}).innerText()).includes("有提交要求措辞"));
    console.log(
      "PASS OCR English/Chinese, French text, exemption, conditions, periods and cancellation",
    );
    await click("取消导入");
    await upload(sample("France-Visas Passport PRIVATE_TOKEN"));
    await see("查看第 1 页");
    await click("取消导入");
    await upload(sample("C/CHINA/NOR Passport PRIVATE_TOKEN"));
    await see("国家线索与法国不符");
    await click("取消导入");
    assert.equal(writes.length, 0);
    await upload(
      sample("France-Visas PRIVATE_TOKEN Passport Travel medical insurance"),
    );
    await p.locator(".personal summary").first().click();
    await see("PRIVATE_TOKEN");
    await p.locator(".personal .visaItem input").first().check();
    assert(await p.getByText("确认导入 1 项").isDisabled());
    await p.locator(".personal > label input").check();
    await click("确认导入 1 项");
    await see("个人清单进度 0");
    assert.deepEqual(writes.at(-1).personal, {
      country: "FR",
      items: { 护照: [1] },
      done: [],
    });
    const check = p.getByRole("checkbox", { name: /护照.*第 1 页/ });
    await check.click();
    await see("个人清单进度 1");
    assert(await check.isChecked());
    await p.reload();
    await click("个人 PDF");
    await see("个人清单进度 1");
    await click("移除个人清单");
    await see("选择 PDF");
    await click("新建会话");
    await click("签证咨询");
    await click("个人 PDF");
    await see("请先在签证咨询中说明目的地");
    assert.deepEqual(errors, []);
    console.log(
      "PASS PDF / invalid / empty / mismatch / cancel / preview / privacy / progress / reload / removal / new chat",
    );
  } finally {
    await b.close();
  }
})();
