# 风控知识图谱系统 (Risk Control Knowledge Graph)

基于本体论（Ontology）构建的金融风控知识图谱系统，结合GraphRAG技术实现智能风险分析。

## 项目简介

本项目将扁平的SBA贷款数据转化为知识图谱，赋予数据拓扑关联能力。通过GraphRAG（基于图谱的检索增强生成）技术，结合大语言模型（LLM）实现智能化的风险分析与解释。

### 核心特性

- **知识图谱构建**：将CSV数据导入为实体-关系模型的知识图谱
- **风险分析引擎**：计算违约率、风险敞口、集中度风险等指标
- **GraphRAG检索**：提取借款人的局部网络环境（Ego-Graph）
- **LLM智能分析**：结合DeepSeek-R1实现风险研判报告生成
- **双引擎架构**：量化评分 + 认知解释

## 项目结构

```
Palantir_test/
├── .traerules/
│   └── ontology/
│       ├── scripts/
│       │   ├── risk_ontology.py        # 核心脚本：数据导入、风险分析、图谱操作
│       │   ├── graph_retriever.py      # GraphRAG检索模块
│       │   └── deepseek_risk_analyzer.py  # DeepSeek-R1风险分析脚本
│       ├── references/
│       │   └── risk_schema.md          # 风险本体论文档
│       ├── SKILL.md                    # Skill说明文档
│       └── USAGE.md                    # 详细使用文档
├── memory/
│   └── ontology/
│       └── graph.jsonl                 # 知识图谱数据文件
└── data/
    └── sba_loans.csv                   # 原始SBA贷款数据
```

## 快速开始

### 环境要求

- Python 3.8+
- 无需额外依赖（使用Python标准库）

### 基本命令

```powershell
# 进入项目目录
cd d:\ProgramData\Palantir_test

# 查看帮助
python .traerules\ontology\scripts\risk_ontology.py -h

# 导入CSV数据
python .traerules\ontology\scripts\risk_ontology.py import-csv --file "data/sba_loans.csv" --limit 1000

# 查看图谱统计
python .traerules\ontology\scripts\risk_ontology.py stats --graph memory/ontology/graph.jsonl
```

## 功能模块

### 1. 数据导入

```powershell
# 导入CSV数据到知识图谱
python .traerules\ontology\scripts\risk_ontology.py import-csv --file "data/sba_loans.csv" --limit 1000 --graph memory/ontology/graph.jsonl
```

### 2. 风险分析

```powershell
# 按行业计算违约率
python .traerules\ontology\scripts\risk_ontology.py default-rate --by industry --graph memory/ontology/graph.jsonl

# 按银行计算违约率
python .traerules\ontology\scripts\risk_ontology.py default-rate --by bank --graph memory/ontology/graph.jsonl

# 计算集中度风险
python .traerules\ontology\scripts\risk_ontology.py concentration --by industry --top 10 --graph memory/ontology/graph.jsonl

# 风险汇总报告
python .traerules\ontology\scripts\risk_ontology.py risk-summary --by industry --graph memory/ontology/graph.jsonl
```

### 3. GraphRAG子图提取

```powershell
# 提取借款人的风控上下文
python .traerules\ontology\scripts\risk_ontology.py graphrag-extract --id borr_76e84d63 --depth 2 --format text --graph memory/ontology/graph.jsonl

# 生成风险解释报告
python .traerules\ontology\scripts\risk_ontology.py risk-report --id borr_76e84d63 --graph memory/ontology/graph.jsonl
```

### 4. 工具调用接口

```powershell
# 获取行业违约率
python .traerules\ontology\scripts\risk_ontology.py tool-call --tool get_industry_default_rate --naics 332812 --graph memory/ontology/graph.jsonl

# 计算借款人风险分数
python .traerules\ontology\scripts\risk_ontology.py tool-call --tool calculate_borrower_risk_score --borrower borr_76e84d63 --graph memory/ontology/graph.jsonl

# 获取银行风险画像
python .traerules\ontology\scripts\risk_ontology.py tool-call --tool get_bank_risk_profile --bank "First National" --graph memory/ontology/graph.jsonl
```

### 5. DeepSeek-R1智能分析

```powershell
# 使用DeepSeek-R1进行风险分析
python .traerules\ontology\scripts\deepseek_risk_analyzer.py --id borr_76e84d63 --graph memory/ontology/graph.jsonl
```

## 实体模型

### 实体类型

| 实体类型 | 说明 | ID前缀 |
|---------|------|--------|
| Borrower | 借款人/企业 | borr_ |
| Bank | 贷款银行 | bank_ |
| Loan | 贷款记录 | loan_ |
| Industry | 行业分类 | ind_ |
| Franchise | 特许经营品牌 | fran_ |

### 关系类型

| 关系类型 | 起始实体 | 目标实体 | 说明 |
|---------|---------|---------|------|
| borrows_from | Borrower | Bank | 借款人从银行借款 |
| has_loan | Borrower/Bank | Loan | 持有/发放贷款 |
| operates_in | Borrower | Industry | 所属行业 |
| belongs_to_franchise | Borrower | Franchise | 所属特许品牌 |

## 风险评分模型

系统采用多维度风险评分模型（满分100分）：

| 维度 | 权重 | 说明 |
|------|------|------|
| 个人违约历史 | 40% | 借款人历史违约记录 |
| 同行违约率 | 30% | 同银行借款人违约情况 |
| 行业风险 | 20% | 所属行业违约率 |
| 贷款特征 | 10% | 贷款金额、期限等 |

风险等级划分：
- **低风险（绿色）**：80-100分
- **中等风险（黄色）**：60-79分
- **较高风险（橙色）**：40-59分
- **高风险（红色）**：0-39分

## 架构设计

### 双引擎架构

```
┌─────────────────────────────────────────────────────────────┐
│                    风控知识图谱系统                           │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────┐        ┌─────────────────────────┐    │
│  │   量化引擎       │        │      认知引擎            │    │
│  │  (Quantitative)  │        │    (Cognitive LLM)      │    │
│  ├─────────────────┤        ├─────────────────────────┤    │
│  │ • 风险评分计算   │        │ • 风险解释报告生成       │    │
│  │ • 违约率统计    │        │ • 风险传导路径识别       │    │
│  │ • 集中度分析    │        │ • 隐藏风险链条发现       │    │
│  │ • 敞口计算      │        │ • 预警建议生成          │    │
│  └────────┬────────┘        └───────────┬─────────────┘    │
│           │                             │                   │
│           └──────────┬──────────────────┘                   │
│                      │                                      │
│              ┌───────▼───────┐                              │
│              │  GraphRAG     │                              │
│              │  检索模块      │                              │
│              └───────┬───────┘                              │
│                      │                                      │
│              ┌───────▼───────┐                              │
│              │  知识图谱      │                              │
│              │  (JSONL)      │                              │
│              └───────────────┘                              │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### GraphRAG工作流程

```
1. 子图提取
   借款人ID → Ego-Graph → 1阶/2阶邻居

2. Prompt生成
   Ego-Graph → 结构化文本 → LLM上下文

3. LLM分析
   上下文Prompt → DeepSeek-R1 → 风险研判报告
```

## 开发规范

- 所有路径使用相对路径
- IP地址使用软编码（环境变量）
- 代码必须包含中文注释

## 文档

- [使用文档](.traerules/ontology/USAGE.md) - 详细的命令使用说明
- [本体论文档](.traerules/ontology/references/risk_schema.md) - 实体和关系定义
- [Skill说明](.traerules/ontology/SKILL.md) - Skill功能说明

## 许可证

内部项目，仅供学习和研究使用。
