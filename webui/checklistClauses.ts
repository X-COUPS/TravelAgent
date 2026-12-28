// Scope local cues to clauses containing the material. No text enters a prompt.
export type Hit = {
  page: number;
  excerpt: string;
  notes: string[];
  ocr: boolean;
};
type Profile = { age?: string; occupation?: string; funding?: string };
const audiences: [RegExp, keyof Profile, string, string][] = [
  [
    /未成年|儿童|\bminors?\b|\bchildren\b|mineurs?/i,
    "age",
    "未成年",
    "未成年人",
  ],
  [
    /仅限学生|在读学生|学生需|\bstudents?\b|étudiants?/i,
    "occupation",
    "在读学生",
    "学生",
  ],
  [
    /在职人员|受雇人员|\bemployees?\b|salariés?/i,
    "occupation",
    "在职",
    "在职人员",
  ],
  [/退休人员|\bretirees?\b|retraités?/i, "occupation", "退休", "退休人员"],
  [
    /父母出资|父母资助|sponsored by (?:their )?parents/i,
    "funding",
    "父母出资",
    "父母出资",
  ],
];
export function inspectClauses(
  text: string,
  term: RegExp,
  profile: Profile,
  page: number,
  ocr: boolean,
): Hit | undefined {
  const rows = text
    .split(/(?:[。！？；;•]|\.\s+|\n+)/u)
    .map((row) => row.trim())
    .filter(Boolean);
  if (!term.test(rows.join(" "))) return;
  const snippets: string[] = [];
  const notes = new Set<string>();
  let exempt = false,
    positive = false;
  for (let i = 0; i < rows.length; i++) {
    let part = rows[i];
    if (
      !term.test(part) &&
      rows[i + 1] &&
      !term.test(rows[i + 1]) &&
      term.test(part + " " + rows[i + 1])
    )
      part += " " + rows[i + 1];
    if (!term.test(part)) continue;
    if (i > 0 && /[:：]$/.test(rows[i - 1]) && rows[i - 1].length < 75)
      part = rows[i - 1] + " " + part;
    if (
      rows[i + 1] &&
      /^(?:is |are |must |not |无需|不必|必须|需要|免交)/i.test(rows[i + 1])
    )
      part += " " + rows[i + 1];
    const match = term.exec(part);
    if (!match) continue;
    const clause = part
      .slice(
        Math.max(0, match.index - 110),
        match.index + match[0].length + 150,
      )
      .trim();
    const neg =
      /无需|不必|免交|免于|免除|不需要|不适用|可免|豁免|非必需|\b(?:exempt(?:ed)?|optional|not (?:required|necessary|applicable)|do not (?:need|have) to|no need to|need not|not mandatory|non requise?|pas obligatoire|pas nécessaire|facultatif|dispensée?s?)\b/i.test(
        clause,
      );
    const condition =
      /如果|如有|若|仅限|仅当|除外|除非|视情况|适用于|\b(?:only|unless|except|provided that|where applicable|if|si|uniquement|sauf)\b/i.test(
        clause,
      );
    const forbidden = /不得|禁止|不能|不可|切勿|\b(?:must not|may not|shall not|do not|not allowed|interdit|ne doit pas)\b/i.test(clause) && !neg;
    if (forbidden) notes.add("涉及禁止或限制，请核对原文");
    const requirement =
      /须|必须|应提交|需提供|\b(?:must|required|mandatory|obligatoire)\b/i.test(
        clause,
      );
    const duration = clause.match(
      /(?:最近|近|过去|至少|不超过|last |past |at least |within )[\d一二三四五六七八九十]{1,3}\s*(?:个?月|天|年|months?|days?|years?)/i,
    );
    if (duration) notes.add("留意期限「" + duration[0] + "」");
    if (/原件|正本|\boriginals?\b/i.test(clause)) notes.add("涉及原件");
    if (/翻译|译文|translat(?:ed|ion)|traduction/i.test(clause))
      notes.add("涉及翻译");
    if (neg) {
      exempt = true;
      notes.add("可能有豁免或非必交说明");
    }
    if (condition) notes.add("有适用条件");
    if (requirement && !neg && !forbidden) {
      positive = true;
      notes.add("有提交要求措辞");
    }
    for (const [cue, key, value, label] of audiences) {
      if (cue.test(clause))
        notes.add(
          label +
            (profile[key] && profile[key] !== value
              ? " · 与当前资料不同，请核对适用人"
              : "相关"),
        );
    }
    if ((neg || condition) && snippets.length >= 3) snippets[2] = clause;
    else if (snippets.length < 3) snippets.push(clause);
  }
  if (exempt && positive) notes.add("同页同时出现要求和例外，请逐条核对");
  return { page, ocr, notes: [...notes], excerpt: snippets.join(" … ") };
}
