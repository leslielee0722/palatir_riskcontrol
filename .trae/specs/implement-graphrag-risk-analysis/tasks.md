# Tasks

- [x] Task 1: 实现GraphRAG子图提取函数
  - [x] SubTask 1.1: 创建 `extract_ego_graph()` 函数，提取借款人的N阶邻居
  - [x] SubTask 1.2: 实现邻居实体收集逻辑（银行、行业、贷款、同银行借款人）
  - [x] SubTask 1.3: 收集关联实体的违约状态和风险指标
  - [x] SubTask 1.4: 返回结构化的子图数据

- [x] Task 2: 实现风控上下文Prompt生成功能
  - [x] SubTask 2.1: 创建 `generate_risk_prompt()` 函数
  - [x] SubTask 2.2: 将实体数据转化为自然语言描述
  - [x] SubTask 2.3: 添加风险指标的计算和描述
  - [x] SubTask 2.4: 支持JSON和文本两种输出格式

- [x] Task 3: 封装风控工具函数
  - [x] SubTask 3.1: 封装 `get_borrower_ego_graph()` 工具
  - [x] SubTask 3.2: 封装 `get_industry_default_rate()` 工具
  - [x] SubTask 3.3: 封装 `get_bank_risk_profile()` 工具
  - [x] SubTask 3.4: 封装 `find_shared_bank_defaulters()` 工具
  - [x] SubTask 3.5: 封装 `calculate_borrower_risk_score()` 工具

- [x] Task 4: 实现风险解释报告生成功能
  - [x] SubTask 4.1: 创建 `generate_risk_report()` 函数
  - [x] SubTask 4.2: 分析直接风险因素（贷款状态、金额、期限）
  - [x] SubTask 4.3: 识别关联风险传导路径（银行风险、行业风险）
  - [x] SubTask 4.4: 发现隐藏风险链条（同银行违约借款人）
  - [x] SubTask 4.5: 生成结构化风险研判报告

- [x] Task 5: 添加命令行接口支持
  - [x] SubTask 5.1: 添加 `graphrag-extract` 子命令
  - [x] SubTask 5.2: 添加 `risk-report` 子命令
  - [x] SubTask 5.3: 添加 `tool-call` 子命令
  - [x] SubTask 5.4: 实现命令参数解析和调用逻辑

- [x] Task 6: 测试验证
  - [x] SubTask 6.1: 测试子图提取功能
  - [x] SubTask 6.2: 测试Prompt生成功能
  - [x] SubTask 6.3: 测试风险报告生成功能
  - [x] SubTask 6.4: 测试命令行接口

# Task Dependencies
- Task 2 依赖 Task 1（Prompt生成需要子图数据）
- Task 4 依赖 Task 1 和 Task 3（风险报告需要子图和工具函数）
- Task 5 依赖 Task 1-4（命令行接口调用已实现的功能）
- Task 6 依赖 Task 1-5（测试验证所有功能）
