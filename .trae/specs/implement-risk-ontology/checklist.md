# Checklist

## 本体类型定义
- [x] risk_schema.yaml 包含所有风控实体类型定义（Borrower、Bank、Loan、Industry、Franchise、RiskIndicator）
- [x] risk_schema.yaml 包含所有风控关系类型定义（borrows_from、has_loan、operates_in等）
- [x] risk_schema.md 文档正确描述所有类型和关系

## 数据导入管道
- [x] risk_ontology.py 脚本可正常执行
- [x] CSV数据能正确解析为实体
- [x] 借款人实体正确创建并包含所有属性
- [x] 银行实体正确创建并包含所有属性
- [x] 贷款实体正确创建并包含所有属性
- [x] 行业实体正确创建并包含所有属性
- [x] 实体间关系正确建立

## 风险分析功能
- [x] 违约率计算结果正确（按行业维度）
- [x] 违约率计算结果正确（按银行维度）
- [x] 风险敞口计算结果正确
- [x] 关联风险识别功能正常工作
- [x] 集中度风险分析功能正常工作

## 查询接口
- [x] risk-summary 命令返回正确的聚合结果
- [x] bank-risk 命令返回正确的银行风险信息
- [x] industry-risk 命令返回正确的行业风险信息
- [x] borrower-links 命令返回正确的借款人关联信息

## 图谱可视化功能
- [x] graph-view 命令正确展示实体关系树（指定深度）
- [x] graph-path 命令正确查找并展示两实体间的关系路径
- [x] graph-stats 命令正确展示图谱统计信息（实体数、关系数、类型分布）
- [x] graph-export 命令正确导出图谱数据为JSON格式
- [x] graph-subgraph 命令正确提取并展示指定半径的子图

## 整体验证
- [x] 导入样本数据后图谱包含预期的实体数量
- [x] 所有查询命令无报错执行
- [x] 风险指标计算结果与原始数据一致
