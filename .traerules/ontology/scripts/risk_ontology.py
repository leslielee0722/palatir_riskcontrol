#!/usr/bin/env python3
"""
风险本体论数据导入管道 - 用于SBA贷款数据的处理与分析

本脚本实现了以下核心功能:
1. 数据导入: 将CSV格式的SBA贷款数据导入到知识图谱中
2. 风险分析: 计算违约率、风险敞口、集中度风险等指标
3. 图谱可视化: 查看实体关系树、查找路径、导出图谱数据

使用方法:
    # 数据导入命令
    python risk_ontology.py import-csv --file "path/to/file.csv" --limit 1000
    python risk_ontology.py stats
    python risk_ontology.py clear
    
    # 风险分析命令
    python risk_ontology.py default-rate --by industry    # 按行业计算违约率
    python risk_ontology.py default-rate --by bank        # 按银行计算违约率
    python risk_ontology.py default-rate --by state       # 按州计算违约率
    
    python risk_ontology.py exposure --bank "First National Bank"      # 计算银行风险敞口
    python risk_ontology.py exposure --industry "332812"               # 计算行业风险敞口
    
    python risk_ontology.py related-risk --borrower "ABC Corp"         # 查找借款人相关风险
    
    python risk_ontology.py concentration --by industry --top 10       # 计算行业集中度风险
    python risk_ontology.py concentration --by bank --top 10           # 计算银行集中度风险
    
    # 风险汇总命令
    python risk_ontology.py risk-summary --by industry    # 按行业汇总风险
    python risk_ontology.py risk-summary --by bank        # 按银行汇总风险
    python risk_ontology.py risk-summary --by state       # 按州汇总风险
    
    # 银行风险分析
    python risk_ontology.py bank-risk --bank "First National Bank"
    
    # 行业风险分析
    python risk_ontology.py industry-risk --naics "332812"
    
    # 借款人关联查询
    python risk_ontology.py borrower-links --name "ABC Corp"
    python risk_ontology.py borrower-links --id borr_abc123
    
    # 图谱可视化命令
    python risk_ontology.py graph-view --id borr_001 --depth 2        # 查看实体关系树
    python risk_ontology.py graph-path --from borr_001 --to bank_001  # 查找两个实体间的路径
    python risk_ontology.py graph-stats                               # 显示图谱统计信息
    python risk_ontology.py graph-export --format json --output graph.json  # 导出图谱数据
    python risk_ontology.py graph-subgraph --center borr_001 --radius 2     # 提取子图
"""

# ==================== 标准库导入 ====================
import argparse      # 命令行参数解析
import csv           # CSV文件处理
import hashlib       # 哈希算法，用于生成唯一ID
import json          # JSON数据处理
import os            # 操作系统接口
from collections import defaultdict, deque  # 集合工具：默认字典、双端队列
from datetime import datetime, timezone     # 日期时间处理
from pathlib import Path                    # 路径处理

# 导入GraphRAG检索模块
from graph_retriever import (
    extract_ego_graph,
    generate_risk_prompt,
    get_industry_default_rate,
    get_bank_risk_profile,
    find_shared_bank_defaulters,
    calculate_borrower_risk_score,
    generate_risk_report
)

# ==================== 全局配置 ====================
# 默认的图谱存储路径（使用相对路径，符合用户规则）
DEFAULT_GRAPH_PATH = "memory/ontology/graph.jsonl"


# ==================== ID生成函数 ====================
def generate_hash_id(value: str) -> str:
    """
    根据输入值生成8位哈希ID后缀
    
    参数:
        value: 需要生成哈希的字符串值
        
    返回:
        8位十六进制哈希字符串
        
    说明:
        使用MD5算法生成哈希值，取前8位作为ID后缀
        这样可以在保证唯一性的同时保持ID简洁
    """
    return hashlib.md5(value.encode('utf-8')).hexdigest()[:8]


def generate_borrower_id(name: str) -> str:
    """
    生成借款人实体ID
    
    参数:
        name: 借款人名称
        
    返回:
        格式为 "borr_{hash}" 的借款人ID
        
    示例:
        >>> generate_borrower_id("ABC Corp")
        'borr_a1b2c3d4'
    """
    return f"borr_{generate_hash_id(name)}"


def generate_bank_id(name: str) -> str:
    """
    生成银行实体ID
    
    参数:
        name: 银行名称
        
    返回:
        格式为 "bank_{hash}" 的银行ID
        
    示例:
        >>> generate_bank_id("First National Bank")
        'bank_e5f6g7h8'
    """
    return f"bank_{generate_hash_id(name)}"


def generate_loan_id(loan_key: str) -> str:
    """
    生成贷款实体ID
    
    参数:
        loan_key: 贷款唯一标识键（通常由批准日期、借款人、银行组合）
        
    返回:
        格式为 "loan_{hash}" 的贷款ID
        
    说明:
        loan_key通常由"批准日期_借款人名称_银行名称"组成
    """
    return f"loan_{generate_hash_id(loan_key)}"


def generate_industry_id(naics_code: str) -> str:
    """
    生成行业实体ID
    
    参数:
        naics_code: NAICS行业代码（北美行业分类系统）
        
    返回:
        格式为 "ind_{naics_code}" 的行业ID
        
    示例:
        >>> generate_industry_id("332812")
        'ind_332812'
    """
    return f"ind_{naics_code}"


# ==================== 图谱存储操作函数 ====================
def load_graph(path: str) -> tuple[dict, list]:
    """
    从图谱文件加载实体和关系数据
    
    参数:
        path: 图谱文件路径（JSONL格式）
        
    返回:
        元组 (entities, relations):
        - entities: 实体字典，键为实体ID，值为实体对象
        - relations: 关系列表，每个元素是一个关系对象
        
    说明:
        图谱文件采用JSONL格式（每行一个JSON对象）
        支持的操作类型:
        - create: 创建新实体
        - update: 更新实体属性
        - delete: 删除实体
        - relate: 创建关系
        - unrelate: 删除关系
    """
    entities = {}   # 实体字典
    relations = []  # 关系列表
    
    graph_path = Path(path)
    if not graph_path.exists():
        return entities, relations
    
    # 逐行读取图谱文件
    with open(graph_path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            op = record.get("op")  # 操作类型
            
            if op == "create":
                # 创建实体：将实体添加到字典中
                entity = record["entity"]
                entities[entity["id"]] = entity
            elif op == "update":
                # 更新实体：合并属性
                entity_id = record["id"]
                if entity_id in entities:
                    entities[entity_id]["properties"].update(record.get("properties", {}))
                    entities[entity_id]["updated"] = record.get("timestamp")
            elif op == "delete":
                # 删除实体：从字典中移除
                entity_id = record["id"]
                entities.pop(entity_id, None)
            elif op == "relate":
                # 创建关系：添加到关系列表
                relations.append({
                    "from": record["from"],
                    "rel": record["rel"],
                    "to": record["to"],
                    "properties": record.get("properties", {})
                })
            elif op == "unrelate":
                # 删除关系：从列表中过滤掉匹配的关系
                relations = [r for r in relations 
                           if not (r["from"] == record["from"] 
                                  and r["rel"] == record["rel"] 
                                  and r["to"] == record["to"])]
    
    return entities, relations


def append_op(path: str, record: dict):
    """
    向图谱文件追加一条操作记录
    
    参数:
        path: 图谱文件路径
        record: 操作记录字典
        
    说明:
        以追加模式打开文件，写入JSON格式的操作记录
        如果目录不存在，会自动创建
    """
    graph_path = Path(path)
    graph_path.parent.mkdir(parents=True, exist_ok=True)  # 确保目录存在
    
    with open(graph_path, "a", encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def create_entity(type_name: str, properties: dict, graph_path: str, entity_id: str) -> dict:
    """
    创建新实体并写入图谱文件
    
    参数:
        type_name: 实体类型（如 Borrower, Bank, Loan, Industry）
        properties: 实体属性字典
        graph_path: 图谱文件路径
        entity_id: 实体唯一标识
        
    返回:
        创建的实体对象
        
    说明:
        实体结构:
        {
            "id": "实体ID",
            "type": "实体类型",
            "properties": {属性字典},
            "created": "创建时间戳",
            "updated": "更新时间戳"
        }
    """
    timestamp = datetime.now(timezone.utc).isoformat()  # UTC时间戳
    
    entity = {
        "id": entity_id,
        "type": type_name,
        "properties": properties,
        "created": timestamp,
        "updated": timestamp
    }
    
    # 构建操作记录并追加到文件
    record = {"op": "create", "entity": entity, "timestamp": timestamp}
    append_op(graph_path, record)
    
    return entity


def create_relation(from_id: str, rel_type: str, to_id: str, properties: dict, graph_path: str):
    """
    创建实体间的关系并写入图谱文件
    
    参数:
        from_id: 源实体ID
        rel_type: 关系类型（如 borrows_from, has_loan, operates_in）
        to_id: 目标实体ID
        properties: 关系属性字典
        graph_path: 图谱文件路径
        
    返回:
        创建的关系记录
        
    说明:
        关系类型说明:
        - borrows_from: 借款人 -> 银行（借款人从银行借款）
        - has_loan: 借款人/银行 -> 贷款（拥有贷款）
        - operates_in: 借款人 -> 行业（经营于某行业）
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    record = {
        "op": "relate",
        "from": from_id,
        "rel": rel_type,
        "to": to_id,
        "properties": properties,
        "timestamp": timestamp
    }
    append_op(graph_path, record)
    return record


# ==================== CSV数据解析函数 ====================
def parse_csv_row(row: dict) -> dict:
    """
    解析CSV行数据，提取各类实体信息
    
    参数:
        row: CSV文件中的一行数据（字典格式）
        
    返回:
        包含借款人、银行、贷款、行业信息的字典
        
    说明:
        从SBA贷款数据CSV中提取以下实体:
        - borrower: 借款人信息（名称、地址、业务类型等）
        - bank: 银行信息（名称、FDIC编号、地址等）
        - loan: 贷款信息（金额、期限、利率、状态等）
        - industry: 行业信息（NAICS代码、描述）
    """
    # 解析借款人信息
    borrower_data = {
        "name": row.get("BorrName", "").strip(),           # 借款人名称
        "street": row.get("BorrStreet", "").strip() or None,  # 街道地址
        "city": row.get("BorrCity", "").strip() or None,      # 城市
        "state": row.get("BorrState", "").strip() or None,    # 州
        "zip": row.get("BorrZip", "").strip() or None,        # 邮编
        "business_type": row.get("BusinessType", "").strip() or None,  # 业务类型
        "business_age": row.get("BusinessAge", "").strip() or None,    # 企业年龄
    }
    
    # 解析银行信息
    bank_data = {
        "name": row.get("BankName", "").strip(),            # 银行名称
        "fdic_number": row.get("BankFDICNumber", "").strip() or None,  # FDIC编号
        "ncua_number": row.get("BankNCUANumber", "").strip() or None,  # NCUA编号
        "city": row.get("BankCity", "").strip() or None,    # 银行所在城市
        "state": row.get("BankState", "").strip() or None,  # 银行所在州
    }
    
    # 生成贷款唯一键（批准日期 + 借款人 + 银行）
    approval_date = row.get("ApprovalDate", "").strip()
    loan_key = f"{approval_date}_{borrower_data['name']}_{bank_data['name']}"
    
    # 解析贷款金额（带异常处理）
    gross_approval = 0
    try:
        gross_approval = float(row.get("GrossApproval", 0) or 0)  # 批准总额
    except (ValueError, TypeError):
        pass
    
    # 解析SBA担保金额
    sba_guaranteed = None
    try:
        sba_guaranteed = float(row.get("SBAGuaranteedApproval", 0) or 0)
    except (ValueError, TypeError):
        pass
    
    # 解析贷款期限（月）
    term_months = None
    try:
        term_months = int(row.get("TermInMonths", 0) or 0)
    except (ValueError, TypeError):
        pass
    
    # 解析利率
    interest_rate = None
    try:
        interest_rate = float(row.get("InitialInterestRate", 0) or 0)
    except (ValueError, TypeError):
        pass
    
    # 解析核销金额
    charge_off_amount = None
    try:
        charge_off_amount = float(row.get("GrossChargeOffAmount", 0) or 0)
    except (ValueError, TypeError):
        pass
    
    # 解析支持的就业岗位数
    jobs_supported = None
    try:
        jobs_supported = int(row.get("JobsSupported", 0) or 0)
    except (ValueError, TypeError):
        pass
    
    # 解析循环贷款状态
    revolver_status = None
    rev_status_val = row.get("RevolverStatus", "").strip()
    if rev_status_val:
        try:
            revolver_status = int(rev_status_val) == 1  # 1表示循环贷款
        except (ValueError, TypeError):
            pass
    
    # 组装贷款数据
    loan_data = {
        "loan_id": loan_key,
        "gross_approval": gross_approval,           # 批准总额
        "sba_guaranteed": sba_guaranteed,          # SBA担保金额
        "approval_date": approval_date or None,     # 批准日期
        "term_months": term_months,                # 贷款期限（月）
        "interest_rate": interest_rate,            # 初始利率
        "status": row.get("LoanStatus", "").strip() or None,  # 贷款状态
        "charge_off_amount": charge_off_amount,    # 核销金额
        "jobs_supported": jobs_supported,          # 支持的就业岗位
        "revolver_status": revolver_status,        # 循环贷款状态
        "delivery_method": row.get("DeliveryMethod", "").strip() or None,  # 交付方式
        "subprogram": row.get("subpgmdesc", "").strip() or None,           # 子项目描述
        "fiscal_year": row.get("ApprovalFiscalYear", "").strip() or None,  # 财年
    }
    
    # 解析行业信息
    naics_code = row.get("NaicsCode", "").strip()
    industry_data = {
        "naics_code": naics_code,                  # NAICS行业代码
        "description": row.get("NaicsDescription", "").strip() or None,  # 行业描述
    }
    
    return {
        "borrower": borrower_data,
        "bank": bank_data,
        "loan": loan_data,
        "industry": industry_data,
        "naics_code": naics_code,
    }


# ==================== 数据导入函数 ====================
def import_csv(file_path: str, graph_path: str, limit: int = None) -> dict:
    """
    将CSV文件导入到本体图谱中
    
    参数:
        file_path: CSV文件路径
        graph_path: 图谱文件路径
        limit: 导入行数限制（None表示不限制）
        
    返回:
        导入统计信息字典，包含:
        - total_rows: 处理的总行数
        - borrowers_created: 创建的借款人数
        - banks_created: 创建的银行数
        - loans_created: 创建的贷款数
        - industries_created: 创建的行业数
        - relations_created: 创建的关系数
        - errors: 错误列表
        
    说明:
        导入流程:
        1. 加载现有图谱数据，获取已存在的实体ID
        2. 逐行读取CSV数据
        3. 解析每行数据，创建实体和关系
        4. 避免重复创建已存在的实体和关系
    """
    # 初始化统计信息
    stats = {
        "total_rows": 0,
        "borrowers_created": 0,
        "banks_created": 0,
        "loans_created": 0,
        "industries_created": 0,
        "relations_created": 0,
        "errors": []
    }
    
    # 加载现有图谱，获取已存在的实体ID
    entities, _ = load_graph(graph_path)
    existing_ids = set(entities.keys())
    
    # 获取已存在的关系（用于去重）
    existing_relations = set()
    graph_file = Path(graph_path)
    if graph_file.exists():
        with open(graph_file, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                record = json.loads(line)
                if record.get("op") == "relate":
                    # 使用 "from|rel|to" 格式作为关系唯一键
                    rel_key = f"{record['from']}|{record['rel']}|{record['to']}"
                    existing_relations.add(rel_key)
    
    try:
        # 打开CSV文件
        with open(file_path, encoding='utf-8', errors='replace') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                # 检查是否达到导入限制
                if limit and stats["total_rows"] >= limit:
                    break
                
                stats["total_rows"] += 1
                
                try:
                    # 解析CSV行数据
                    data = parse_csv_row(row)
                    
                    borrower_name = data["borrower"]["name"]
                    bank_name = data["bank"]["name"]
                    
                    # 验证必要字段
                    if not borrower_name or not bank_name:
                        stats["errors"].append(f"Row {stats['total_rows']}: Missing borrower or bank name")
                        continue
                    
                    # 生成实体ID
                    borrower_id = generate_borrower_id(borrower_name)
                    bank_id = generate_bank_id(bank_name)
                    loan_id = generate_loan_id(data["loan"]["loan_id"])
                    
                    # 创建借款人实体（如果不存在）
                    if borrower_id not in existing_ids:
                        borrower_props = {k: v for k, v in data["borrower"].items() if v is not None}
                        create_entity("Borrower", borrower_props, graph_path, borrower_id)
                        existing_ids.add(borrower_id)
                        stats["borrowers_created"] += 1
                    
                    # 创建银行实体（如果不存在）
                    if bank_id not in existing_ids:
                        bank_props = {k: v for k, v in data["bank"].items() if v is not None}
                        create_entity("Bank", bank_props, graph_path, bank_id)
                        existing_ids.add(bank_id)
                        stats["banks_created"] += 1
                    
                    # 创建贷款实体（如果不存在）
                    if loan_id not in existing_ids:
                        loan_props = {k: v for k, v in data["loan"].items() if v is not None}
                        create_entity("Loan", loan_props, graph_path, loan_id)
                        existing_ids.add(loan_id)
                        stats["loans_created"] += 1
                    
                    # 创建行业实体（如果存在NAICS代码且实体不存在）
                    naics_code = data["naics_code"]
                    industry_id = None
                    if naics_code:
                        industry_id = generate_industry_id(naics_code)
                        if industry_id not in existing_ids:
                            industry_props = {k: v for k, v in data["industry"].items() if v is not None}
                            create_entity("Industry", industry_props, graph_path, industry_id)
                            existing_ids.add(industry_id)
                            stats["industries_created"] += 1
                    
                    # 创建关系：借款人 -> 银行 (borrows_from)
                    rel_key = f"{borrower_id}|borrows_from|{bank_id}"
                    if rel_key not in existing_relations:
                        create_relation(borrower_id, "borrows_from", bank_id, 
                                       {"loan_id": data["loan"]["loan_id"]}, graph_path)
                        existing_relations.add(rel_key)
                        stats["relations_created"] += 1
                    
                    # 创建关系：借款人 -> 贷款 (has_loan)
                    rel_key = f"{borrower_id}|has_loan|{loan_id}"
                    if rel_key not in existing_relations:
                        create_relation(borrower_id, "has_loan", loan_id, {}, graph_path)
                        existing_relations.add(rel_key)
                        stats["relations_created"] += 1
                    
                    # 创建关系：银行 -> 贷款 (has_loan)
                    rel_key = f"{bank_id}|has_loan|{loan_id}"
                    if rel_key not in existing_relations:
                        create_relation(bank_id, "has_loan", loan_id, {}, graph_path)
                        existing_relations.add(rel_key)
                        stats["relations_created"] += 1
                    
                    # 创建关系：借款人 -> 行业 (operates_in)
                    if industry_id:
                        rel_key = f"{borrower_id}|operates_in|{industry_id}"
                        if rel_key not in existing_relations:
                            create_relation(borrower_id, "operates_in", industry_id, {}, graph_path)
                            existing_relations.add(rel_key)
                            stats["relations_created"] += 1
                    
                except Exception as e:
                    stats["errors"].append(f"Row {stats['total_rows']}: {str(e)}")
                    
    except FileNotFoundError:
        return {"error": f"File not found: {file_path}"}
    except Exception as e:
        return {"error": f"Failed to read file: {str(e)}"}
    
    return stats


# ==================== 统计与清理函数 ====================
def show_stats(graph_path: str) -> dict:
    """
    显示图谱统计信息
    
    参数:
        graph_path: 图谱文件路径
        
    返回:
        统计信息字典，包含:
        - total_entities: 实体总数
        - total_relations: 关系总数
        - entity_types: 各类型实体数量
        - relation_types: 各类型关系数量
    """
    entities, relations = load_graph(graph_path)
    
    # 按类型统计实体数量
    type_counts = {}
    for entity in entities.values():
        type_name = entity["type"]
        type_counts[type_name] = type_counts.get(type_name, 0) + 1
    
    # 按类型统计关系数量
    rel_counts = {}
    for rel in relations:
        rel_type = rel["rel"]
        rel_counts[rel_type] = rel_counts.get(rel_type, 0) + 1
    
    return {
        "total_entities": len(entities),
        "total_relations": len(relations),
        "entity_types": type_counts,
        "relation_types": rel_counts
    }


def clear_graph(graph_path: str) -> dict:
    """
    清空图谱文件
    
    参数:
        graph_path: 图谱文件路径
        
    返回:
        操作结果字典
    """
    graph_file = Path(graph_path)
    if graph_file.exists():
        graph_file.unlink()  # 删除文件
        return {"status": "cleared", "path": str(graph_file)}
    return {"status": "not_found", "path": str(graph_file)}


# ==================== 图谱遍历辅助函数 ====================
def build_adjacency_lists(entities: dict, relations: list) -> tuple:
    """
    构建邻接表，用于图谱遍历
    
    参数:
        entities: 实体字典
        relations: 关系列表
        
    返回:
        元组 (outgoing, incoming):
        - outgoing: 出边邻接表，格式 {from_id: [(to_id, rel_type, properties), ...]}
        - incoming: 入边邻接表，格式 {to_id: [(from_id, rel_type, properties), ...]}
        
    说明:
        邻接表是图谱遍历算法的基础数据结构
        - 出边：从当前实体指向其他实体的边
        - 入边：从其他实体指向当前实体的边
    """
    outgoing = defaultdict(list)  # 出边邻接表
    incoming = defaultdict(list)  # 入边邻接表
    
    for rel in relations:
        from_id = rel["from"]
        to_id = rel["to"]
        rel_type = rel["rel"]
        # 添加到出边列表
        outgoing[from_id].append((to_id, rel_type, rel.get("properties", {})))
        # 添加到入边列表
        incoming[to_id].append((from_id, rel_type, rel.get("properties", {})))
    
    return outgoing, incoming


def format_entity_display(entity: dict) -> str:
    """
    格式化实体显示字符串，用于树形视图展示
    
    参数:
        entity: 实体对象
        
    返回:
        格式化的显示字符串
        
    说明:
        根据实体类型显示不同的信息:
        - Borrower: 显示ID、类型、名称
        - Bank: 显示ID、类型、名称
        - Loan: 显示ID、类型、金额、状态
        - Industry: 显示ID、类型、描述或代码
    """
    entity_type = entity.get("type", "Unknown")
    props = entity.get("properties", {})
    
    if entity_type == "Borrower":
        name = props.get("name", entity["id"])
        return f"{entity['id']} [{entity_type}] {name}"
    elif entity_type == "Bank":
        name = props.get("name", entity["id"])
        return f"{entity['id']} [{entity_type}] {name}"
    elif entity_type == "Loan":
        amount = props.get("gross_approval", 0) or 0
        status = props.get("status", "UNKNOWN")
        return f"{entity['id']} [{entity_type}] ${amount:,.0f} ({status})"
    elif entity_type == "Industry":
        naics = props.get("naics_code", "")
        desc = props.get("description", "")
        return f"{entity['id']} [{entity_type}] {desc or naics}"
    else:
        return f"{entity['id']} [{entity_type}]"


# ==================== 图谱可视化函数 ====================
def graph_view(entity_id: str, depth: int, graph_path: str) -> dict:
    """
    查看实体关系树（使用广度优先搜索BFS）
    
    参数:
        entity_id: 起始实体ID
        depth: 遍历深度
        graph_path: 图谱文件路径
        
    返回:
        关系树结构字典，包含:
        - root_id: 根节点ID
        - root_entity: 根节点实体
        - depth: 遍历深度
        - nodes: 节点列表
        - edges: 边列表
        
    说明:
        使用BFS算法遍历图谱，构建以指定实体为根的关系树
        同时追踪出边和入边，实现双向遍历
    """
    entities, relations = load_graph(graph_path)
    
    # 验证实体存在
    if entity_id not in entities:
        return {"error": f"Entity not found: {entity_id}"}
    
    # 构建邻接表
    outgoing, incoming = build_adjacency_lists(entities, relations)
    
    # BFS遍历
    visited = set()       # 已访问节点集合
    tree_nodes = []       # 树节点列表
    tree_edges = []       # 树边列表
    
    # 队列元素: (当前节点ID, 当前深度, 父节点ID, 关系类型, 是否为出边)
    queue = deque([(entity_id, 0, None, None, True)])
    
    while queue:
        current_id, current_depth, parent_id, rel_type, is_outgoing = queue.popleft()
        
        # 跳过已访问节点
        if current_id in visited:
            continue
        
        # 超过深度限制则跳过
        if current_depth > depth:
            continue
        
        visited.add(current_id)
        
        # 添加节点到结果
        entity = entities.get(current_id, {})
        tree_nodes.append({
            "id": current_id,
            "depth": current_depth,
            "entity": entity,
            "parent": parent_id,
            "rel_type": rel_type,
            "is_outgoing": is_outgoing
        })
        
        # 如果未达到最大深度，继续遍历邻居
        if current_depth < depth:
            # 遍历出边邻居
            for to_id, rel, props in outgoing.get(current_id, []):
                if to_id not in visited:
                    queue.append((to_id, current_depth + 1, current_id, rel, True))
                    tree_edges.append({
                        "from": current_id,
                        "to": to_id,
                        "rel": rel,
                        "direction": "outgoing"
                    })
            
            # 遍历入边邻居
            for from_id, rel, props in incoming.get(current_id, []):
                if from_id not in visited:
                    queue.append((from_id, current_depth + 1, current_id, rel, False))
                    tree_edges.append({
                        "from": from_id,
                        "to": current_id,
                        "rel": rel,
                        "direction": "incoming"
                    })
    
    return {
        "root_id": entity_id,
        "root_entity": entities[entity_id],
        "depth": depth,
        "nodes": tree_nodes,
        "edges": tree_edges
    }


def print_graph_view(result: dict):
    """
    以树形格式打印图谱视图
    
    参数:
        result: graph_view函数返回的结果字典
    """
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    root_id = result["root_id"]
    root_entity = result["root_entity"]
    depth = result["depth"]
    nodes = result["nodes"]
    
    print(f"=== Graph View: {root_id} ({root_entity.get('type', 'Unknown')}) ===")
    print(f"Depth: {depth}\n")
    
    # 按父节点分组
    nodes_by_parent = defaultdict(list)
    root_node = None
    
    for node in nodes:
        if node["parent"] is None:
            root_node = node
        else:
            nodes_by_parent[node["parent"]].append(node)
    
    # 打印根节点
    if root_node:
        print(format_entity_display(root_node["entity"]))
        _print_tree_level(root_node["id"], nodes_by_parent, nodes, "", is_last=True)
    
    print("\nLegend:")
    print("  -> outgoing relation")   # 出边关系
    print("  <- incoming relation")   # 入边关系


def _print_tree_level(parent_id: str, nodes_by_parent: dict, all_nodes: list, prefix: str, is_last: bool):
    """
    递归打印树的某一层
    
    参数:
        parent_id: 父节点ID
        nodes_by_parent: 按父节点分组的子节点字典
        all_nodes: 所有节点列表
        prefix: 缩进前缀
        is_last: 是否是最后一个子节点
    """
    children = nodes_by_parent.get(parent_id, [])
    
    for i, child in enumerate(children):
        is_last_child = (i == len(children) - 1)
        
        # 选择连接符
        connector = "|-- " if not is_last_child else "`-- "
        rel_type = child.get("rel_type", "related")
        is_outgoing = child.get("is_outgoing", True)
        
        # 方向箭头
        direction = "->" if is_outgoing else "<-"
        
        entity = child["entity"]
        entity_str = format_entity_display(entity)
        
        print(f"{prefix}{connector}{rel_type} {direction} {entity_str}")
        
        # 递归打印子节点
        new_prefix = prefix + ("    " if is_last_child else "|   ")
        _print_tree_level(child["id"], nodes_by_parent, all_nodes, new_prefix, is_last_child)


def find_paths(from_id: str, to_id: str, graph_path: str, max_paths: int = 5) -> dict:
    """
    查找两个实体之间的路径（使用BFS）
    
    参数:
        from_id: 起始实体ID
        to_id: 目标实体ID
        graph_path: 图谱文件路径
        max_paths: 最大返回路径数
        
    返回:
        路径查找结果，包含:
        - from_id: 起始ID
        - from_entity: 起始实体
        - to_id: 目标ID
        - to_entity: 目标实体
        - shortest_paths: 最短路径列表
        - alternative_paths: 备选路径列表
    """
    entities, relations = load_graph(graph_path)
    
    # 验证实体存在
    if from_id not in entities:
        return {"error": f"Source entity not found: {from_id}"}
    if to_id not in entities:
        return {"error": f"Target entity not found: {to_id}"}
    
    # 构建邻接表
    outgoing, incoming = build_adjacency_lists(entities, relations)
    
    all_paths = []
    # 队列元素: (当前节点ID, 路径, 关系列表)
    queue = deque([(from_id, [from_id], [])])
    shortest_length = None
    
    while queue:
        current_id, path, path_rels = queue.popleft()
        
        # 如果已找到最短路径，且当前路径超过最短路径+2，则跳过
        if shortest_length and len(path) > shortest_length + 2:
            continue
        
        # 到达目标节点
        if current_id == to_id:
            all_paths.append({
                "path": path,
                "relations": path_rels,
                "length": len(path) - 1  # 跳数 = 节点数 - 1
            })
            if shortest_length is None:
                shortest_length = len(path) - 1
            continue
        
        # 限制搜索数量
        if len(all_paths) >= max_paths * 2:
            break
        
        # 遍历出边邻居
        for next_id, rel_type, props in outgoing.get(current_id, []):
            if next_id not in path:  # 避免环路
                new_path = path + [next_id]
                new_rels = path_rels + [(current_id, rel_type, next_id, "outgoing")]
                queue.append((next_id, new_path, new_rels))
        
        # 遍历入边邻居
        for prev_id, rel_type, props in incoming.get(current_id, []):
            if prev_id not in path:
                new_path = path + [prev_id]
                new_rels = path_rels + [(prev_id, rel_type, current_id, "incoming")]
                queue.append((prev_id, new_path, new_rels))
    
    # 未找到路径
    if not all_paths:
        return {
            "from_id": from_id,
            "to_id": to_id,
            "paths": [],
            "message": "No path found between entities"
        }
    
    # 按路径长度排序
    all_paths.sort(key=lambda x: x["length"])
    
    # 分离最短路径和备选路径
    shortest_paths = [p for p in all_paths if p["length"] == all_paths[0]["length"]]
    alternative_paths = [p for p in all_paths if p["length"] > all_paths[0]["length"]][:max_paths - 1]
    
    return {
        "from_id": from_id,
        "from_entity": entities[from_id],
        "to_id": to_id,
        "to_entity": entities[to_id],
        "shortest_paths": shortest_paths,
        "alternative_paths": alternative_paths
    }


def print_path_result(result: dict):
    """
    打印路径查找结果
    
    参数:
        result: find_paths函数返回的结果字典
    """
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    from_id = result["from_id"]
    to_id = result["to_id"]
    
    print(f"=== Path from {from_id} to {to_id} ===\n")
    
    if not result.get("shortest_paths"):
        print(result.get("message", "No path found"))
        return
    
    shortest = result["shortest_paths"][0]
    hops = shortest["length"]
    print(f"Path found ({hops} hops):")
    
    # 打印路径节点
    for i, entity_id in enumerate(shortest["path"]):
        entity = result.get("from_entity") if entity_id == from_id else result.get("to_entity") if entity_id == to_id else None
        if entity:
            print(f"  {entity_id} [{entity.get('type', 'Unknown')}] {entity.get('properties', {}).get('name', '')}")
        else:
            print(f"  {entity_id}")
        
        # 打印关系
        if i < len(shortest["relations"]):
            rel = shortest["relations"][i]
            from_e, rel_type, to_e, direction = rel
            arrow = "->" if direction == "outgoing" else "<-"
            print(f"    `-- {rel_type} {arrow}")
    
    # 打印备选路径
    if result.get("alternative_paths"):
        print("\nAlternative paths:")
        for idx, alt_path in enumerate(result["alternative_paths"], 1):
            path_str = " -> ".join(alt_path["path"])
            print(f"  {idx}. {path_str} ({alt_path['length']} hops)")


def graph_statistics(graph_path: str) -> dict:
    """
    计算图谱的综合统计信息
    
    参数:
        graph_path: 图谱文件路径
        
    返回:
        统计信息字典，包含:
        - entity_counts: 各类型实体数量
        - total_entities: 实体总数
        - relation_counts: 各类型关系数量
        - total_relations: 关系总数
        - graph_density: 图密度
        - average_degree: 平均度
    """
    entities, relations = load_graph(graph_path)
    
    # 统计各类型实体数量
    entity_type_counts = defaultdict(int)
    for entity in entities.values():
        entity_type_counts[entity["type"]] += 1
    
    # 统计各类型关系数量
    relation_type_counts = defaultdict(int)
    for rel in relations:
        relation_type_counts[rel["rel"]] += 1
    
    # 构建邻接表计算度
    outgoing, incoming = build_adjacency_lists(entities, relations)
    
    # 计算总度数
    total_degree = 0
    for entity_id in entities:
        out_degree = len(outgoing.get(entity_id, []))
        in_degree = len(incoming.get(entity_id, []))
        total_degree += out_degree + in_degree
    
    # 计算平均度
    num_entities = len(entities)
    avg_degree = total_degree / num_entities if num_entities > 0 else 0
    
    # 计算图密度
    # 密度 = 实际边数 / 最大可能边数
    max_possible_edges = num_entities * (num_entities - 1)
    density = len(relations) / max_possible_edges if max_possible_edges > 0 else 0
    
    return {
        "entity_counts": dict(entity_type_counts),
        "total_entities": num_entities,
        "relation_counts": dict(relation_type_counts),
        "total_relations": len(relations),
        "graph_density": round(density, 6),
        "average_degree": round(avg_degree, 2)
    }


def print_graph_stats(stats: dict):
    """
    打印图谱统计信息
    
    参数:
        stats: graph_statistics函数返回的统计字典
    """
    print("=== Graph Statistics ===\n")
    
    print("Entity Counts:")
    for entity_type, count in sorted(stats["entity_counts"].items()):
        print(f"  - {entity_type}: {count:,}")
    print(f"  Total Entities: {stats['total_entities']:,}\n")
    
    print("Relation Counts:")
    for rel_type, count in sorted(stats["relation_counts"].items()):
        print(f"  - {rel_type}: {count:,}")
    print(f"  Total Relations: {stats['total_relations']:,}\n")
    
    print(f"Graph Density: {stats['graph_density']}")
    print(f"Average Degree: {stats['average_degree']}")


def graph_export(graph_path: str, output_path: str, format_type: str) -> dict:
    """
    导出图谱数据到文件
    
    参数:
        graph_path: 图谱文件路径
        output_path: 输出文件路径
        format_type: 导出格式（json 或 csv）
        
    返回:
        导出结果字典
    """
    entities, relations = load_graph(graph_path)
    
    timestamp = datetime.now(timezone.utc).isoformat()
    
    if format_type == "json":
        # JSON格式导出
        export_data = {
            "entities": list(entities.values()),
            "relations": relations,
            "metadata": {
                "exported_at": timestamp,
                "entity_count": len(entities),
                "relation_count": len(relations)
            }
        }
        
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)
        
        return {
            "status": "success",
            "format": "json",
            "output": str(output_file),
            "entity_count": len(entities),
            "relation_count": len(relations)
        }
    
    elif format_type == "csv":
        # CSV格式导出（分离实体和关系文件）
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        entities_file = output_file.parent / f"{output_file.stem}_entities.csv"
        relations_file = output_file.parent / f"{output_file.stem}_relations.csv"
        
        # 写入实体CSV
        with open(entities_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["id", "type", "created", "updated", "properties_json"])
            for entity in entities.values():
                writer.writerow([
                    entity["id"],
                    entity["type"],
                    entity.get("created", ""),
                    entity.get("updated", ""),
                    json.dumps(entity.get("properties", {}), ensure_ascii=False)
                ])
        
        # 写入关系CSV
        with open(relations_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["from_id", "rel_type", "to_id", "properties_json"])
            for rel in relations:
                writer.writerow([
                    rel["from"],
                    rel["rel"],
                    rel["to"],
                    json.dumps(rel.get("properties", {}), ensure_ascii=False)
                ])
        
        return {
            "status": "success",
            "format": "csv",
            "entities_file": str(entities_file),
            "relations_file": str(relations_file),
            "entity_count": len(entities),
            "relation_count": len(relations)
        }
    
    else:
        return {"error": f"Unsupported format: {format_type}"}


def extract_subgraph(center_id: str, radius: int, graph_path: str) -> dict:
    """
    提取以指定实体为中心的子图（使用BFS）
    
    参数:
        center_id: 中心实体ID
        radius: 子图半径（跳数）
        graph_path: 图谱文件路径
        
    返回:
        子图信息字典，包含:
        - center_id: 中心实体ID
        - center_entity: 中心实体
        - radius: 半径
        - entity_count: 实体数量
        - relation_count: 关系数量
        - entity_types: 各类型实体数量
        - entities_by_depth: 按深度分组的实体
        - relations: 关系列表
    """
    entities, relations = load_graph(graph_path)
    
    # 验证中心实体存在
    if center_id not in entities:
        return {"error": f"Entity not found: {center_id}"}
    
    # 构建邻接表
    outgoing, incoming = build_adjacency_lists(entities, relations)
    
    # BFS遍历
    visited = {center_id}
    entity_by_depth = defaultdict(set)
    entity_by_depth[0].add(center_id)
    
    subgraph_relations = []
    
    queue = deque([(center_id, 0)])
    
    while queue:
        current_id, current_depth = queue.popleft()
        
        # 超过半径则停止
        if current_depth >= radius:
            continue
        
        # 遍历出边邻居
        for to_id, rel_type, props in outgoing.get(current_id, []):
            if to_id not in visited:
                visited.add(to_id)
                entity_by_depth[current_depth + 1].add(to_id)
                queue.append((to_id, current_depth + 1))
            
            # 添加关系（如果两端都在子图中）
            if to_id in visited and current_id in visited:
                subgraph_relations.append({
                    "from": current_id,
                    "rel": rel_type,
                    "to": to_id
                })
        
        # 遍历入边邻居
        for from_id, rel_type, props in incoming.get(current_id, []):
            if from_id not in visited:
                visited.add(from_id)
                entity_by_depth[current_depth + 1].add(from_id)
                queue.append((from_id, current_depth + 1))
            
            if from_id in visited and current_id in visited:
                subgraph_relations.append({
                    "from": from_id,
                    "rel": rel_type,
                    "to": current_id
                })
    
    # 去重关系
    unique_relations = []
    seen_rels = set()
    for rel in subgraph_relations:
        rel_key = f"{rel['from']}|{rel['rel']}|{rel['to']}"
        if rel_key not in seen_rels:
            seen_rels.add(rel_key)
            unique_relations.append(rel)
    
    # 统计各类型实体数量
    entity_type_counts = defaultdict(int)
    for entity_id in visited:
        entity = entities.get(entity_id, {})
        entity_type_counts[entity.get("type", "Unknown")] += 1
    
    return {
        "center_id": center_id,
        "center_entity": entities[center_id],
        "radius": radius,
        "entity_count": len(visited),
        "relation_count": len(unique_relations),
        "entity_types": dict(entity_type_counts),
        "entities_by_depth": {k: list(v) for k, v in entity_by_depth.items()},
        "relations": unique_relations
    }


def print_subgraph(result: dict):
    """
    打印子图提取结果
    
    参数:
        result: extract_subgraph函数返回的结果字典
    """
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    center_id = result["center_id"]
    radius = result["radius"]
    
    print(f"=== Subgraph (center: {center_id}, radius: {radius}) ===\n")
    
    print(f"Entities in subgraph: {result['entity_count']}")
    for entity_type, count in sorted(result["entity_types"].items()):
        print(f"  - {entity_type}: {count}")
    
    print(f"\nRelations in subgraph: {result['relation_count']}")
    
    print("\nSubgraph visualization:")
    print(f"{center_id} [{result['center_entity'].get('type', 'Unknown')}]")
    
    entities_by_depth = result.get("entities_by_depth", {})
    
    for depth in sorted(entities_by_depth.keys()):
        if depth == 0:
            continue
        
        entities_at_depth = entities_by_depth[depth]
        entities_str = ", ".join(entities_at_depth)
        
        indent = "  "
        connector = "|--" if depth < radius else "`--"
        print(f"{indent}{connector} [{depth} hop] {entities_str}")


# ==================== 格式化辅助函数 ====================
def format_currency(amount: float) -> str:
    """
    格式化金额为货币字符串
    
    参数:
        amount: 金额数值
        
    返回:
        格式化的货币字符串（如 $1.5M, $500K, $100）
    """
    if amount is None:
        return "$0"
    if amount >= 1_000_000:
        return f"${amount/1_000_000:.1f}M"
    elif amount >= 1_000:
        return f"${amount/1_000:.1f}K"
    return f"${amount:.0f}"


# ==================== 风险分析函数 ====================
def calculate_default_rate(graph_path: str, group_by: str) -> list:
    """
    按行业、银行或州计算违约率
    
    参数:
        graph_path: 图谱文件路径
        group_by: 分组维度（industry/bank/state）
        
    返回:
        违约率结果列表，每个元素包含:
        - 分组标识和名称
        - total_loans: 贷款总数
        - defaulted: 违约数量
        - default_rate: 违约率（百分比）
        
    说明:
        违约定义：贷款状态为 "CHGOFF"（Charge Off，核销）
    """
    entities, relations = load_graph(graph_path)
    
    # 分类获取各类实体
    loans = {eid: e for eid, e in entities.items() if e["type"] == "Loan"}
    borrowers = {eid: e for eid, e in entities.items() if e["type"] == "Borrower"}
    banks = {eid: e for eid, e in entities.items() if e["type"] == "Bank"}
    industries = {eid: e for eid, e in entities.items() if e["type"] == "Industry"}
    
    # 构建映射关系
    borrower_loans = {}      # 借款人 -> 贷款列表
    bank_loans = {}          # 银行 -> 贷款列表
    borrower_industry = {}   # 借款人 -> 行业
    borrower_state = {}      # 借款人 -> 州
    
    # 遍历关系构建映射
    for rel in relations:
        if rel["rel"] == "has_loan":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in loans:
                borrower_loans[from_id] = borrower_loans.get(from_id, [])
                borrower_loans[from_id].append(to_id)
            elif from_id in banks and to_id in loans:
                bank_loans[from_id] = bank_loans.get(from_id, [])
                bank_loans[from_id].append(to_id)
        elif rel["rel"] == "operates_in":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in industries:
                borrower_industry[from_id] = to_id
        elif rel["rel"] == "borrows_from":
            pass  # 借款人-银行关系
    
    # 获取借款人所在州
    for bid, borrower in borrowers.items():
        state = borrower.get("properties", {}).get("state")
        if state:
            borrower_state[bid] = state
    
    results = []
    
    # 按行业分组计算
    if group_by == "industry":
        industry_stats = {}
        for bid, loan_ids in borrower_loans.items():
            ind_id = borrower_industry.get(bid)
            if not ind_id:
                continue
            industry = industries.get(ind_id, {})
            naics_code = industry.get("properties", {}).get("naics_code", "Unknown")
            description = industry.get("properties", {}).get("description", "N/A")
            
            if naics_code not in industry_stats:
                industry_stats[naics_code] = {
                    "naics_code": naics_code,
                    "description": description,
                    "total_loans": 0,
                    "defaulted": 0
                }
            
            for loan_id in loan_ids:
                loan = loans.get(loan_id, {})
                status = loan.get("properties", {}).get("status", "")
                industry_stats[naics_code]["total_loans"] += 1
                if status == "CHGOFF":
                    industry_stats[naics_code]["defaulted"] += 1
        
        for stat in industry_stats.values():
            total = stat["total_loans"]
            defaulted = stat["defaulted"]
            rate = (defaulted / total * 100) if total > 0 else 0
            results.append({
                "naics_code": stat["naics_code"],
                "description": stat["description"],
                "total_loans": total,
                "defaulted": defaulted,
                "default_rate": rate
            })
        results.sort(key=lambda x: x["default_rate"], reverse=True)
        
    # 按银行分组计算
    elif group_by == "bank":
        bank_stats = {}
        for bank_id, loan_ids in bank_loans.items():
            bank = banks.get(bank_id, {})
            bank_name = bank.get("properties", {}).get("name", "Unknown")
            
            if bank_id not in bank_stats:
                bank_stats[bank_id] = {
                    "bank_name": bank_name,
                    "total_loans": 0,
                    "defaulted": 0
                }
            
            for loan_id in loan_ids:
                loan = loans.get(loan_id, {})
                status = loan.get("properties", {}).get("status", "")
                bank_stats[bank_id]["total_loans"] += 1
                if status == "CHGOFF":
                    bank_stats[bank_id]["defaulted"] += 1
        
        for stat in bank_stats.values():
            total = stat["total_loans"]
            defaulted = stat["defaulted"]
            rate = (defaulted / total * 100) if total > 0 else 0
            results.append({
                "bank_name": stat["bank_name"],
                "total_loans": total,
                "defaulted": defaulted,
                "default_rate": rate
            })
        results.sort(key=lambda x: x["default_rate"], reverse=True)
        
    # 按州分组计算
    elif group_by == "state":
        state_stats = {}
        for bid, loan_ids in borrower_loans.items():
            state = borrower_state.get(bid, "Unknown")
            
            if state not in state_stats:
                state_stats[state] = {
                    "state": state,
                    "total_loans": 0,
                    "defaulted": 0
                }
            
            for loan_id in loan_ids:
                loan = loans.get(loan_id, {})
                status = loan.get("properties", {}).get("status", "")
                state_stats[state]["total_loans"] += 1
                if status == "CHGOFF":
                    state_stats[state]["defaulted"] += 1
        
        for stat in state_stats.values():
            total = stat["total_loans"]
            defaulted = stat["defaulted"]
            rate = (defaulted / total * 100) if total > 0 else 0
            results.append({
                "state": stat["state"],
                "total_loans": total,
                "defaulted": defaulted,
                "default_rate": rate
            })
        results.sort(key=lambda x: x["default_rate"], reverse=True)
    
    return results


def print_default_rate(results: list, group_by: str):
    """
    以表格格式打印违约率结果
    
    参数:
        results: calculate_default_rate函数返回的结果列表
        group_by: 分组维度
    """
    if group_by == "industry":
        print("=== Default Rate by Industry ===")
        print(f"{'NAICS Code':<12} | {'Description':<30} | {'Total Loans':>12} | {'Defaulted':>10} | {'Default Rate':>12}")
        print("-" * 85)
        for r in results:
            desc = r["description"][:28] + ".." if r["description"] and len(r["description"]) > 30 else (r["description"] or "N/A")
            print(f"{r['naics_code']:<12} | {desc:<30} | {r['total_loans']:>12} | {r['defaulted']:>10} | {r['default_rate']:>11.1f}%")
    elif group_by == "bank":
        print("=== Default Rate by Bank ===")
        print(f"{'Bank Name':<40} | {'Total Loans':>12} | {'Defaulted':>10} | {'Default Rate':>12}")
        print("-" * 85)
        for r in results:
            name = r["bank_name"][:38] + ".." if r["bank_name"] and len(r["bank_name"]) > 40 else (r["bank_name"] or "N/A")
            print(f"{name:<40} | {r['total_loans']:>12} | {r['defaulted']:>10} | {r['default_rate']:>11.1f}%")
    elif group_by == "state":
        print("=== Default Rate by State ===")
        print(f"{'State':<10} | {'Total Loans':>12} | {'Defaulted':>10} | {'Default Rate':>12}")
        print("-" * 55)
        for r in results:
            print(f"{r['state']:<10} | {r['total_loans']:>12} | {r['defaulted']:>10} | {r['default_rate']:>11.1f}%")


def calculate_exposure(graph_path: str, bank_name: str = None, industry_code: str = None) -> dict:
    """
    计算银行或行业的风险敞口
    
    参数:
        graph_path: 图谱文件路径
        bank_name: 银行名称（可选）
        industry_code: 行业NAICS代码（可选）
        
    返回:
        风险敞口字典，包含:
        - total_gross_approval: 批准总额
        - sba_guaranteed: SBA担保金额
        - total_charge_off: 核销总额
        - active_loans: 活跃贷款数
        - defaulted_loans: 违约贷款数
        
    说明:
        风险敞口表示机构在某特定领域面临的潜在损失金额
    """
    entities, relations = load_graph(graph_path)
    
    # 分类获取各类实体
    loans = {eid: e for eid, e in entities.items() if e["type"] == "Loan"}
    borrowers = {eid: e for eid, e in entities.items() if e["type"] == "Borrower"}
    banks = {eid: e for eid, e in entities.items() if e["type"] == "Bank"}
    industries = {eid: e for eid, e in entities.items() if e["type"] == "Industry"}
    
    # 构建映射关系
    borrower_loans = {}
    bank_loans = {}
    borrower_industry = {}
    
    for rel in relations:
        if rel["rel"] == "has_loan":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in loans:
                borrower_loans[from_id] = borrower_loans.get(from_id, [])
                borrower_loans[from_id].append(to_id)
            elif from_id in banks and to_id in loans:
                bank_loans[from_id] = bank_loans.get(from_id, [])
                bank_loans[from_id].append(to_id)
        elif rel["rel"] == "operates_in":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in industries:
                borrower_industry[from_id] = to_id
    
    # 确定目标贷款集合
    target_loan_ids = set()
    result = {
        "total_gross_approval": 0,
        "sba_guaranteed": 0,
        "total_charge_off": 0,
        "active_loans": 0,
        "defaulted_loans": 0
    }
    
    # 按银行计算敞口
    if bank_name:
        bank_id = None
        for bid, bank in banks.items():
            if bank.get("properties", {}).get("name", "").lower() == bank_name.lower():
                bank_id = bid
                break
        
        if not bank_id:
            return {"error": f"Bank not found: {bank_name}"}
        
        target_loan_ids = set(bank_loans.get(bank_id, []))
        result["target_name"] = bank_name
        result["target_type"] = "bank"
        
    # 按行业计算敞口
    elif industry_code:
        industry_id = f"ind_{industry_code}"
        if industry_id not in industries:
            return {"error": f"Industry not found: {industry_code}"}
        
        for bid, ind_id in borrower_industry.items():
            if ind_id == industry_id:
                target_loan_ids.update(borrower_loans.get(bid, []))
        
        industry = industries.get(industry_id, {})
        result["target_name"] = industry.get("properties", {}).get("description", industry_code)
        result["target_type"] = "industry"
        result["naics_code"] = industry_code
    
    # 汇总贷款数据
    for loan_id in target_loan_ids:
        loan = loans.get(loan_id, {})
        props = loan.get("properties", {})
        
        gross = props.get("gross_approval", 0) or 0
        sba = props.get("sba_guaranteed", 0) or 0
        charge_off = props.get("charge_off_amount", 0) or 0
        status = props.get("status", "")
        
        result["total_gross_approval"] += gross
        result["sba_guaranteed"] += sba
        result["total_charge_off"] += charge_off
        
        if status == "CHGOFF":
            result["defaulted_loans"] += 1
        else:
            result["active_loans"] += 1
    
    return result


def print_exposure(result: dict):
    """
    打印风险敞口结果
    
    参数:
        result: calculate_exposure函数返回的结果字典
    """
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    target_type = result.get("target_type", "")
    target_name = result.get("target_name", "Unknown")
    
    if target_type == "bank":
        print(f"=== Risk Exposure for Bank: {target_name} ===")
    elif target_type == "industry":
        naics = result.get("naics_code", "")
        print(f"=== Risk Exposure for Industry: {target_name} (NAICS: {naics}) ===")
    
    print(f"Total Gross Approval: {format_currency(result['total_gross_approval'])}")
    print(f"SBA Guaranteed: {format_currency(result['sba_guaranteed'])}")
    print(f"Total Charge-Off: {format_currency(result['total_charge_off'])}")
    print(f"Active Loans: {result['active_loans']}")
    print(f"Defaulted Loans: {result['defaulted_loans']}")


def find_related_risk(graph_path: str, borrower_name: str) -> dict:
    """
    查找借款人的相关风险信息
    
    参数:
        graph_path: 图谱文件路径
        borrower_name: 借款人名称
        
    返回:
        相关风险信息字典，包含:
        - borrower_name: 借款人名称
        - loan_count: 贷款数量
        - total_exposure: 总敞口
        - banks: 关联银行列表
        - industry: 所属行业
        - charge_offs: 核销次数
    """
    entities, relations = load_graph(graph_path)
    
    # 分类获取各类实体
    loans = {eid: e for eid, e in entities.items() if e["type"] == "Loan"}
    borrowers = {eid: e for eid, e in entities.items() if e["type"] == "Borrower"}
    banks = {eid: e for eid, e in entities.items() if e["type"] == "Bank"}
    industries = {eid: e for eid, e in entities.items() if e["type"] == "Industry"}
    
    # 查找借款人
    borrower_id = None
    for bid, borrower in borrowers.items():
        if borrower.get("properties", {}).get("name", "").lower() == borrower_name.lower():
            borrower_id = bid
            break
    
    if not borrower_id:
        return {"error": f"Borrower not found: {borrower_name}"}
    
    borrower = borrowers[borrower_id]
    
    # 收集相关信息
    borrower_loans = []
    borrower_banks = set()
    borrower_industry = None
    total_exposure = 0
    charge_offs = 0
    
    for rel in relations:
        if rel["from"] == borrower_id:
            if rel["rel"] == "has_loan" and rel["to"] in loans:
                loan = loans[rel["to"]]
                props = loan.get("properties", {})
                borrower_loans.append(loan)
                total_exposure += props.get("gross_approval", 0) or 0
                if props.get("status") == "CHGOFF":
                    charge_offs += 1
                    
            elif rel["rel"] == "borrows_from" and rel["to"] in banks:
                bank = banks[rel["to"]]
                bank_name = bank.get("properties", {}).get("name", "Unknown")
                borrower_banks.add(bank_name)
                
            elif rel["rel"] == "operates_in" and rel["to"] in industries:
                industry = industries[rel["to"]]
                borrower_industry = industry.get("properties", {}).get("description", "Unknown")
    
    return {
        "borrower_name": borrower.get("properties", {}).get("name", borrower_name),
        "loan_count": len(borrower_loans),
        "total_exposure": total_exposure,
        "banks": list(borrower_banks),
        "industry": borrower_industry,
        "charge_offs": charge_offs
    }


def print_related_risk(result: dict):
    """
    打印相关风险结果
    
    参数:
        result: find_related_risk函数返回的结果字典
    """
    if "error" in result:
        print(f"Error: {result['error']}")
        return
    
    print(f"=== Related Risk for Borrower: {result['borrower_name']} ===")
    print(f"Loans: {result['loan_count']}")
    print(f"Total Exposure: {format_currency(result['total_exposure'])}")
    print(f"Banks: {', '.join(result['banks']) if result['banks'] else 'None'}")
    print(f"Industry: {result['industry'] or 'Unknown'}")
    print(f"Default History: {result['charge_offs']} charge-off(s)")


def calculate_concentration(graph_path: str, group_by: str, top_n: int = 10) -> dict:
    """
    计算集中度风险
    
    参数:
        graph_path: 图谱文件路径
        group_by: 分组维度（industry/bank）
        top_n: 返回前N个结果
        
    返回:
        集中度风险字典，包含:
        - group_by: 分组维度
        - total_portfolio_amount: 投资组合总额
        - total_loan_count: 贷款总数
        - concentrations: 集中度列表（按金额排序）
        
    说明:
        集中度风险衡量投资组合在某特定领域的集中程度
        高集中度意味着更高的系统性风险
    """
    entities, relations = load_graph(graph_path)
    
    # 分类获取各类实体
    loans = {eid: e for eid, e in entities.items() if e["type"] == "Loan"}
    borrowers = {eid: e for eid, e in entities.items() if e["type"] == "Borrower"}
    banks = {eid: e for eid, e in entities.items() if e["type"] == "Bank"}
    industries = {eid: e for eid, e in entities.items() if e["type"] == "Industry"}
    
    # 构建映射关系
    borrower_loans = {}
    bank_loans = {}
    borrower_industry = {}
    
    for rel in relations:
        if rel["rel"] == "has_loan":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in loans:
                borrower_loans[from_id] = borrower_loans.get(from_id, [])
                borrower_loans[from_id].append(to_id)
            elif from_id in banks and to_id in loans:
                bank_loans[from_id] = bank_loans.get(from_id, [])
                bank_loans[from_id].append(to_id)
        elif rel["rel"] == "operates_in":
            from_id = rel["from"]
            to_id = rel["to"]
            if from_id in borrowers and to_id in industries:
                borrower_industry[from_id] = to_id
    
    # 计算投资组合总额
    total_amount = 0
    total_count = 0
    for loan in loans.values():
        total_amount += loan.get("properties", {}).get("gross_approval", 0) or 0
        total_count += 1
    
    results = []
    
    # 按行业计算集中度
    if group_by == "industry":
        industry_stats = {}
        for bid, loan_ids in borrower_loans.items():
            ind_id = borrower_industry.get(bid)
            if not ind_id:
                continue
            industry = industries.get(ind_id, {})
            description = industry.get("properties", {}).get("description", "Unknown")
            
            if ind_id not in industry_stats:
                industry_stats[ind_id] = {
                    "industry": description,
                    "loan_count": 0,
                    "total_amount": 0
                }
            
            for loan_id in loan_ids:
                loan = loans.get(loan_id, {})
                amount = loan.get("properties", {}).get("gross_approval", 0) or 0
                industry_stats[ind_id]["loan_count"] += 1
                industry_stats[ind_id]["total_amount"] += amount
        
        for stat in industry_stats.values():
            pct = (stat["total_amount"] / total_amount * 100) if total_amount > 0 else 0
            results.append({
                "name": stat["industry"],
                "loan_count": stat["loan_count"],
                "total_amount": stat["total_amount"],
                "percentage": pct
            })
        results.sort(key=lambda x: x["total_amount"], reverse=True)
        
    # 按银行计算集中度
    elif group_by == "bank":
        bank_stats = {}
        for bank_id, loan_ids in bank_loans.items():
            bank = banks.get(bank_id, {})
            bank_name = bank.get("properties", {}).get("name", "Unknown")
            
            if bank_id not in bank_stats:
                bank_stats[bank_id] = {
                    "name": bank_name,
                    "loan_count": 0,
                    "total_amount": 0
                }
            
            for loan_id in loan_ids:
                loan = loans.get(loan_id, {})
                amount = loan.get("properties", {}).get("gross_approval", 0) or 0
                bank_stats[bank_id]["loan_count"] += 1
                bank_stats[bank_id]["total_amount"] += amount
        
        for stat in bank_stats.values():
            pct = (stat["total_amount"] / total_amount * 100) if total_amount > 0 else 0
            results.append({
                "name": stat["name"],
                "loan_count": stat["loan_count"],
                "total_amount": stat["total_amount"],
                "percentage": pct
            })
        results.sort(key=lambda x: x["total_amount"], reverse=True)
    
    return {
        "group_by": group_by,
        "total_portfolio_amount": total_amount,
        "total_loan_count": total_count,
        "concentrations": results[:top_n]
    }


def print_concentration(result: dict):
    """
    打印集中度风险结果
    
    参数:
        result: calculate_concentration函数返回的结果字典
    """
    group_by = result.get("group_by", "")
    title = "Industry" if group_by == "industry" else "Bank"
    
    print(f"=== Concentration Risk by {title} ===")
    print(f"{'Name':<40} | {'Loan Count':>12} | {'Total Amount':>15} | {'% of Portfolio':>15}")
    print("-" * 95)
    
    for r in result["concentrations"]:
        name = r["name"][:38] + ".." if r["name"] and len(r["name"]) > 40 else (r["name"] or "N/A")
        print(f"{name:<40} | {r['loan_count']:>12} | {format_currency(r['total_amount']):>15} | {r['percentage']:>14.1f}%")
    
    print(f"\nTotal Portfolio: {format_currency(result['total_portfolio_amount'])} ({result['total_loan_count']} loans)")


# ==================== 辅助格式化函数 ====================
def format_currency(amount: float, compact: bool = False) -> str:
    """
    格式化货币金额
    
    参数:
        amount: 金额数值
        compact: 是否使用紧凑格式（如 1.5M 而非 1,500,000）
        
    返回:
        格式化的货币字符串
    """
    if amount is None:
        return "N/A"
    if compact:
        if amount >= 1_000_000:
            return f"${amount/1_000_000:.1f}M"
        elif amount >= 1_000:
            return f"${amount/1_000:.0f}K"
        else:
            return f"${amount:.0f}"
    return f"${amount:,.0f}"


def format_percent(value: float) -> str:
    """
    格式化百分比
    
    参数:
        value: 百分比数值
        
    返回:
        格式化的百分比字符串
    """
    if value is None:
        return "N/A"
    return f"{value:.1f}%"


# ==================== 实体查询辅助函数 ====================
def get_entity_by_id(entities: dict, entity_id: str) -> dict:
    """
    根据ID获取实体
    
    参数:
        entities: 实体字典
        entity_id: 实体ID
        
    返回:
        实体对象，如果不存在则返回None
    """
    return entities.get(entity_id)


def get_entities_by_type(entities: dict, type_name: str) -> list:
    """
    获取指定类型的所有实体
    
    参数:
        entities: 实体字典
        type_name: 实体类型名称
        
    返回:
        该类型的实体列表
    """
    return [e for e in entities.values() if e["type"] == type_name]


def get_related_entities(entities: dict, relations: list, from_id: str, rel_type: str = None) -> list:
    """
    获取与指定实体相关的所有实体
    
    参数:
        entities: 实体字典
        relations: 关系列表
        from_id: 源实体ID
        rel_type: 关系类型（可选，用于过滤）
        
    返回:
        相关实体列表，每个元素包含entity和relation
    """
    related = []
    for rel in relations:
        if rel["from"] == from_id:
            if rel_type is None or rel["rel"] == rel_type:
                target = entities.get(rel["to"])
                if target:
                    related.append({"entity": target, "relation": rel})
    return related


def get_reverse_relations(relations: list, to_id: str, rel_type: str = None) -> list:
    """
    获取指向指定实体的所有关系
    
    参数:
        relations: 关系列表
        to_id: 目标实体ID
        rel_type: 关系类型（可选，用于过滤）
        
    返回:
        关系列表
    """
    result = []
    for rel in relations:
        if rel["to"] == to_id:
            if rel_type is None or rel["rel"] == rel_type:
                result.append(rel)
    return result


def _calculate_default_rate_from_loans(loans: list) -> float:
    """
    从贷款列表计算违约率
    
    参数:
        loans: 贷款列表（包含entity和relation的字典）
        
    返回:
        违约率（百分比）
    """
    if not loans:
        return 0.0
    total = len(loans)
    charged_off = sum(1 for l in loans 
                      if l["entity"]["properties"].get("status", "").upper() == "CHGOFF")
    if total == 0:
        return 0.0
    return (charged_off / total) * 100


# ==================== 风险汇总分析函数 ====================
def risk_summary(graph_path: str, by: str) -> dict:
    """
    生成风险汇总报告，按行业、银行或州分组
    
    参数:
        graph_path: 图谱文件路径
        by: 分组维度（industry/bank/state）
        
    返回:
        风险汇总字典，包含分组信息和汇总列表
    """
    entities, relations = load_graph(graph_path)
    
    # 获取各类实体
    loans = get_entities_by_type(entities, "Loan")
    banks = {e["id"]: e for e in get_entities_by_type(entities, "Bank")}
    borrowers = {e["id"]: e for e in get_entities_by_type(entities, "Borrower")}
    industries = {e["id"]: e for e in get_entities_by_type(entities, "Industry")}
    
    # 构建映射关系
    loan_bank_map = {}        # 贷款 -> 银行
    loan_borrower_map = {}    # 贷款 -> 借款人
    
    for rel in relations:
        if rel["rel"] == "has_loan":
            if rel["from"].startswith("bank_"):
                loan_bank_map[rel["to"]] = rel["from"]
            elif rel["from"].startswith("borr_"):
                loan_borrower_map[rel["to"]] = rel["from"]
    
    # 借款人 -> 行业映射
    borrower_industry_map = {}
    for rel in relations:
        if rel["rel"] == "operates_in" and rel["from"].startswith("borr_"):
            borrower_industry_map[rel["from"]] = rel["to"]
    
    # 按分组汇总统计
    summary = {}
    
    for loan in loans:
        loan_id = loan["id"]
        props = loan["properties"]
        amount = props.get("gross_approval", 0) or 0
        status = (props.get("status") or "").upper()
        charge_off = props.get("charge_off_amount", 0) or 0
        
        borrower_id = loan_borrower_map.get(loan_id)
        bank_id = loan_bank_map.get(loan_id)
        
        borrower = borrowers.get(borrower_id, {})
        bank = banks.get(bank_id, {})
        
        # 确定分组键
        group_key = None
        group_name = None
        
        if by == "industry":
            industry_id = borrower_industry_map.get(borrower_id)
            if industry_id:
                industry = industries.get(industry_id, {})
                naics = industry.get("properties", {}).get("naics_code", "Unknown")
                desc = industry.get("properties", {}).get("description", "Unknown")
                group_key = industry_id
                group_name = f"{desc} ({naics})"
            else:
                group_key = "unknown"
                group_name = "Unknown Industry"
                
        elif by == "bank":
            if bank_id:
                bank_name = bank.get("properties", {}).get("name", "Unknown")
                group_key = bank_id
                group_name = bank_name
            else:
                group_key = "unknown"
                group_name = "Unknown Bank"
                
        elif by == "state":
            state = borrower.get("properties", {}).get("state", "Unknown")
            group_key = state or "Unknown"
            group_name = group_key
        
        # 初始化分组统计
        if group_key not in summary:
            summary[group_key] = {
                "name": group_name,
                "loans": [],
                "total_amount": 0,
                "charge_off_amount": 0,
                "guaranteed": 0,
                "defaults": 0
            }
        
        # 累加统计
        summary[group_key]["loans"].append(loan)
        summary[group_key]["total_amount"] += amount
        summary[group_key]["charge_off_amount"] += charge_off
        if props.get("sba_guaranteed"):
            summary[group_key]["guaranteed"] += props["sba_guaranteed"]
        if status == "CHGOFF":
            summary[group_key]["defaults"] += 1
    
    # 计算最终结果
    result = []
    for key, data in summary.items():
        loan_count = len(data["loans"])
        default_rate = (data["defaults"] / loan_count * 100) if loan_count > 0 else 0
        avg_amount = data["total_amount"] / loan_count if loan_count > 0 else 0
        
        result.append({
            "group": data["name"],
            "loans": loan_count,
            "total_amount": data["total_amount"],
            "avg_amount": avg_amount,
            "default_rate": default_rate,
            "charge_off": data["charge_off_amount"],
            "guaranteed": data["guaranteed"]
        })
    
    # 按总金额降序排序
    result.sort(key=lambda x: x["total_amount"], reverse=True)
    return {"by": by, "summary": result}


def print_risk_summary(result: dict):
    """
    打印格式化的风险汇总报告
    
    参数:
        result: risk_summary函数返回的结果字典
    """
    by = result["by"]
    summary = result["summary"]
    
    by_title = {"industry": "Industry", "bank": "Bank", "state": "State"}
    print(f"\n=== Risk Summary by {by_title.get(by, by.title())} ===")
    
    if by == "industry":
        print(f"{'Industry':<40} | {'Loans':>6} | {'Total Amount':>12} | {'Avg Amount':>10} | {'Default Rate':>11} | {'Charge-Off':>10}")
        print("-" * 100)
        for item in summary:
            industry = item["group"][:38] if len(item["group"]) > 38 else item["group"]
            print(f"{industry:<40} | {item['loans']:>6} | {format_currency(item['total_amount'], True):>12} | {format_currency(item['avg_amount'], True):>10} | {format_percent(item['default_rate']):>11} | {format_currency(item['charge_off'], True):>10}")
    
    elif by == "bank":
        print(f"{'Bank':<40} | {'Loans':>6} | {'Total Amount':>12} | {'Guaranteed':>10} | {'Default Rate':>11}")
        print("-" * 90)
        for item in summary:
            bank = item["group"][:38] if len(item["group"]) > 38 else item["group"]
            print(f"{bank:<40} | {item['loans']:>6} | {format_currency(item['total_amount'], True):>12} | {format_currency(item['guaranteed'], True):>10} | {format_percent(item['default_rate']):>11}")
    
    elif by == "state":
        print(f"{'State':<10} | {'Loans':>6} | {'Total Amount':>12} | {'Avg Amount':>10} | {'Default Rate':>11} | {'Charge-Off':>10}")
        print("-" * 70)
        for item in summary:
            print(f"{item['group']:<10} | {item['loans']:>6} | {format_currency(item['total_amount'], True):>12} | {format_currency(item['avg_amount'], True):>10} | {format_percent(item['default_rate']):>11} | {format_currency(item['charge_off'], True):>10}")


# ==================== 银行风险分析函数 ====================
def bank_risk(graph_path: str, bank_name: str) -> dict:
    """
    分析特定银行的风险状况
    
    参数:
        graph_path: 图谱文件路径
        bank_name: 银行名称（支持部分匹配）
        
    返回:
        银行风险分析结果字典
    """
    entities, relations = load_graph(graph_path)
    
    # 查找匹配的银行
    banks = get_entities_by_type(entities, "Bank")
    matching_banks = [b for b in banks 
                      if bank_name.lower() in b["properties"].get("name", "").lower()]
    
    if not matching_banks:
        return {"error": f"Bank not found: {bank_name}"}
    
    bank = matching_banks[0]
    bank_id = bank["id"]
    bank_props = bank["properties"]
    
    # 获取银行的所有贷款
    loan_relations = get_related_entities(entities, relations, bank_id, "has_loan")
    
    # 统计各项指标
    total_amount = 0
    guaranteed = 0
    active = 0
    paid_full = 0
    charged_off = 0
    charge_off_amount = 0
    industries = {}
    
    for loan_rel in loan_relations:
        loan = loan_rel["entity"]
        props = loan["properties"]
        amount = props.get("gross_approval", 0) or 0
        total_amount += amount
        
        if props.get("sba_guaranteed"):
            guaranteed += props["sba_guaranteed"]
        
        status = (props.get("status") or "").upper()
        if status == "CURRENT":
            active += 1
        elif status == "PIF":
            paid_full += 1
        elif status == "CHGOFF":
            charged_off += 1
            if props.get("charge_off_amount"):
                charge_off_amount += props["charge_off_amount"]
    
    # 统计行业分布
    for rel in relations:
        if rel["rel"] == "has_loan" and rel["from"] == bank_id:
            loan_id = rel["to"]
            borrower_rel = next((r for r in relations 
                                if r["rel"] == "has_loan" and r["from"].startswith("borr_") and r["to"] == loan_id), None)
            if borrower_rel:
                borrower_id = borrower_rel["from"]
                industry_rel = next((r for r in relations 
                                    if r["rel"] == "operates_in" and r["from"] == borrower_id), None)
                if industry_rel:
                    industry_id = industry_rel["to"]
                    industry = entities.get(industry_id, {})
                    industry_desc = industry.get("properties", {}).get("description", "Unknown")
                    if industry_desc not in industries:
                        industries[industry_desc] = {"count": 0, "amount": 0}
                    industries[industry_desc]["count"] += 1
                    industries[industry_desc]["amount"] += amount
    
    # 计算风险指标
    total_loans = len(loan_relations)
    default_rate = (charged_off / total_loans * 100) if total_loans > 0 else 0
    avg_loan_size = total_amount / total_loans if total_loans > 0 else 0
    
    # 获取前5大行业
    top_industries = sorted(industries.items(), key=lambda x: x[1]["amount"], reverse=True)[:5]
    
    return {
        "bank_name": bank_props.get("name"),
        "location": f"{bank_props.get('state', 'N/A')}, {bank_props.get('city', 'N/A')}",
        "fdic_number": bank_props.get("fdic_number"),
        "total_loans": total_loans,
        "total_amount": total_amount,
        "guaranteed": guaranteed,
        "active_loans": active,
        "paid_in_full": paid_full,
        "charged_off": charged_off,
        "default_rate": default_rate,
        "charge_off_amount": charge_off_amount,
        "avg_loan_size": avg_loan_size,
        "top_industries": [{"industry": k, "loans": v["count"], "amount": v["amount"]} 
                          for k, v in top_industries]
    }


def print_bank_risk(result: dict):
    """
    打印格式化的银行风险分析结果
    
    参数:
        result: bank_risk函数返回的结果字典
    """
    if "error" in result:
        print(f"\nError: {result['error']}")
        return
    
    print(f"\n=== Bank Risk Analysis: {result['bank_name']} ===")
    print("\nBasic Info:")
    print(f"  - Location: {result['location']}")
    if result.get('fdic_number'):
        print(f"  - FDIC Number: {result['fdic_number']}")
    
    print("\nPortfolio Summary:")
    print(f"  - Total Loans: {result['total_loans']}")
    print(f"  - Total Amount: {format_currency(result['total_amount'])}")
    print(f"  - SBA Guaranteed: {format_currency(result['guaranteed'])}")
    print(f"  - Active Loans: {result['active_loans']}")
    print(f"  - Paid in Full: {result['paid_in_full']}")
    print(f"  - Charged Off: {result['charged_off']}")
    
    print("\nRisk Metrics:")
    print(f"  - Default Rate: {format_percent(result['default_rate'])}")
    print(f"  - Charge-Off Amount: {format_currency(result['charge_off_amount'])}")
    print(f"  - Average Loan Size: {format_currency(result['avg_loan_size'])}")
    
    if result['top_industries']:
        print("\nTop Industries:")
        for ind in result['top_industries']:
            print(f"  - {ind['industry']}: {ind['loans']} loans ({format_currency(ind['amount'], True)})")


# ==================== 行业风险分析函数 ====================
def industry_risk(graph_path: str, naics_code: str) -> dict:
    """
    分析特定行业的风险状况
    
    参数:
        graph_path: 图谱文件路径
        naics_code: NAICS行业代码
        
    返回:
        行业风险分析结果字典
    """
    entities, relations = load_graph(graph_path)
    
    # 查找行业实体
    industry_id = generate_industry_id(naics_code)
    industry = entities.get(industry_id)
    
    if not industry:
        # 尝试模糊匹配
        matching_industries = [e for e in entities.values() 
                              if e["type"] == "Industry" and 
                              naics_code in e["properties"].get("naics_code", "")]
        if matching_industries:
            industry = matching_industries[0]
            industry_id = industry["id"]
        else:
            return {"error": f"Industry not found: NAICS {naics_code}"}
    
    industry_props = industry["properties"]
    
    # 获取该行业的所有借款人
    borrower_ids = [rel["from"] for rel in relations 
                   if rel["rel"] == "operates_in" and rel["to"] == industry_id]
    
    # 统计各项指标
    total_loans = 0
    total_amount = 0
    charge_off_amount = 0
    defaults = 0
    jobs_supported = 0
    banks = {}
    states = {}
    
    for borrower_id in borrower_ids:
        loan_rels = [rel for rel in relations 
                    if rel["rel"] == "has_loan" and rel["from"] == borrower_id]
        
        for loan_rel in loan_rels:
            loan_id = loan_rel["to"]
            loan = entities.get(loan_id)
            if not loan:
                continue
            
            total_loans += 1
            props = loan["properties"]
            amount = props.get("gross_approval", 0) or 0
            total_amount += amount
            
            if props.get("charge_off_amount"):
                charge_off_amount += props["charge_off_amount"]
            
            status = (props.get("status") or "").upper()
            if status == "CHGOFF":
                defaults += 1
            
            if props.get("jobs_supported"):
                jobs_supported += props["jobs_supported"]
            
            # 统计银行分布
            bank_rel = next((r for r in relations 
                           if r["rel"] == "has_loan" and r["to"] == loan_id and r["from"].startswith("bank_")), None)
            if bank_rel:
                bank = entities.get(bank_rel["from"], {})
                bank_name = bank.get("properties", {}).get("name", "Unknown")
                if bank_name not in banks:
                    banks[bank_name] = 0
                banks[bank_name] += 1
            
            # 统计地区分布
            borrower = entities.get(borrower_id, {})
            state = borrower.get("properties", {}).get("state", "Unknown")
            if state:
                if state not in states:
                    states[state] = 0
                states[state] += 1
    
    # 计算风险指标
    default_rate = (defaults / total_loans * 100) if total_loans > 0 else 0
    avg_loan_size = total_amount / total_loans if total_loans > 0 else 0
    
    # 获取前5大银行和州
    top_banks = sorted(banks.items(), key=lambda x: x[1], reverse=True)[:5]
    top_states = sorted(states.items(), key=lambda x: x[1], reverse=True)[:5]
    
    return {
        "naics_code": industry_props.get("naics_code"),
        "description": industry_props.get("description"),
        "total_loans": total_loans,
        "total_amount": total_amount,
        "avg_loan_size": avg_loan_size,
        "default_rate": default_rate,
        "charge_off_amount": charge_off_amount,
        "jobs_supported": jobs_supported,
        "top_banks": [{"bank": k, "loans": v} for k, v in top_banks],
        "top_states": [{"state": k, "loans": v} for k, v in top_states]
    }


def print_industry_risk(result: dict):
    """
    打印格式化的行业风险分析结果
    
    参数:
        result: industry_risk函数返回的结果字典
    """
    if "error" in result:
        print(f"\nError: {result['error']}")
        return
    
    print(f"\n=== Industry Risk Analysis: {result['naics_code']} - {result['description']} ===")
    
    print("\nLoan Summary:")
    print(f"  - Total Loans: {result['total_loans']}")
    print(f"  - Total Amount: {format_currency(result['total_amount'])}")
    print(f"  - Average Loan Size: {format_currency(result['avg_loan_size'])}")
    
    print("\nRisk Metrics:")
    print(f"  - Default Rate: {format_percent(result['default_rate'])}")
    print(f"  - Charge-Off Amount: {format_currency(result['charge_off_amount'])}")
    print(f"  - Jobs Supported: {result['jobs_supported']:,}")
    
    if result['top_banks']:
        print("\nTop Banks:")
        for bank in result['top_banks']:
            print(f"  - {bank['bank']}: {bank['loans']} loans")
    
    if result['top_states']:
        print("\nTop States:")
        for state in result['top_states']:
            print(f"  - {state['state']}: {state['loans']} loans")


# ==================== 借款人关联查询函数 ====================
def borrower_links(graph_path: str, name: str = None, borrower_id: str = None) -> dict:
    """
    查找借款人的所有关联信息
    
    参数:
        graph_path: 图谱文件路径
        name: 借款人名称（支持部分匹配）
        borrower_id: 借款人ID
        
    返回:
        借款人关联信息字典
    """
    entities, relations = load_graph(graph_path)
    
    borrower = None
    
    # 按ID或名称查找借款人
    if borrower_id:
        borrower = entities.get(borrower_id)
    elif name:
        matching = [e for e in entities.values() 
                   if e["type"] == "Borrower" and name.lower() in e["properties"].get("name", "").lower()]
        if matching:
            borrower = matching[0]
    
    if not borrower:
        return {"error": f"Borrower not found: {name or borrower_id}"}
    
    borrower_id = borrower["id"]
    borrower_props = borrower["properties"]
    
    # 获取借款人的所有贷款
    loan_rels = get_related_entities(entities, relations, borrower_id, "has_loan")
    
    loans = []
    banks = {}
    total_exposure = 0
    charge_offs = []
    
    for loan_rel in loan_rels:
        loan = loan_rel["entity"]
        loan_id = loan["id"]
        props = loan["properties"]
        amount = props.get("gross_approval", 0) or 0
        total_exposure += amount
        
        status = (props.get("status") or "UNKNOWN").upper()
        
        # 获取贷款关联的银行
        bank_rel = next((r for r in relations 
                        if r["rel"] == "has_loan" and r["to"] == loan_id and r["from"].startswith("bank_")), None)
        bank_name = "Unknown"
        if bank_rel:
            bank = entities.get(bank_rel["from"], {})
            bank_name = bank.get("properties", {}).get("name", "Unknown")
            if bank_name not in banks:
                banks[bank_name] = 0
            banks[bank_name] += 1
        
        loans.append({
            "id": loan_id,
            "amount": amount,
            "status": status,
            "bank": bank_name
        })
        
        if status == "CHGOFF":
            charge_offs.append(amount)
    
    # 获取行业信息
    industry_rel = next((r for r in relations 
                        if r["rel"] == "operates_in" and r["from"] == borrower_id), None)
    industry_info = None
    if industry_rel:
        industry = entities.get(industry_rel["to"], {})
        industry_props = industry.get("properties", {})
        industry_info = {
            "description": industry_props.get("description"),
            "naics_code": industry_props.get("naics_code")
        }
    
    return {
        "borrower_id": borrower_id,
        "name": borrower_props.get("name"),
        "business_type": borrower_props.get("business_type"),
        "location": f"{borrower_props.get('street', '')}, {borrower_props.get('city', '')}, {borrower_props.get('state', '')}".strip(", "),
        "loans": loans,
        "banks": [{"name": k, "loans": v} for k, v in banks.items()],
        "industry": industry_info,
        "total_exposure": total_exposure,
        "charge_off_history": {"count": len(charge_offs), "amount": sum(charge_offs)}
    }


def print_borrower_links(result: dict):
    """
    打印格式化的借款人关联信息
    
    参数:
        result: borrower_links函数返回的结果字典
    """
    if "error" in result:
        print(f"\nError: {result['error']}")
        return
    
    print(f"\n=== Borrower Links: {result['name']} ===")
    print(f"Borrower ID: {result['borrower_id']}")
    
    loans = result.get('loans', [])
    print(f"\nLoans ({len(loans)}):")
    for i, loan in enumerate(loans, 1):
        print(f"  {i}. {loan['id']}: {format_currency(loan['amount'])} - {loan['status']} - {loan['bank']}")
    
    banks = result['banks']
    if banks:
        print("\nBanks:")
        for bank in banks:
            print(f"  - {bank['name']} ({bank['loans']} loans)")
    
    industry = result.get('industry')
    if industry:
        print(f"\nIndustry: {industry.get('description', 'N/A')} (NAICS {industry.get('naics_code', 'N/A')})")
    
    print("\nRisk Indicators:")
    print(f"  - Total Exposure: {format_currency(result['total_exposure'])}")
    charge_off = result.get('charge_off_history', {})
    print(f"  - Default History: {charge_off.get('count', 0)} charge-off(s) ({format_currency(charge_off.get('amount', 0))})")


# ==================== GraphRAG 辅助函数 ====================
# 注：GraphRAG核心函数已移至 graph_retriever.py 模块

def print_graphrag_result(result: dict):
    """打印GraphRAG提取结果"""
    if "error" in result:
        print(f"错误: {result['error']}")
        return
    
    print(generate_risk_prompt(result, "text"))


def print_risk_report(report: str):
    """打印风险报告"""
    print(report)


def print_tool_result(result: dict):
    """打印工具调用结果"""
    if "error" in result:
        print(f"错误: {result['error']}")
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))


# ==================== 主函数 - 命令行入口 ====================
def main():
    """
    主函数：解析命令行参数并执行相应操作
    
    支持的命令:
    - import-csv: 导入CSV数据到图谱
    - stats: 显示图谱统计信息
    - clear: 清空图谱
    - default-rate: 计算违约率
    - exposure: 计算风险敞口
    - related-risk: 查找相关风险
    - concentration: 计算集中度风险
    - risk-summary: 风险汇总报告
    - bank-risk: 银行风险分析
    - industry-risk: 行业风险分析
    - borrower-links: 借款人关联查询
    - graph-view: 查看实体关系树
    - graph-path: 查找实体间路径
    - graph-stats: 图谱统计信息
    - graph-export: 导出图谱数据
    - graph-subgraph: 提取子图
    - graphrag-extract: GraphRAG子图提取，生成LLM风控上下文
    - risk-report: 生成借款人风险解释报告
    - tool-call: 调用风控工具函数
    """
    parser = argparse.ArgumentParser(description="风险本体论数据导入管道")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    # import-csv 命令：导入CSV文件
    import_p = subparsers.add_parser("import-csv", help="导入CSV文件到图谱")
    import_p.add_argument("--file", "-f", required=True, help="CSV文件路径")
    import_p.add_argument("--limit", "-l", type=int, default=None, help="限制导入行数")
    import_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # stats 命令：显示统计信息
    stats_p = subparsers.add_parser("stats", help="显示图谱统计信息")
    stats_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # clear 命令：清空图谱
    clear_p = subparsers.add_parser("clear", help="清空图谱文件")
    clear_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # default-rate 命令：计算违约率
    default_rate_p = subparsers.add_parser("default-rate", help="按行业、银行或州计算违约率")
    default_rate_p.add_argument("--by", required=True, choices=["industry", "bank", "state"], help="分组维度")
    default_rate_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # exposure 命令：计算风险敞口
    exposure_p = subparsers.add_parser("exposure", help="计算银行或行业的风险敞口")
    exposure_p.add_argument("--bank", help="银行名称")
    exposure_p.add_argument("--industry", help="行业NAICS代码")
    exposure_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # related-risk 命令：查找相关风险
    related_risk_p = subparsers.add_parser("related-risk", help="查找借款人相关风险")
    related_risk_p.add_argument("--borrower", required=True, help="借款人名称")
    related_risk_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # concentration 命令：计算集中度风险
    concentration_p = subparsers.add_parser("concentration", help="计算集中度风险")
    concentration_p.add_argument("--by", required=True, choices=["industry", "bank"], help="分组维度")
    concentration_p.add_argument("--top", type=int, default=10, help="显示前N个结果")
    concentration_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # risk-summary 命令：风险汇总
    risk_summary_p = subparsers.add_parser("risk-summary", help="显示风险汇总报告")
    risk_summary_p.add_argument("--by", "-b", required=True, choices=["industry", "bank", "state"], help="分组维度")
    risk_summary_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # bank-risk 命令：银行风险分析
    bank_risk_p = subparsers.add_parser("bank-risk", help="分析特定银行的风险")
    bank_risk_p.add_argument("--bank", "-b", required=True, help="银行名称（支持部分匹配）")
    bank_risk_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # industry-risk 命令：行业风险分析
    industry_risk_p = subparsers.add_parser("industry-risk", help="分析特定行业的风险")
    industry_risk_p.add_argument("--naics", "-n", required=True, help="NAICS行业代码")
    industry_risk_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # borrower-links 命令：借款人关联查询
    borrower_links_p = subparsers.add_parser("borrower-links", help="查询借款人关联信息")
    borrower_links_p.add_argument("--name", "-n", help="借款人名称（支持部分匹配）")
    borrower_links_p.add_argument("--id", "-i", dest="borrower_id", help="借款人ID")
    borrower_links_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # graph-view 命令：查看实体关系树
    graph_view_p = subparsers.add_parser("graph-view", help="查看实体关系树")
    graph_view_p.add_argument("--id", required=True, dest="entity_id", help="实体ID")
    graph_view_p.add_argument("--depth", type=int, default=2, help="遍历深度（默认: 2）")
    graph_view_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # graph-path 命令：查找路径
    graph_path_p = subparsers.add_parser("graph-path", help="查找两个实体间的路径")
    graph_path_p.add_argument("--from", required=True, dest="from_id", help="起始实体ID")
    graph_path_p.add_argument("--to", required=True, dest="to_id", help="目标实体ID")
    graph_path_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # graph-stats 命令：图谱统计
    graph_stats_p = subparsers.add_parser("graph-stats", help="显示图谱综合统计信息")
    graph_stats_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # graph-export 命令：导出图谱
    graph_export_p = subparsers.add_parser("graph-export", help="导出图谱数据到文件")
    graph_export_p.add_argument("--format", required=True, choices=["json", "csv"], help="导出格式")
    graph_export_p.add_argument("--output", "-o", required=True, help="输出文件路径")
    graph_export_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # graph-subgraph 命令：提取子图
    graph_subgraph_p = subparsers.add_parser("graph-subgraph", help="提取以实体为中心的子图")
    graph_subgraph_p.add_argument("--center", required=True, help="中心实体ID")
    graph_subgraph_p.add_argument("--radius", type=int, default=2, help="子图半径（默认: 2）")
    graph_subgraph_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # ========== GraphRAG 智能风控分析命令 ==========
    
    # graphrag-extract 命令：GraphRAG子图提取
    graphrag_extract_p = subparsers.add_parser("graphrag-extract", help="GraphRAG子图提取，生成LLM风控上下文")
    graphrag_extract_p.add_argument("--id", "-i", required=True, dest="borrower_id", help="借款人ID")
    graphrag_extract_p.add_argument("--depth", "-d", type=int, default=2, help="提取深度（默认: 2）")
    graphrag_extract_p.add_argument("--format", "-f", choices=["text", "json"], default="text", help="输出格式（默认: text）")
    graphrag_extract_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # risk-report 命令：风险解释报告
    risk_report_p = subparsers.add_parser("risk-report", help="生成借款人风险解释报告")
    risk_report_p.add_argument("--id", "-i", required=True, dest="borrower_id", help="借款人ID")
    risk_report_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # tool-call 命令：工具调用接口
    tool_call_p = subparsers.add_parser("tool-call", help="调用风控工具函数")
    tool_call_p.add_argument("--tool", "-t", required=True, 
                             choices=["get_industry_default_rate", "get_bank_risk_profile", 
                                      "find_shared_bank_defaulters", "calculate_borrower_risk_score"],
                             help="工具名称")
    tool_call_p.add_argument("--naics", "-n", help="NAICS行业代码（用于get_industry_default_rate）")
    tool_call_p.add_argument("--bank", "-b", help="银行名称（用于get_bank_risk_profile）")
    tool_call_p.add_argument("--borrower", "-br", help="借款人ID（用于find_shared_bank_defaulters和calculate_borrower_risk_score）")
    tool_call_p.add_argument("--graph", "-g", default=DEFAULT_GRAPH_PATH, help="图谱文件路径")
    
    # 解析参数
    args = parser.parse_args()
    
    # 执行对应命令
    if args.command == "import-csv":
        print(f"正在导入CSV: {args.file}")
        if args.limit:
            print(f"限制行数: {args.limit}")
        
        result = import_csv(args.file, args.graph, args.limit)
        
        if "error" in result:
            print(f"错误: {result['error']}")
        else:
            print(f"\n导入完成:")
            print(f"  处理行数: {result['total_rows']}")
            print(f"  创建借款人: {result['borrowers_created']}")
            print(f"  创建银行: {result['banks_created']}")
            print(f"  创建贷款: {result['loans_created']}")
            print(f"  创建行业: {result['industries_created']}")
            print(f"  创建关系: {result['relations_created']}")
            if result['errors']:
                print(f"\n错误 ({len(result['errors'])}):")
                for err in result['errors'][:10]:
                    print(f"  - {err}")
                if len(result['errors']) > 10:
                    print(f"  ... 还有 {len(result['errors']) - 10} 个错误")
    
    elif args.command == "stats":
        result = show_stats(args.graph)
        print(json.dumps(result, indent=2))
    
    elif args.command == "clear":
        result = clear_graph(args.graph)
        print(json.dumps(result, indent=2))
    
    elif args.command == "default-rate":
        results = calculate_default_rate(args.graph, args.by)
        if results:
            print_default_rate(results, args.by)
        else:
            print("未找到数据或图谱为空。")
    
    elif args.command == "exposure":
        if not args.bank and not args.industry:
            print("错误: 请指定 --bank 或 --industry")
            return
        result = calculate_exposure(args.graph, args.bank, args.industry)
        print_exposure(result)
    
    elif args.command == "related-risk":
        result = find_related_risk(args.graph, args.borrower)
        print_related_risk(result)
    
    elif args.command == "concentration":
        result = calculate_concentration(args.graph, args.by, args.top)
        print_concentration(result)
    
    elif args.command == "risk-summary":
        result = risk_summary(args.graph, args.by)
        print_risk_summary(result)
    
    elif args.command == "bank-risk":
        result = bank_risk(args.graph, args.bank)
        print_bank_risk(result)
    
    elif args.command == "industry-risk":
        result = industry_risk(args.graph, args.naics)
        print_industry_risk(result)
    
    elif args.command == "borrower-links":
        if not args.name and not args.borrower_id:
            print("错误: 请提供 --name 或 --id")
            return
        result = borrower_links(args.graph, name=args.name, borrower_id=args.borrower_id)
        print_borrower_links(result)
    
    elif args.command == "graph-view":
        result = graph_view(args.entity_id, args.depth, args.graph)
        print_graph_view(result)
    
    elif args.command == "graph-path":
        result = find_paths(args.from_id, args.to_id, args.graph)
        print_path_result(result)
    
    elif args.command == "graph-stats":
        result = graph_statistics(args.graph)
        print_graph_stats(result)
    
    elif args.command == "graph-export":
        result = graph_export(args.graph, args.output, args.format)
        if "error" in result:
            print(f"错误: {result['error']}")
        else:
            if result["format"] == "csv":
                print(f"导出完成:")
                print(f"  实体文件: {result['entities_file']} ({result['entity_count']} 个实体)")
                print(f"  关系文件: {result['relations_file']} ({result['relation_count']} 个关系)")
            else:
                print(f"导出完成: {result['output']}")
                print(f"  实体数: {result['entity_count']}")
                print(f"  关系数: {result['relation_count']}")
    
    elif args.command == "graph-subgraph":
        result = extract_subgraph(args.center, args.radius, args.graph)
        print_subgraph(result)
    
    # ========== GraphRAG 智能风控分析命令处理 ==========
    
    elif args.command == "graphrag-extract":
        # GraphRAG子图提取
        result = extract_ego_graph(args.borrower_id, args.depth, args.graph)
        if "error" in result:
            print(f"错误: {result['error']}")
        else:
            if args.format == "json":
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                print(generate_risk_prompt(result, "text"))
    
    elif args.command == "risk-report":
        # 生成风险解释报告
        report = generate_risk_report(args.borrower_id, args.graph)
        print(report)
    
    elif args.command == "tool-call":
        # 工具调用接口
        result = None
        
        if args.tool == "get_industry_default_rate":
            if not args.naics:
                print("错误: 缺少参数 --naics")
                return
            result = get_industry_default_rate(args.naics, args.graph)
        
        elif args.tool == "get_bank_risk_profile":
            if not args.bank:
                print("错误: 缺少参数 --bank")
                return
            result = get_bank_risk_profile(args.bank, args.graph)
        
        elif args.tool == "find_shared_bank_defaulters":
            if not args.borrower:
                print("错误: 缺少参数 --borrower")
                return
            result = find_shared_bank_defaulters(args.borrower, args.graph)
        
        elif args.tool == "calculate_borrower_risk_score":
            if not args.borrower:
                print("错误: 缺少参数 --borrower")
                return
            result = calculate_borrower_risk_score(args.borrower, args.graph)
        
        print_tool_result(result)


# 程序入口
if __name__ == "__main__":
    main()