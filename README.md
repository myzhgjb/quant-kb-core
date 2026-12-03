# quant-kb-core — 量化知识提取与检索（研报知识抽取精简实现）

> 用 Python 标准库实现一条完整的「研报 → 实体 → 四元组 → 知识图谱 → 自然语言查询 → 持久化缓存」链路。零第三方依赖，Windows + Python 3.13 开箱即跑。

本项目是「GitHub 简历贡献」系列金融领域的第二站，思想借鉴真实开源项目 **QuantMind** 的研报知识抽取理念：把非结构化研报里的财务事实抽成可查询的知识图谱。这里用「词典 + 正则」替代重量级 NLP 模型，保留完整架构闭环，方便阅读、测试与二次开发。

> **免责声明：本项目仅供工程演示与技术学习，研报与财务数据均为虚构模拟数据，不构成任何投资建议或金融决策依据。**

## 一、它解决什么问题

| 痛点 | 本项目的解法 |
| --- | --- |
| 研报是长文本，财务数字散落在段落里 | `ReportParser` 按【章节】与空行切成结构化段落 |
| 公司、指标、时间写法不统一 | `EntityExtractor` 用词典归一（营收 → 营业收入，三季度 → 2025Q3） |
| 指标与数字难以自动配对 | `RelationBuilder` 按小句就近配对，识别同比增速与下降符号 |
| 抽出来的事实不好查 | `KnowledgeGraph` 建 4 节点 + 3 边，支持多条件/按实体反查 |
| 重复解析浪费时间 | `FactCache` 用 pickle 落盘，按 Fact.key() 幂等增量更新 |
| 用户想用自然语言提问 | `QueryEngine` 把「贵州茅台2025年营收」转成图查询条件 |

## 二、核心架构

```
  模拟研报文本（标题 + 【章节】 + 段落）
        │
        ▼
  ReportParser.parse_many()       # 段落切分
        │  list[Paragraph]
        ▼
  EntityExtractor.extract()       # 公司/行业/指标/数值/时间
        │
        ▼
  RelationBuilder.build()         # 公司-指标-数值-时间 四元组
        │  list[Fact]
        ├──► KnowledgeGraph        # add_fact -> 4 节点 + 3 边 -> 多条件查询
        └──► FactCache             # pickle 落盘 + merge 幂等去重
                 │
                 ▼
  QueryEngine.answer(question)    # 自然语言 -> 条件 -> 事实 + 原文回答
```

关键设计：

- **Fact 是一等公民**：`(company, metric, value, unit, period, source, confidence)` 冻结数据类，既是缓存去重键，也是图谱建节点的依据。
- **上下文继承**：小句里没写公司/时间时，自动继承段落乃至研报的最新公司与时间，避免漏抽（如「营业收入1200亿元」继承上文「宁德时代 / 2025Q2」）。
- **就近配对 + 单位优先**：一个指标匹配最近的带单位数字；「同比增长 23%」归一成 `营业收入同比增速 = 23%`，「下降 5%」记为负值。
- **查询有回退**：问「营收」时若没有绝对值事实，自动尝试「营收同比增速」；问「净利润」时尝试「归母净利润」。

## 三、目录结构

```
quant-kb/
├── src/
│   ├── __init__.py
│   ├── models.py       # Paragraph / Entity / Fact 数据结构
│   ├── parser.py       # ReportParser：研报段落切分
│   ├── extractor.py    # EntityExtractor：词典 + 正则实体抽取
│   ├── relations.py    # RelationBuilder：四元组关系构建
│   ├── graph.py        # KnowledgeGraph：内存图与查询
│   ├── cache.py        # FactCache：pickle 持久化与增量去重
│   ├── query.py        # QueryEngine：自然语言事实查询
│   ├── reports.py      # 3 篇模拟研报
│   └── cli.py          # 命令行演示入口
├── tests/
│   ├── test_core.py    # 18 项单元测试
│   └── make_screenshots.py
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
├── logs/               # 运行后生成 facts.pkl（.gitignore 忽略）
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

Python 3.8+，无需 pip 安装任何包。生成截图时才需要 Pillow（可选）。

### 步骤 1：运行核心演示

```bash
cd quant-kb
python -m src.cli demo
```

实际输出（节选）：

```
[1] 灌入 3 篇模拟研报
  [OK] 贵州茅台2025年三季报点评 -> 3 段落
  [OK] 宁德时代2025年中报分析 -> 3 段落
  [OK] 比亚迪2025年年报前瞻 -> 3 段落

[2] 实体抽取（规则 + 词典）
  company  : 宁德时代->宁德时代
  metric   : 营业收入->营业收入, 净利润->净利润, 毛利率->毛利率
  number   : 2025->, 1200->亿元, 12->%, 25->%, 24->%
  time     : 2025年二季度->2025Q2

[3] 关系构建：公司-指标-数值-时间
  共构建 15 条事实（前 8 条）
  贵州茅台 | 营业收入同比增速 | 23.0% | 2025Q3
  宁德时代 | 营业收入 | 1200.0亿元 | 2025Q2
```

见截图 `screenshots/01-cli-demo.png`：

![CLI 演示](screenshots/01-cli-demo.png)

演示依次验证五件事：

1. **解析**：3 篇研报各切出 3 个段落，章节名保留。
2. **抽取**：一段原文同时抽到公司、行业、3 个指标、5 个数字与 1 个时间。
3. **关系**：构建 15 条四元组事实，如「贵州茅台 | 营业收入同比增速 | 23.0% | 2025Q3」。
4. **查询**：「贵州茅台2025年营收」「宁德时代毛利率」「比亚迪2025年净利润」均返回事实；未指明公司时明确提示。
5. **图谱与缓存**：31 个节点 / 45 条边 / 15 条事实；缓存重复加载新增 0 条，验证幂等。

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出：`Ran 18 tests ... OK`，覆盖研报解析、实体抽取、关系构建、图查询、持久化、事实查询六大类。

![单元测试](screenshots/02-unit-tests.png)

### 步骤 3：只打印全部事实

```bash
python -m src.cli facts
```

按「公司 | 指标 | 数值+单位 | 时间」逐行输出构建出的全部事实，便于人工核对抽取质量。

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
python tests/make_screenshots.py
```

脚本用专用 Python 解释器运行真实 CLI 与 unittest，把 stdout/stderr 合并渲染成 PNG，字体固定为 `C:/Windows/Fonts/msyh.ttc`。

## 五、扩展方向

- 在 `METRIC_ALIASES` 增加指标别名即可让更多财务字段进入抽取流程；在 `COMPANY_INDUSTRY` 增加公司即可扩展覆盖范围。
- 把 `EntityExtractor` 换成基于 LLM 的实体识别服务，其余模块（关系、图谱、缓存、查询）无需改动。
- `FactCache` 可替换为 SQLite / 向量库，接口保持 `merge / save / load` 不变。

## 六、与原版 QuantMind 的差距

这是教学向精简实现，刻意省略了：PDF/网页真实抓取与版面还原、NLP 模型或 LLM 抽取、嵌套财务科目与合并报表口径处理、实体消歧与跨文档指代、向量检索与重排序、Web 可视化界面。保留的是最核心的设计思想——**非结构化文本 → 结构化事实 → 可查询图谱 → 可持久化缓存**。核心代码约 630 行，适合作为理解「研报知识抽取」的入口。

## 七、许可

MIT — 可自由使用、修改、商用。**仅供工程演示，不构成投资建议。**
