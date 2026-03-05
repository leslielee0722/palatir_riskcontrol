# Tasks

- [x] Task 1: 创建风控本体类型定义
  - [x] SubTask 1.1: 创建 `memory/ontology/risk_schema.yaml` 定义风控实体类型
  - [x] SubTask 1.2: 创建 `.traerules/ontology/references/risk_schema.md` 文档

- [x] Task 2: 实现数据导入管道
  - [x] SubTask 2.1: 创建 `scripts/risk_ontology.py` 脚本
  - [x] SubTask 2.2: 实现SBA CSV数据解析功能
  - [x] SubTask 2.3: 实现实体创建逻辑（Borrower、Bank、Loan、Industry）
  - [x] SubTask 2.4: 实现关系创建逻辑
  - [x] SubTask 2.5: 实现增量导入支持

- [ ] Task 3: 实现风险分析功能
  - [ ] SubTask 3.1: 实现违约率计算（按行业、地区、银行）
  - [ ] SubTask 3.2: 实现风险敞口计算
  - [ ] SubTask 3.3: 实现关联风险识别
  - [ ] SubTask 3.4: 实现集中度风险分析

- [ ] Task 4: 实现风控查询接口
  - [ ] SubTask 4.1: 实现 `risk-summary` 命令
  - [ ] SubTask 4.2: 实现 `bank-risk` 命令
  - [ ] SubTask 4.3: 实现 `industry-risk` 命令
  - [ ] SubTask 4.4: 实现 `borrower-links` 命令

- [x] Task 5: 验证与测试
  - [x] SubTask 5.1: 导入样本数据进行验证
  - [x] SubTask 5.2: 验证风险分析结果正确性
  - [x] SubTask 5.3: 验证查询接口功能

- [x] Task 6: 实现图谱可视化功能
  - [x] SubTask 6.1: 实现 `graph-view` 命令 - 以树形结构展示实体关系
  - [x] SubTask 6.2: 实现 `graph-path` 命令 - 查找并展示两实体间的关系路径
  - [x] SubTask 6.3: 实现 `graph-stats` 命令 - 展示图谱统计信息
  - [x] SubTask 6.4: 实现 `graph-export` 命令 - 导出图谱数据为JSON格式
  - [x] SubTask 6.5: 实现 `graph-subgraph` 命令 - 提取并展示子图

# Task Dependencies
- [Task 2] depends on [Task 1]
- [Task 3] depends on [Task 2]
- [Task 4] depends on [Task 2]
- [Task 5] depends on [Task 3, Task 4]
- [Task 6] depends on [Task 2]
