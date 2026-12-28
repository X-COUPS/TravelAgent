# 申根国家离线检索覆盖表

依据[欧委会各国入口](https://home-affairs.ec.europa.eu/policies/schengen/schengen-visas/applying-schengen-visa_en)建立 29 国目录。下载日期取自本机，网页可能截断、过时或混合其他签证类型。检索结果仅用于寻找候选原文，不能确认个人适用性。

在项目根目录执行 ` .\.venv-rag\Scripts\python.exe -m travel_agent.schengen_rag 荷兰 "中国递交旅游签证，怎么预约？" `。支持中文名和两位大写代码。

本国和欧委会通用结果分别排名。缺少本国资料时仅返回通用背景。旅游门户仅用于背景了解。中国递交页只对应其明确列出的范围。

|国家|代码|快照范围|片段|资料或未收录原因|
|---|---|---|---:|---|
|奥地利|AT|国家参考页|28|[Visa – BMEIA - Außenministerium Österreich](https://www.bmeia.gv.at/en/travel-stay/entrance-and-residence-in-austria/visa)|
|比利时|BE|缺本国正文|0|无有效正文或 TLS 失败 · [目录入口](https://dofi.ibz.be/fr/themes/third-country-nationals/court-sejour)|
|保加利亚|BG|缺本国正文|0|访问防护页 · [目录入口](https://www.mfa.bg/en/services-travel/consular-services/travel-bulgaria/visa-bulgaria)|
|克罗地亚|HR|国家参考页|8|[Ministry of Foreign Affairs of the Republic of Croatia - Applying for a Schengen visa for Croatia](https://mvep.gov.hr/services-for-citizens/consular-information-22802/visas-22807/issuance-procedure/applying-for-a-schengen-visa-for-croatia/262010)|
|捷克|CZ|国家参考页|5|[Schengen Visas | Ministry of Foreign Affairs of the Czech Republic](https://mzv.gov.cz/jnp/en/information_for_aliens/short_stay_visa/index.html)|
|丹麦|DK|国家参考页|16|[How to apply for a visa](https://um.dk/en/travel-and-residence/how-to-apply-for-a-visa)|
|爱沙尼亚|EE|国家参考页|38|[Application for a Schengen visa | Välisministeerium](https://vm.ee/en/consular-visa-and-travel-information/visa-information/application-schengen-visa)|
|芬兰|FI|旅游门户背景|6|[Practical tips for travellers to Finland | Visit Finland](https://www.visitfinland.com/en/practical-tips/)|
|法国|FR|国家参考页|18|[Schengen short-stay visa (foreigner in France for 3 months maximum) | Service Public](https://www.service-public.gouv.fr/particuliers/vosdroits/F16146?lang=en)|
|德国|DE|缺本国正文|0|TLS 失败或访问验证 · [目录入口](https://www.auswaertiges-amt.de/en/visa-service/visabestimmungen-node)|
|希腊|GR|缺本国正文|0|403 或路径不可用 · [目录入口](https://www.mfa.gr/en/visas/)|
|匈牙利|HU|国家参考页|28|[Short Term Stay | Konzuli tájékoztatás](https://konzinfo.mfa.gov.hu/en/short-term-stay)|
|冰岛|IS|国家参考页|5|[Apply for a visa to Iceland (Schengen-visa) | Ísland.is](https://island.is/en/get-a-visa)|
|意大利|IT|旅游门户背景|5|[Documents needed to travel to Italy - Italia.it](https://www.italia.it/en/italy/practical-information/travel-document-italy)|
|拉脱维亚|LV|旅游门户背景|7|[Travelling to Latvia, visas, customs procedures | latvia.travel](https://www.latvia.travel/en/travelling-latvia-visas-customs-procedures)|
|列支敦士登|LI|缺本国正文|0|原页无有效正文，备用页仅历史背景 · [目录入口](https://www.llv.li/en/individuals/migration-and-integration/immigration/visa)|
|立陶宛|LT|缺本国正文|0|动态空页或 403 · [目录入口](https://www.migracija.lt/en/stay-less-than-3-months)|
|卢森堡|LU|多领区递交地点|2|[Where to apply ? - Embassy of Luxembourg in Beijing](https://pekin.mae.lu/en/service_citoyens/visa-immigration/where-tp-apply.html)|
|马耳他|MT|国家参考页|7|[Central Visa Unit Sec Page - Schengen Visa - Identità](https://identita.gov.mt/central-visa-unit-sec-page-schengen-visa/)|
|荷兰|NL|中国申请页和旅游清单|24|[Applying for a Schengen visa for the Netherlands in China | NetherlandsWorldwide](https://www.netherlandsworldwide.nl/visa-the-netherlands/schengen-visa/apply-china)|
|挪威|NO|中国申请页和旅游清单|34|[Visitor's visa - Norway in China](https://www.norway.no/en/china/services-info/visitors-visa-res-permit/visitors-visa/)|
|波兰|PL|国家参考页|9|[VISAS - Ministry of Foreign Affairs Republic of Poland - Gov.pl website](https://www.gov.pl/web/diplomacy/visas)|
|葡萄牙|PT|国家参考页|3|[gov.pt](https://www.gov.pt/servicos/pedir-um-visto-schengen-de-curta-duracao)|
|罗马尼亚|RO|多种签证类别|54|[eViza | Ministerul Afacerilor Externe](https://eviza.mae.ro/TypeOfVisa)|
|斯洛伐克|SK|入境背景|7|[Entry of foreigners on the territory of the Slovak Republic - WebJET 8](https://employment.gov.sk/en/information-foreigners/entry-residence/entry-foreigners-on-territory-slovak-republic.html)|
|斯洛文尼亚|SI|入境及居留|46|[Entry and residence | GOV.SI](https://www.gov.si/en/topics/entry-and-residence/)|
|西班牙|ES|缺本国正文|0|403 或页面不存在 · [目录入口](https://www.exteriores.gob.es/Consulados/londres/en/ServiciosConsulares/Paginas/Consular/Visados-Schengen.aspx)|
|瑞典|SE|国家参考页|10|[Visiting Sweden - Sweden Abroad](https://www.swedenabroad.se/en/about-sweden-non-swedish-citizens/going-to-sweden/visiting-sweden/)|
|瑞士|CH|国家参考页|63|[FAQ – Entry](https://www.sem.admin.ch/en/faq-entry)|
|欧委会|EU|申根通用|8|[Applying for a Schengen visa - Migration and Home Affairs](https://home-affairs.ec.europa.eu/policies/schengen/schengen-visas/applying-schengen-visa_en)|

## 刷新流程

用普通项目虚拟环境执行 `python rag_lab/schengen/download.py official` 等注册表任务。每次更新相应 .log.json，快照按 SHA-256 保存。核对正文、国家、用途、语言和领区后手动更新 approved.json。仅 approved.json 指定的快照可通过 RAG 环境执行 `python rag_lab/schengen/build.py` 重建索引。下载失败或未批准的页面不会自动上线。保留独立索引，未修改法国 Chroma 或生产来源白名单。

## 申根 Agent 实验入口

在项目根目录用主环境运行 `.\.venv\Scripts\python.exe -m travel_agent.schengen_agent "荷兰旅游签证，学生如何准备材料？"`。默认离线，增加 `--refresh` 只重新下载指定官网。增加 `--live` 将问题与官网资料交给配置的 DeepSeek，可能产生费用。仅用于单目的地、中国大陆递交、短期旅游场景。多国行程请先确认主管国家。旅游门户不参与实时复核。超长整页超出输入限额时会跳过，候选来源列表不表示全部被引用。

新增 [荷兰中国旅游清单](https://www.netherlandsworldwide.nl/visa-the-netherlands/checklist-schengen-visa-tourism/china) 和 [挪威个人旅游清单](https://www.norway.no/contentassets/60bb6d75d7424c8c9fa49f2fb403e519/correct-lists/checklist_tourist_english-and-chinese.pdf)。挪威 PDF 页脚日期为 2024-03-22，提取后表格顺序可能变化。共 25 份文档，431 个片段。新增文档以 doc_id 区分，同一国家可对应多份来源。

## 个人咨询

使用主环境运行 `python -m travel_agent.schengen_agent --chat`。预约优先询问目的地和递交地区，询问费用会追加年龄和目的。完整清单仍需完整画像。使用 /profile、/reset、/exit 查看、重置、退出。默认只做规则提取，退出后清空。

`--chat --live` 需要付费模型，已通过证据检查的候选声明还要逐条核对个人条件。只有 applicable 可以继续展示为已复核内容。一般参考类别不等同于个人必交。额外启用 `--extract` 将符合条件的本轮原话发给模型，敏感信息规则无法保证完整脱敏，请勿输入身份信息或联系方式。模型只建议一个缺失字段，需用户确认后生效。

## 申根入口的离线评测和追踪

从项目根目录运行 PowerShell 命令。评测会覆盖根目录的 visa_eval_report.json，断言失败返回非零状态。需要已有本地索引和两个虚拟环境。

~~~powershell
.\.venv\Scripts\python.exe -B -m travel_agent.visa_eval
.\.venv\Scripts\python.exe -B -m travel_agent.schengen_agent --chat --trace visa_turns.jsonl
~~~

评测前四例运行实际本地检索，检查指定文档命中、国家范围、来源展示和导航提示。耗时按最近秩计算，包含启动检索子进程的时间。其余为离线边界、多轮会话、模拟超时和合成证据复核。通过不代表政策正确或材料完整。

--trace 按轮追加记录，保留国家和文档标识，不写问题、画像、证据正文或回答。请选择可写路径。events 中父阶段包含子阶段，不能相加。model_calls 计调用尝试，total_tokens 为 null 表示有调用缺少用量，reported_tokens 仅统计已返回的用量。模拟调用不计费。

用 sources 将本轮 L/W 编号映射回目录标识。hits 是原始检索结果，可能重复。sources 也可能来自快照补充或官网刷新。context 是送入草稿模型的来源。draft_refs 只统计通过结构检查后可识别的引用。kept_refs 是修复后保留的事实依据，reference_refs 仅支持类别提示。validated 表示校验流程有结果，仍应检查 metrics 中待核实和拦截条数。没有调用模型时不会出现模型引用字段。

### 复用检索进程与历史材料参考

同一个 Python 进程内，多轮聊天和评测复用一个延迟启动的 RAG 子进程。首轮加载模型和索引，后续串行查询。更新索引后需重启应用。每次单独运行 CLI 仍会冷启动。Trace 的 worker 为 cold 或 warm，rag_ms 的 load、encode、rank 以毫秒记录，未含父子进程通信。进程退出后下次查询会重新加载。

默认离线材料查询会从已校验摘要和日期的中国递交旅游清单列出原文主题，主题不表示个人适用或强制要求。以下命令仅在明确需要付费模型复核时使用，会向已配置的模型发送问题和历史清单，多轮场景还会发送已收集的画像。

~~~powershell
.\.venv\Scripts\python.exe -B -m travel_agent.schengen_agent "挪威旅游签证材料" --snapshot --trace snapshot.jsonl
~~~

--snapshot 与 --live、--refresh 互斥。历史模式只接收固定材料类别和对应本地编号，逐条强制送审，不发布费用、时效或流程结论。普通 --live 官网失败时不会自行调用模型复核历史资料。仅有背景资料的国家继续显示导航。
