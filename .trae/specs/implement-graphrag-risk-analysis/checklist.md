# Checklist

## GraphRAG子图提取
- [x] `extract_ego_graph()` 函数正确提取借款人的N阶邻居
- [x] 子图包含银行、行业、贷款、同银行借款人等实体
- [x] 关联实体的违约状态和风险指标被正确收集
- [x] 返回的子图数据结构清晰、完整

## 风控上下文Prompt生成
- [x] `generate_risk_prompt()` 函数正确生成自然语言描述
- [x] 实体数据被转化为易理解的文本格式
- [x] 风险指标计算结果被包含在Prompt中
- [x] 支持JSON和文本两种输出格式

## 风控工具封装
- [x] `get_borrower_ego_graph()` 工具可被正确调用
- [x] `get_industry_default_rate()` 工具返回正确的行业违约率
- [x] `get_bank_risk_profile()` 工具返回正确的银行风险画像
- [x] `find_shared_bank_defaulters()` 工具返回同银行违约借款人
- [x] `calculate_borrower_risk_score()` 工具返回正确的风险分数

## 风险解释报告生成
- [x] `generate_risk_report()` 函数生成完整的风险报告
- [x] 直接风险因素被正确分析
- [x] 关联风险传导路径被正确识别
- [x] 隐藏风险链条被发现
- [x] 报告格式清晰、易读

## 命令行接口
- [x] `graphrag-extract` 命令正确执行并输出结果
- [x] `risk-report` 命令正确生成风险报告
- [x] `tool-call` 命令正确调用工具函数
- [x] 命令参数解析正确

## 代码质量
- [x] 所有新增代码包含中文注释
- [x] 使用相对路径而非绝对路径
- [x] IP地址使用软编码
