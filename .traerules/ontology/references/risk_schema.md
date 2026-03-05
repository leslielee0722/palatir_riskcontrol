# 风控本体类型定义 (Risk Schema)

本文档描述风控系统的本体类型和关系定义。

## 实体类型 (Entity Types)

### Borrower (借款人)

借款人实体，代表申请贷款的企业或个人。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | ✓ | 借款人名称 |
| street | string | | 街道地址 |
| city | string | | 城市 |
| state | string | | 州/省份 |
| zip | string | | 邮政编码 |
| business_type | enum | | 企业类型：CORPORATION, INDIVIDUAL, PARTNERSHIP, LLC, OTHER |
| business_age | string | | 企业经营年限 |

### Bank (银行)

贷款发放银行实体。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| name | string | ✓ | 银行名称 |
| fdic_number | string | | FDIC编号 |
| ncua_number | string | | NCUA编号 |
| city | string | | 所在城市 |
| state | string | | 所在州 |

### Loan (贷款)

贷款实体，记录贷款的核心信息。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| loan_id | string | ✓ | 贷款唯一标识 |
| gross_approval | number | ✓ | 批准金额 |
| sba_guaranteed | number | | SBA担保金额 |
| approval_date | date | | 批准日期 |
| term_months | number | | 贷款期限（月） |
| interest_rate | number | | 利率 |
| status | enum | ✓ | 贷款状态：PIF(已还清), CHGOFF(核销), CURRENT(当前), OTHER(其他) |
| charge_off_amount | number | | 核销金额 |
| jobs_supported | number | | 支持就业人数 |
| revolver_status | boolean | | 循环贷款状态 |

### Industry (行业)

行业分类实体，基于NAICS代码。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| naics_code | string | ✓ | NAICS行业代码 |
| description | string | | 行业描述 |

### Franchise (特许经营)

特许经营品牌实体。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| code | string | ✓ | 特许经营代码 |
| name | string | | 品牌名称 |

### RiskIndicator (风险指标)

风险指标实体，用于量化风险评估。

| 属性 | 类型 | 必填 | 说明 |
|------|------|------|------|
| indicator_type | enum | ✓ | 指标类型：default_rate(违约率), exposure(敞口), concentration(集中度) |
| value | number | ✓ | 指标值 |
| period | string | | 统计周期 |

---

## 关系类型 (Relation Types)

### borrows_from (借款关系)

描述借款人与银行之间的借贷关系。

- **源类型**: Borrower
- **目标类型**: Bank
- **基数**: many_to_many（多对多）
- **属性**:
  - loan_id: string（关联的贷款ID）

### has_loan (拥有贷款)

描述实体与贷款之间的关联关系。

- **源类型**: Borrower, Bank
- **目标类型**: Loan
- **基数**: one_to_many（一对多）

### operates_in (经营行业)

描述借款人所属行业。

- **源类型**: Borrower
- **目标类型**: Industry
- **基数**: many_to_one（多对一）

### belongs_to_franchise (属于特许经营)

描述借款人所属特许经营品牌。

- **源类型**: Borrower
- **目标类型**: Franchise
- **基数**: many_to_one（多对一）

### located_in (位于)

描述实体的地理位置。

- **源类型**: Borrower, Bank
- **目标类型**: Location
- **基数**: many_to_one（多对一）

### has_risk_indicator (拥有风险指标)

描述实体关联的风险指标。

- **源类型**: Borrower, Industry, Bank
- **目标类型**: RiskIndicator
- **基数**: one_to_many（一对多）

---

## 枚举值说明

### business_type (企业类型)

| 值 | 说明 |
|----|------|
| CORPORATION | 公司 |
| INDIVIDUAL | 个人 |
| PARTNERSHIP | 合伙企业 |
| LLC | 有限责任公司 |
| OTHER | 其他 |

### status (贷款状态)

| 值 | 说明 |
|----|------|
| PIF | 已还清 (Paid In Full) |
| CHGOFF | 核销 (Charge Off) |
| CURRENT | 当前正常 |
| OTHER | 其他 |

### indicator_type (风险指标类型)

| 值 | 说明 |
|----|------|
| default_rate | 违约率 |
| exposure | 风险敞口 |
| concentration | 集中度 |
