/// <reference types="vite/client" />
import React, { useEffect, useRef, useState } from "react";
import { FileText } from "lucide-react";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

// These are search hints, not rules about what an applicant must submit.
const terms: Record<string, RegExp> = {
  护照: /护照(?!号|号码|照片)|\bpassport\b(?!\s*(?:no\b|number|photo))|passeport/i,
  照片: /照片|相片|photograph|\bphotos?\b/i,
  签证申请表: /申请表|application form|formulaire de demande/i,
  旅行医疗保险:
    /旅行保险|医疗保险|旅游保险|travel (?:medical )?insurance|assurance (?:voyage|médicale)/i,
  资金证明:
    /流水|银行对账单|资金证明|bank statements?|proof of solvency|relevés? bancaires?/i,
  住宿安排: /住宿|酒店预订|accommodation|hotel reservation|hébergement/i,
  往返交通:
    /往返机票|(?:机票|航班)预[订定]|flight\s*(?:reservation|booking)|round[- ]?trip (?:flight|ticket)|return ticket|billet d.avion/i,
  行程: /行程单|旅行计划|行程安排|itinerary|travel program|itinéraire/i,
  在读证明:
    /在读证明|学校证明|school certificate|student certificate|certificat de scolarité/i,
  雇主信:
    /雇主信|在职证明|employment certificate|letter from (?:the )?employer|attestation de travail/i,
  养老金: /退休证明|养老金|pension/i,
  资助证明: /资助声明|资助证明|sponsorship|financial support|prise en charge/i,
  亲属关系: /亲属关系|出生证明|birth certificate|acte de naissance/i,
  户口簿: /户口[簿本]|hukou|household register/i,
  营业执照: /营业执照|business licen[cs]e/i,
  监护人同意书: /监护人同意|父母同意|parental consent|autorisation parentale/i,
  费用收据: /收据|receipt|quittance/i,
};
import { inspectClauses, type Hit } from "./checklistClauses";
import { localOcr } from "./localOcr";
type Draft = {
  hits: Record<string, Hit[]>;
  empty: number[];
  scans: number[];
  low: number[];
  issuer: string[];
};
const issuerHints: Record<string, RegExp> = {
  FR: /France[- ]Visas|france-visas\.gouv\.fr|法国签证/i,
  NO: /挪威移民局|挪威签证|udi\.no|C\/CHINA\/NOR|Norwegian Embassy/i,
  NL: /netherlandsworldwide\.nl|荷兰签证/i,
  DE: /germany\.diplo\.de|德国签证/i,
  IT: /esteri\.it|意大利签证/i,
};
async function read(
  file: File,
  signal: AbortSignal,
  profile: any,
  force: boolean,
  progress: (v: string) => void,
): Promise<Draft> {
  if (file.size > 8 * 1024 * 1024)
    throw Error("文件超过 8 MB，请只保留清单页。");
  const data = new Uint8Array(await file.arrayBuffer());
  if (new TextDecoder().decode(data.slice(0, 5)) !== "%PDF-")
    throw Error("请选择有效的 PDF 文件。");
  const pdf = await import("pdfjs-dist");
  signal.throwIfAborted();
  pdf.GlobalWorkerOptions.workerSrc = workerUrl;
  const task = pdf.getDocument({
    data,
    disableFontFace: true,
    useSystemFonts: false,
    verbosity: 0,
  });
  const engine = localOcr(signal);
  const stop = () => {
    void task.destroy();
  };
  signal.addEventListener("abort", stop, { once: true });
  try {
    const doc = await task.promise;
    if (doc.numPages > 20) throw Error("超过 20 页，请仅导入材料清单。");
    const hits: Draft["hits"] = {},
      empty: number[] = [],
      issuer = new Set<string>();
    const scans: number[] = [],
      low: number[] = [];
    let total = 0,
      attempts = 0;
    for (let page = 1; page <= doc.numPages; page++) {
      signal.throwIfAborted();
      const p = await doc.getPage(page);
      const normalize = (v: string) =>
        v
          .normalize("NFKC")
          .replace(/[^\S\n]+/g, " ")
          .replace(/(?<=\p{Script=Han}) (?=\p{Script=Han})/gu, "")
          .trim();
      let text = "";
      try {
        const content = await p.getTextContent();
        text = normalize(
          content.items
            .map((i) => ("str" in i ? i.str + (i.hasEOL ? "\n" : "") : ""))
            .join(" "),
        );
      } catch {
        signal.throwIfAborted();
      }
      let used = false;
      const sparse =
        text.length < 100 || !Object.values(terms).some((re) => re.test(text));
      const scan =
        force ||
        (sparse &&
          (await p.getOperatorList()).fnArray.some((op) =>
            [
              pdf.OPS.paintImageXObject,
              pdf.OPS.paintInlineImageXObject,
              pdf.OPS.paintImageMaskXObject,
            ].some((id) => id === op),
          ));
      if (scan) {
        if (++attempts > 5)
          throw Error("一次最多识别 5 个扫描页，请拆分 PDF 后重试。");
        progress("本地 OCR · 第 " + page + " / " + doc.numPages + " 页");
        try {
          const result = await engine.scan(p, (percent) =>
            progress(
              "本地 OCR · 第 " +
                page +
                " / " +
                doc.numPages +
                " 页 · " +
                percent +
                "%",
            ),
          );
          signal.throwIfAborted();
          const recognized = normalize(result.text);
          if (recognized.length >= 4) {
            used = true;
            scans.push(page);
            if (result.confidence < 75) low.push(page);
            text = force
              ? recognized
              : [text, recognized].filter(Boolean).join("。");
          } else {
            empty.push(page);
          }
        } catch {
          signal.throwIfAborted();
          throw Error(
            "本地 OCR 未能完成，请检查本地识别组件或改用文字版 PDF。",
          );
        }
      }
      p.cleanup();
      total += text.length;
      if (total > 250000) throw Error("文字过多，请仅导入材料清单。");
      if (
        !text ||
        (text.length < 12 && !Object.values(terms).some((re) => re.test(text)))
      ) {
        if (!empty.includes(page)) empty.push(page);
        continue;
      }
      for (const [id, re] of Object.entries(issuerHints))
        if (re.test(text)) issuer.add(id);
      for (const [name, re] of Object.entries(terms)) {
        const hit = inspectClauses(text, re, profile, page, used);
        if (hit) (hits[name] ??= []).push(hit);
      }
    }
    if (empty.length === doc.numPages && !Object.keys(hits).length)
      throw Error("没有可读取的文字。请检查清晰度、旋转方向或尝试强制识别。");
    if (!Object.keys(hits).length)
      throw Error("未识别到材料类别，请核对文件或使用文字版清单。");
    return { hits, empty, scans, low, issuer: [...issuer] };
  } finally {
    engine.close();
    signal.removeEventListener("abort", stop);
    if (!signal.aborted) await task.destroy();
  }
}

export default function PersonalChecklist({
  c,
  country,
  busy,
  patch,
  gaps,
}: any) {
  const [draft, setDraft] = useState<Draft | null>(null),
    [selected, select] = useState<string[]>([]);
  const [force, setForce] = useState(false),
    [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false),
    [error, setError] = useState(""),
    [confirmed, confirmProfile] = useState(false);
  const input = useRef<HTMLInputElement>(null),
    current = useRef<AbortController | null>(null);
  useEffect(() => () => current.current?.abort(), []);
  const saved = c.personal,
    names = Object.keys(saved?.items || {});
  const mismatch = draft?.issuer.some((code) => code !== c.profile.destination);
  const caution = (name: string) => {
    const { occupation, age, funding } = c.profile;
    if (name === "在读证明" && occupation && occupation !== "在读学生")
      return "核对在读身份或随行人条件";
    if (
      ["雇主信", "营业执照"].includes(name) &&
      occupation &&
      occupation !== "在职"
    )
      return "核对是否针对出资人或在职人士";
    if (name === "养老金" && occupation && occupation !== "退休")
      return "核对退休人员适用范围";
    if (name === "监护人同意书" && age === "成年")
      return "核对未成年人适用范围";
    if (name === "资助证明" && funding === "自费")
      return "核对是否仅适用于他人出资";
    return "";
  };
  async function start(file: File) {
    const ac = new AbortController();
    current.current = ac;
    setLoading(true);
    setStatus("正在读取…");
    setError("");
    setDraft(null);
    select([]);
    confirmProfile(false);
    const timer = setTimeout(() => {
      ac.abort();
      setLoading(false);
      setError("读取超时，请精简文件后重试。");
    }, 120000);
    ac.signal.addEventListener("abort", () => clearTimeout(timer), {
      once: true,
    });
    try {
      const d = await read(file, ac.signal, c.profile, force, setStatus);
      if (!ac.signal.aborted) setDraft(d);
    } catch (e: any) {
      if (!ac.signal.aborted)
        setError(
          e.name === "PasswordException"
            ? "暂不支持加密 PDF，请选择未加密的清单。"
            : /^[\u4e00-\u9fff]/.test(e.message)
              ? e.message
              : "无法读取 PDF，请确认文件未损坏，或重新导出。",
        );
    } finally {
      clearTimeout(timer);
      if (!ac.signal.aborted) setLoading(false);
    }
  }
  if (!country)
    return <p>请先在签证咨询中说明目的地，再导入对应国家的清单。</p>;
  const uncovered = gaps.filter((n: string) => !names.includes(n));
  const profile = [
    country,
    c.profile.occupation,
    c.profile.age,
    c.profile.funding,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <div className="personal">
      <strong>{profile}</strong>
      {!saved && (
        <p className="muted">
          请选择官方申请助手或签证中心生成的清单（最多 8 MB、20 页，扫描页最多 5
          页）。文件仅在浏览器内读取，不上传原件，不发送给模型。
        </p>
      )}
      {!draft && (
        <label className="task">
          <input
            type="checkbox"
            checked={force}
            disabled={loading || busy}
            onChange={(e) => setForce(e.target.checked)}
          />
          强制逐页 OCR（自动识别漏字时使用）
        </label>
      )}
      <input
        hidden
        ref={input}
        type="file"
        accept=".pdf,application/pdf"
        aria-label="选择个人清单文件"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void start(f);
        }}
      />
      <button
        className="outline"
        disabled={busy || loading}
        onClick={() => input.current?.click()}
      >
        <FileText size={16} />
        {loading ? status : saved ? "选择替换文件" : "选择 PDF"}
      </button>
      {loading && (
        <button
          className="outline"
          onClick={() => {
            current.current?.abort();
            setLoading(false);
          }}
        >
          停止读取
        </button>
      )}
      {error && <p role="alert">{error}</p>}
      {draft && (
        <>
          <p className="note">
            按文字线索标注条件，未验证真伪和时效。请展开核对原件，排除豁免或不适用条目。
          </p>
          {!!draft.scans.length && (
            <p className="note">
              第 {draft.scans.join("、")} 页使用了本地
              OCR。请对照原件核实数字、否定词和条件。
              {draft.low.length > 0 &&
                "识别置信度偏低的页码：" + draft.low.join("、")}
            </p>
          )}
          {!!draft.empty.length && (
            <p role="alert">
              第 {draft.empty.join("、")} 页未提取到足够文字，请手动核对。
            </p>
          )}
          {mismatch ? (
            <p role="alert">文件的国家线索与{country}不符，请重新选择文件。</p>
          ) : (
            <>
              {draft.issuer.length !== 1 && (
                <p>无法唯一识别签发国家，请自行核对。</p>
              )}
              {Object.entries(draft.hits).map(([name, hits]) => (
                <div className="visaItem" key={name}>
                  <label className="task">
                    <input
                      type="checkbox"
                      checked={selected.includes(name)}
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...selected, name]
                            : selected.filter((x) => x !== name),
                        )
                      }
                    />
                    {name}
                  </label>
                  {hits.some((h) => h.notes.length) && (
                    <p className="visaRefs">
                      {[...new Set(hits.flatMap((h) => h.notes))].join("；")}
                    </p>
                  )}
                  {caution(name) && (
                    <span className="visaRefs">{caution(name)}</span>
                  )}
                  <details className="visaRefs">
                    <summary>
                      查看第 {hits.map((h) => h.page).join("、")} 页文字片段
                    </summary>
                    {hits.map((h) => (
                      <p key={h.page}>
                        第 {h.page} 页 · {h.ocr ? "OCR 识别" : "文字提取"} · …
                        {h.excerpt}…
                      </p>
                    ))}
                  </details>
                </div>
              ))}
              <label className="task">
                <input
                  type="checkbox"
                  checked={confirmed}
                  onChange={(e) => confirmProfile(e.target.checked)}
                />
                已确认适用于本次{country}申请，保存所选类别和页码
                {saved ? "并替换原进度" : ""}
              </label>
              <button
                className="primary"
                disabled={busy || !confirmed || !selected.length}
                onClick={async () => {
                  const items = Object.fromEntries(
                    selected.map((n) => [n, draft.hits[n].map((h) => h.page)]),
                  );
                  if (
                    await patch({
                      personal: {
                        country: c.profile.destination,
                        items,
                        done: [],
                      },
                    })
                  )
                    setDraft(null);
                }}
              >
                确认导入 {selected.length} 项
              </button>
            </>
          )}
          <button
            className="outline"
            disabled={busy}
            onClick={() => setDraft(null)}
          >
            取消导入
          </button>
        </>
      )}
      {saved && !draft && (
        <>
          <p>
            个人清单进度 {saved.done.length} / {names.length}
          </p>
          <p className="muted">
            由你确认的类别，独立于历史参考。更改申请条件或重置会话将清除个人清单。
          </p>
          {names.map((name, i) => (
            <label key={name} className="task">
              <input
                type="checkbox"
                disabled={busy}
                checked={saved.done.includes(i)}
                onChange={(e) =>
                  patch({
                    personal: {
                      ...saved,
                      done: e.target.checked
                        ? [...saved.done, i]
                        : saved.done.filter((j: number) => j !== i),
                    },
                  })
                }
              />
              {name} · 第 {saved.items[name].join("、")} 页
              {gaps.includes(name) ? " · 补充参考缺口" : ""}
            </label>
          ))}
          {!!uncovered.length && (
            <p className="note">
              历史参考未单列且你尚未选中的类别（不代表必交）
              <br />
              {uncovered.join("、")}
            </p>
          )}
          <button
            className="outline"
            disabled={busy}
            onClick={() =>
              confirm("移除本会话的个人清单和准备进度？") &&
              patch({ personal: "remove" })
            }
          >
            移除个人清单
          </button>
        </>
      )}
    </div>
  );
}
