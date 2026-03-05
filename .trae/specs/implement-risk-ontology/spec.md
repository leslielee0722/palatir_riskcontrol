# 基于本体论的金融风控模型 Spec

## Why
传统风控模型缺乏对实体关系的深度理解，难以捕捉借款人、银行、行业之间的复杂关联风险。通过构建知识图谱，可以更好地识别关联风险、传导路径和潜在违约模式。

## What Changes
- 定义金融风控领域的本体类型（Borrower、Loan、Bank、Industry等）
- 扩展ontology.py支持风控场景的实体和关系
- 实现SBA贷款数据到知识图谱的导入管道
- 实现基于图谱的风险分析功能
- 提供风控场景的专用查询接口
- **新增图谱可视化功能**：支持显性查看图谱关系

## Impact
- Affected specs: ontology skill
- Affected code: `.traerules/ontology/scripts/ontology.py`, 新增风控相关脚本

## ADDED Requirements

### Requirement: 风控本体类型定义
系统SHALL定义以下金融风控领域的实体类型：

```yaml
Borrower:
  required: [name]
  properties:
    name: string
    street: string?
    city: string?
    state: string?
    zip: string?
    business_type: enum(CORPORATION, INDIVIDUAL, PARTNERSHIP, LLC, OTHER)?
    business_age: string?
    
Bank:
  required: [name]
  properties:
    name: string
    fdic_number: string?
    ncua_number: string?
    city: string?
    state: string?
    
Loan:
  required: [loan_id, gross_approval, status]
  properties:
    loan_id: string
    gross_approval: number
    sba_guaranteed: number?
    approval_date: date?
    term_months: number?
    interest_rate: number?
    status: enum(PIF, CHGOFF, CURRENT, OTHER)
    charge_off_amount: number?
    jobs_supported: number?
    revolver_status: boolean?
    
Industry:
  required: [naics_code]
  properties:
    naics_code: string
    description: string?
    
Franchise:
  required: [code]
  properties:
    code: string
    name: string?
    
RiskIndicator:
  required: [indicator_type, value]
  properties:
    indicator_type: enum(default_rate, exposure, concentration)
    value: number
    period: string?
```

#### Scenario: 创建借款人实体
- **WHEN** 导入SBA贷款数据时
- **THEN** 系统创建Borrower实体并设置属性

### Requirement: 风控关系类型定义
系统SHALL定义以下实体关系：

```yaml
borrows_from:
  from_types: [Borrower]
  to_types: [Bank]
  cardinality: many_to_many
  properties:
    loan_id: string
    
has_loan:
  from_types: [Borrower, Bank]
  to_types: [Loan]
  cardinality: one_to_many
    
operates_in:
  from_types: [Borrower]
  to_types: [Industry]
  cardinality: many_to_one
    
belongs_to_franchise:
  from_types: [Borrower]
  to_types: [Franchise]
  cardinality: many_to_one
    
located_in:
  from_types: [Borrower, Bank]
  to_types: [Location]
  cardinality: many_to_one

has_risk_indicator:
  from_types: [Borrower, Industry, Bank]
  to_types: [RiskIndicator]
  cardinality: one_to_many
```

#### Scenario: 创建贷款关系
- **WHEN** 借款人从银行获得贷款
- **THEN** 系统创建borrows_from关系并关联Loan实体

### Requirement: 数据导入管道
系统SHALL提供SBA贷款数据导入功能：

- 支持CSV格式数据导入
- 自动创建Borrower、Bank、Loan、Industry实体
- 自动建立实体间关系
- 支持增量导入和数据更新

#### Scenario: 批量导入贷款数据
- **WHEN** 用户执行数据导入命令
- **THEN** 系统解析CSV并创建对应的实体和关系

### Requirement: 风险分析功能
系统SHALL提供以下风险分析能力：

1. **违约率分析**：按行业、地区、银行统计违约率
2. **风险敞口计算**：计算银行、行业的风险敞口
3. **关联风险识别**：识别同一借款人的多笔贷款
4. **集中度风险**：分析贷款在行业、地区的集中度

#### Scenario: 行业违约率查询
- **WHEN** 用户查询某行业的违约情况
- **THEN** 系统返回该行业的贷款总数、违约数和违约率

#### Scenario: 银行风险敞口查询
- **WHEN** 用户查询某银行的风险敞口
- **THEN** 系统返回该银行的贷款总额、担保金额和核销金额

### Requirement: 风控查询接口
系统SHALL提供专用的风控查询命令：

```bash
# 风险概览
python risk_ontology.py risk-summary --by industry

# 银行风险分析
python risk_ontology.py bank-risk --bank "First National Bank"

# 行业风险分析
python risk_ontology.py industry-risk --naics "332812"

# 借款人关联查询
python risk_ontology.py borrower-links --name "ABC Corp"
```

#### Scenario: 风险概览查询
- **WHEN** 用户执行风险概览命令
- **THEN** 系统返回按维度聚合的风险指标

### Requirement: 图谱可视化功能
系统SHALL提供知识图谱可视化查看功能：

1. **文本可视化**：以树形/表格形式展示实体及其关系
2. **关系路径展示**：显示两个实体之间的关系路径
3. **子图提取**：提取并展示指定实体周围的子图
4. **统计概览**：展示图谱的统计信息（实体数量、关系数量、类型分布）

#### Scenario: 查看实体关系树
- **WHEN** 用户执行 `graph-view --id <entity_id> --depth 2`
- **THEN** 系统以树形结构展示该实体及其2层深度内的所有关联实体

#### Scenario: 查看关系路径
- **WHEN** 用户执行 `graph-path --from <id1> --to <id2>`
- **THEN** 系统展示两个实体之间的最短关系路径

#### Scenario: 查看图谱统计
- **WHEN** 用户执行 `graph-stats`
- **THEN** 系统返回图谱的实体总数、关系总数、各类型实体数量分布

#### Scenario: 导出图谱数据
- **WHEN** 用户执行 `graph-export --format json`
- **THEN** 系统导出完整的图谱数据为JSON格式

### Requirement: 图谱可视化命令接口
系统SHALL提供以下图谱可视化命令：

```bash
# 查看实体关系树
python risk_ontology.py graph-view --id borr_001 --depth 2

# 查看关系路径
python risk_ontology.py graph-path --from borr_001 --to bank_001

# 查看图谱统计
python risk_ontology.py graph-stats

# 导出图谱
python risk_ontology.py graph-export --format json --output graph.json

# 查看子图
python risk_ontology.py graph-subgraph --center borr_001 --radius 3
```

#### Scenario: 子图查看
- **WHEN** 用户执行子图查看命令
- **THEN** 系统返回以指定实体为中心、指定半径内的所有实体和关系

## MODIFIED Requirements

### Requirement: 扩展ontology.py支持风控类型
原有ontology.py需要扩展以支持风控场景：

- 添加风控相关的类型定义
- 支持批量导入操作
- 添加聚合查询功能

## Implementation Architecture

```
d:\ProgramData\Palantir_test\
├── .traerules/
│   └── ontology/
│       ├── scripts/
│       │   ├── ontology.py          # 核心本体操作（扩展）
│       │   └── risk_ontology.py     # 风控专用脚本（新增）
│       └── references/
│           ├── schema.md            # 类型定义参考（扩展）
│           └── risk_schema.md       # 风控类型定义（新增）
├── memory/
│   └── ontology/
│       ├── graph.jsonl              # 知识图谱存储
│       └── risk_schema.yaml         # 风控类型约束
└── SBA_data/                        # 原始数据
```
