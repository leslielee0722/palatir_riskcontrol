# GraphRAG智能风控分析 Spec

## Why
传统风控模型缺乏对实体关系的深度理解，难以捕捉借款人、银行、行业之间的复杂关联风险。大语言模型（LLM）拥有极强的语义理解、逻辑推理和代码调度能力，通过GraphRAG技术将知识图谱与LLM结合，可以实现智能化的风险分析与解释。

## What Changes
- 实现GraphRAG子图提取功能，提取借款人的局部网络环境（Ego-Graph）
- 将子图转化为适合LLM理解的风控上下文Prompt
- 封装图谱查询函数为可调用的工具（Tools）
- 实现风险解释报告生成功能
- 构建量化引擎与认知引擎的双引擎架构

## Impact
- Affected specs: ontology skill
- Affected code: `.traerules/ontology/scripts/risk_ontology.py`

## ADDED Requirements

### Requirement: GraphRAG子图提取
系统SHALL提供从知识图谱中提取借款人局部网络环境的功能：

- 支持提取指定借款人的1阶和2阶邻居实体
- 提取的实体包括：借款银行、所属行业、关联贷款、同银行其他借款人等
- 支持提取关联实体的违约状态、风险指标等关键信息

#### Scenario: 提取借款人子图
- **WHEN** 用户调用子图提取函数，传入借款人ID和深度参数
- **THEN** 系统返回该借款人周围N度内的所有关联实体及其关系

### Requirement: 风控上下文Prompt生成
系统SHALL将提取的子图转化为适合LLM理解的自然语言描述：

- 将实体和关系转化为结构化的文本描述
- 包含关键风险指标的计算结果
- 生成符合风控分析场景的Prompt模板
- 支持JSON和文本两种输出格式

#### Scenario: 生成风控Prompt
- **WHEN** 用户调用Prompt生成函数
- **THEN** 系统返回一段包含借款人完整风险上下文的自然语言描述

### Requirement: 风控工具封装
系统SHALL将图谱查询函数封装为可被LLM调用的工具：

- `get_borrower_ego_graph(borrower_id, depth)` - 获取借款人子图
- `get_industry_default_rate(naics_code)` - 获取行业违约率
- `get_bank_risk_profile(bank_name)` - 获取银行风险画像
- `find_shared_bank_defaulters(borrower_id)` - 查找同银行违约借款人
- `calculate_borrower_risk_score(borrower_id)` - 计算借款人风险分数

#### Scenario: 工具调用
- **WHEN** LLM需要查询特定风险数据
- **THEN** 系统通过工具接口返回结构化的查询结果

### Requirement: 风险解释报告生成
系统SHALL基于子图数据和风险指标生成人类可读的风险解释报告：

- 分析借款人的直接风险因素
- 识别关联风险传导路径
- 发现隐藏在图谱深处的风险链条
- 生成结构化的风险研判报告

#### Scenario: 生成风险报告
- **WHEN** 用户请求生成借款人风险报告
- **THEN** 系统返回包含风险分析、关联因素、预警建议的完整报告

### Requirement: 命令行接口
系统SHALL提供以下新增命令：

```bash
# GraphRAG子图提取
python risk_ontology.py graphrag-extract --id <borrower_id> --depth 2 --format prompt

# 风险解释报告
python risk_ontology.py risk-report --id <borrower_id>

# 工具调用接口
python risk_ontology.py tool-call --tool get_industry_default_rate --args '{"naics_code":"332812"}'
```

#### Scenario: 命令行调用
- **WHEN** 用户执行graphrag-extract命令
- **THEN** 系统输出适合LLM理解的风控上下文Prompt
