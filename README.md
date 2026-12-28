# TravelAgent · 旅行决策助手

用中文描述一次旅行，在同一会话中准备签证资料、比较机票、试算预算和安排每日路线。项目采用 **LangGraph 单 Agent + Python 业务工作流**。开启模型理解后，模型先识别自然语言意图、上下文与自我纠正，程序负责校验输入、计算价格、保护已确认信息，并标出证据不足的结论。

**快速体验**　[离线运行](#离线运行) · [演示脚本](#演示脚本) · [系统架构](#系统架构) · [测试](#测试) · [限制与计划](#限制与计划)

![在同一组往返航段和票规下，比较三个模拟卖家的全团价格与必要费用](docs/market-demo.png)

*离线演示截图。两人往返的三份模拟报价分别为 4,800、4,900 和 5,100 元。展开第三份可看到票面价 4,500 元，另有 600 元必要费用。*

## 功能与边界

| 模块 | 已实现 | 使用条件 |
| --- | --- | --- |
| 多轮咨询 | 会话切换、历史恢复、修改确认、撤销路线、跨话题继续咨询 | Web 会话与 CLI 线程分别保存 |
| 签证 | 分轮收集申请条件，区分申根通用、中国递交、国家指引，展示来源及待核实项 | 公开演示只读取历史样本，不能确认最新政策或获签结果 |
| 证据校验 | 草稿结构检查、来源与引文定位、风险路由、批量复核、修复及渲染 | 独立 Validation Workflow，语义复核需要模型，并非每个请求都经过全部阶段 |
| 航班 | 模拟报价、快照导入、日期平移、按总价与用时筛选，同票规则分组 | SerpApi、Duffel 适配器需要单独配置；无出票能力 |
| 行程 | 法国、荷兰、挪威部分城市的 3–14 天建议路线，支持修改、撤销、跨日与早晚航班预览 | 航班联动要求日期、人数及单城路线匹配 |
| 预算 | 选择已保存报价后试算余额，调整四项分配比例，对照巴黎历史消费样本 | 多人票价口径未确认时暂停计算，消费样本不代表实时房价 |
| 酒店、地图、监测、报告 | 提供页面和能力状态接口 | 后端服务未开放 |

## 离线运行

以下命令使用 Windows CMD，验证环境为 Python 3.13、Node.js 24 和 npm。首次安装需要联网下载依赖。安装完成后，下面两个演示均可在无 API Key、无模型缓存的环境中运行。请使用虚构的旅行信息。

### 1. 克隆与安装

```bat
git clone https://github.com/X-COUPS/TravelAgent.git
cd TravelAgent
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-web.txt
```

仅运行命令行时可将安装文件换为 `requirements.txt`。若系统没有 `py`，可用已配置的 Python 3.13 执行 `python -m venv .venv`。

### 2. 启动 Web 演示

```bat
cd webui
npm ci
npm run build
cd ..
.venv\Scripts\python.exe offline_demo.py
```

打开 [旅行工作台](http://127.0.0.1:8768/) 或 [Swagger 接口文档](http://127.0.0.1:8768/docs)。按 Ctrl+C 停止。前端由 FastAPI 直接托管，无需再启动 Vite。默认在项目根目录初始化 `travel_demo.sqlite3`，重新打开同一浏览器可恢复会话。

[演示入口](offline_demo.py) 关闭在线报价和模型辅助，向现有 VisaService 注入空向量召回结果，保留原有的历史文件校验、追问与来源展示。Google 航班在线搜索在此模式不可用。完整检索环境使用的其他入口见下文。

### 3. 查看 LangGraph 工具循环

```bat
.venv\Scripts\python.exe main.py --mode demo --thread interview
```

输入 `法国签证和机票`，观察模型节点、工具调用和工具返回，再输入 `/exit`。此模式使用脚本化模型和占位工具，便于观察状态流转。线程记录默认保存在 `data/demo.sqlite`。

## 演示脚本

1. 在首页输入“法国旅游签证需要哪些材料？”，按轮次回复“十天，中国大陆普通护照，上海”“上海，成年人，在读研究生”“父母，是”。查看来源日期、适用范围与尚未核实的内容。
2. 进入 **航班比价 → 跨平台比价**，保留默认条件并搜索。展开卖家核对费用，切换日期或勾选托运行李。只有航段、时间、票价代码、行李与退改等条件匹配，程序才计算同组价差。
3. 在 AI 对话中输入 `/route 从北京出发去法国旅游7天；城市=巴黎、里昂`，接着输入 `/edit 节奏=轻松` 和 `/undo`。也可以在行程规划页操作。
4. 输入“查北京到巴黎的往返机票”，在查询卡片选机场，再输入“继续签证”和“继续查机票”，检查话题切换是否保留草稿。实时卖家报价、加入备选及后续试算需要在线数据源。

## 系统架构

```mermaid
flowchart TD
    CLI["main.py"] -->|demo / live| G["LangGraph · MessagesState"]
    G --> M["model"]
    M -->|有工具调用| T["ToolNode"]
    T --> M
    M -->|完成| OUT["CLI 输出"]
    G --- CP[("SQLite Checkpointer")]
    UI["React + TypeScript + Vite"] -->|REST / SSE| API["FastAPI · webapp.py"]
    API --- DB[("SQLite 会话与备选")]
    CLI -->|visa| V["VisaService"]
    API --> R["会话恢复与意图分流"]
    R --> V
    R --> F["航班查询与报价比较"]
    R --> P["路线与预算试算"]
    F -->|显式选择报价| P
    V -->|离线或明确命令| L["本地规则与命令处理"]
    V -->|启用模型理解| N["DeepSeek · 意图、字段、原文与纠正"]
    N -->|只读或工具意图| R2["已有视图、航班草稿或路线入口"]
    N -->|签证或修改| D["Pydantic + Python · 原文、否定、类型与业务约束"]
    D -->|条件修改| C["暂存候选，等待确认"]
    C -->|确认| A
    D -->|明确且合法| A["ApplicantProfile + TravelContext"]
    D -->|校验失败| X["保留正式状态"]
    L --> A
    A -->|缺必要条件| Q["按主题追问"]
    A -->|条件足够| E["签证检索与来源定位"]
    E -->|历史资料| H["标明适用范围和日期"]
    E -->|启用模型的校验路径| W["草稿校验 → 风险路由 → 复核 → 修复"]
    H --> API
    W --> API
```

### Agent 工作流程

- **分清入口**。CLI 的 [工具循环](travel_agent/graph.py) 使用 LangGraph；[Web 入口](webapp.py) 先恢复当前会话，按请求调用对应工作流。SSE 返回执行阶段与最终结果。
- **保护状态**。[签证服务](travel_agent/visa_service.py) 分阶段处理输入。[对话解析器](travel_agent/dialogue.py) 接收本轮输入、已记录字段、最近追问项和近三次变更的字段名。明确更正直接提交，例如“24天，哦不对，25天”记录为 25 天。比较不改行程，条件修改待确认，独立字段可以先保存。模型请求或结构解析失败最多重试一次，仍失败时保留正式资料。询价草稿与正式旅行资料分开保存。
- **限制模型权限**。[跨模块查询](travel_agent/web_context.py) 只接受允许的只读视图。[验证工作流](travel_agent/validation/workflow.py) 将草稿与可公开回答分开，无法定位依据时保留不确定性。
- **计算可复查**。航班备选从服务端缓存引用，预算按分分配。联动时间轴基于机场当地时间生成预览，不直接覆盖基础路线。

### 技术栈与目录

Python、FastAPI、Pydantic、LangGraph、SQLite、SSE、React、TypeScript、Vite、Lucide、unittest、Playwright。完整检索实验另用 Sentence Transformers、NumPy 与 Chroma。

| 路径 | 责任 |
| --- | --- |
| `main.py`、`webapp.py`、`offline_demo.py` | CLI、Web 和无密钥演示入口 |
| `travel_agent/` | 业务状态、签证、检索、报价、日程和预算 |
| `travel_agent/validation/` | 数据契约、校验、风险分流、复核与修复 |
| `webui/` | React 源码、锁文件、构建与浏览器检查脚本 |
| `rag_lab/` | 检索实验、来源目录和精选历史样本 |
| `adr004_lab/`、`adr005/`、`risk_lab/`、`review_lab/`、`repair_lab/` | 架构实验，部分脚本需要另外生成输入 |
| `market_samples/`、`flight_sample.json` | 合成航班数据 |
| `tests/`、根目录 `test_*.py` | 模块、接口与集成测试 |

设计取舍见 [混合架构 ADR](ADR-003_TravelAgent架构选型.md)、[验证 ADR](adr004_lab/ADR-004.md)、[路由 ADR](adr005/ADR-005.md)、[状态保护 ADR](ADR-006_phase1_state.md)。ADR 记录各阶段判断，当前实现以对应入口和测试为准。

## 可选服务

- 命令行运行 `.venv\Scripts\python.exe main.py --mode visa --paid`，或在 CMD 执行 `set TRAVEL_WEB_EXTRACT=1` 后运行 `start_web.cmd`，进入对话页点击“开启模型理解”。切换会话或刷新后需要重新开启。两种方式均可能将当前输入和结构化旅行、申请资料发给 DeepSeek 并产生费用，请使用虚构资料。Web 开关仅授权理解输入，CLI 的 `--paid` 还允许原有证据复核。官网访问仍由 `--online` 单独控制。
- 明确命令、部分直接查询及确认仍由本地处理。模型上下文未包含完整聊天历史，省略主语、模糊时间或缺乏逐字依据的表达可能需要重新说明。关闭模型可使用原有本地规则。输入 /revert 可撤销最近一次对话资料变更，如有待确认项则先取消候选。/undo 仍用于路线编辑。

- 需要模型时，从 [.env.example](.env.example) 创建本机 `.env`，按供应商配置。Web 选项见 [webui/.env.example](webui/.env.example)。密钥只放在服务端，禁止使用 `VITE_` 存放密钥。在线搜索和模型调用可能计费。
- `start_web.cmd` 使用 8765 端口。完整签证向量检索依赖独立的 `.venv-rag`、模型与索引，缺失时请优先用上面的 8768 演示。公开仓库未打包完整语料、模型或向量数据库。`approved.json` 记录来源元数据，不代表所有原文均已随仓库提供。
- `start_serp.cmd` 在本机终端隐藏输入 SerpApi 密钥，使用 8767 端口。按去程、返程、卖家逐步查询，每一步需要确认。卖家报价可能缺少完整票规，不能直接认定为同票最低价。
- SQLite 会话通过本地浏览器标识区分，当前面向单机演示。勿直接部署到公网，也不要提交真实旅客数据、会话库或调试记录。

## 测试

在项目根目录、已安装 Web 依赖的环境执行：

```bat
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m unittest discover -s tests
.venv\Scripts\python.exe -m unittest discover -s . -p "test_*.py"
```

两条发现命令分别覆盖 `tests/` 和根目录可发现的测试。依赖独立向量环境的完整索引实验不在该范围内。测试请使用独立的本地数据库和默认离线配置。

浏览器冒烟测试需要本机 Microsoft Edge。保持 8768 演示运行，在第二个 CMD 窗口从项目根目录执行：

```bat
cd webui
if not exist screens mkdir screens
set WEB_URL=http://127.0.0.1:8768
node check-market.cjs
```

该脚本检查含费排序、托运行李、预算、手机宽度和外部请求。其他涉及在线入口的浏览器脚本需要专用模拟服务，请勿直接指向计费环境。

## 限制与计划

- 签证信息只用于准备和定位资料。文件日期、抓取日期与政策有效期不同，递交前须核对官方要求。资料来源见 [种子清单](rag_lab/seed/manifest.json) 和 [来源目录](rag_lab/schengen/approved.json)。
- 目前不支持多国签证管辖判断、实时出票、酒店预订及自动价格监测。已支持的多城路线也不等同于多航段实时联动。
- 下一步优先完善跨城交通约束与住宿预算核验，扩大复杂口语、状态冲突和资料变化的回归样本，再评估酒店数据接入。
