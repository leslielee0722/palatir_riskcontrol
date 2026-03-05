#!/usr/bin/env python3
"""
GraphRAG 检索模块

本模块提供基于知识图谱的检索增强生成（GraphRAG）功能，
用于提取借款人的局部网络环境（Ego-Graph）并生成LLM可理解的风控上下文。

核心功能:
- extract_ego_graph: 提取借款人的N阶邻居子图
- generate_risk_prompt: 将子图转化为LLM可理解的Prompt
- 风控工具函数: 行业违约率、银行风险画像、风险评分等
"""

# ==================== 标准库导入 ====================
import json
from collections import defaultdict
from typing import Dict, List, Tuple, Any

# ==================== 图谱加载函数 ====================
def load_graph(graph_path: str) -> Tuple[Dict, List]:
    """
    从JSONL文件加载图谱数据
    
    参数:
        graph_path: 图谱文件路径
        
    返回:
        (entities, relations) 元组
        - entities: 实体ID到实体数据的映射字典
        - relations: 关系列表
        
    说明:
        图谱文件采用操作日志格式（每行一个操作）
        支持的操作类型:
        - create: 创建实体
        - relate: 创建关系
    """
    entities = {}
    relations = []
    
    try:
        with open(graph_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                    
                record = json.loads(line)
                op = record.get("op")
                
                # 处理实体创建操作
                if op == "create":
                    entity = record.get("entity", {})
                    entity_id = entity.get("id")
                    if entity_id:
                        # 添加type字段到顶层以便于查询
                        entity_record = {
                            "id": entity_id,
                            "type": entity.get("type"),
                            "properties": entity.get("properties", {}),
                            "created": entity.get("created"),
                            "updated": entity.get("updated")
                        }
                        entities[entity_id] = entity_record
                
                # 处理关系创建操作
                elif op == "relate":
                    rel_record = {
                        "from": record.get("from"),
                        "to": record.get("to"),
                        "rel": record.get("rel"),
                        "properties": record.get("properties", {})
                    }
                    relations.append(rel_record)
                    
    except FileNotFoundError:
        pass  # 文件不存在时返回空数据
        
    return entities, relations


# ==================== GraphRAG核心函数 ====================
def extract_ego_graph(borrower_id: str, depth: int, graph_path: str) -> dict:
    """
    提取借款人的局部网络环境（Ego-Graph）
    
    GraphRAG核心函数：从知识图谱中提取指定借款人周围N度内的所有关联实体，
    用于构建LLM可理解的风控上下文。
    
    参数:
        borrower_id: 借款人实体ID
        depth: 提取深度（1或2阶邻居）
        graph_path: 图谱文件路径
        
    返回:
        包含以下字段的字典:
        - center: 中心借款人信息
        - loans: 关联贷款列表
        - banks: 关联银行列表
        - industry: 所属行业信息
        - peer_borrowers: 同银行其他借款人（2阶邻居）
        - risk_indicators: 风险指标汇总
        - relations: 关系列表
        
    说明:
        1阶邻居：直接关联的贷款、银行、行业
        2阶邻居：同银行的其他借款人及其违约状态
    """
    # 加载图谱数据
    entities, relations = load_graph(graph_path)
    
    # 检查借款人是否存在
    borrower = entities.get(borrower_id)
    if not borrower or borrower.get("type") != "Borrower":
        return {"error": f"借款人不存在: {borrower_id}"}
    
    # 初始化结果结构
    result = {
        "center": {
            "id": borrower_id,
            "name": borrower["properties"].get("name", "N/A"),
            "city": borrower["properties"].get("city", "N/A"),
            "state": borrower["properties"].get("state", "N/A"),
            "business_type": borrower["properties"].get("business_type", "N/A")
        },
        "loans": [],
        "banks": [],
        "industry": None,
        "peer_borrowers": [],
        "risk_indicators": {},
        "relations": []
    }
    
    # 构建关系索引：从实体ID到关系列表的映射
    outgoing = defaultdict(list)  # 从该实体出发的关系
    incoming = defaultdict(list)  # 指向该实体的关系
    
    for rel in relations:
        from_id = rel.get("from")
        to_id = rel.get("to")
        
        if from_id:
            outgoing[from_id].append(rel)
        if to_id:
            incoming[to_id].append(rel)
    
    # ========== 1阶邻居提取 ==========
    
    # 提取借款人的贷款（has_loan关系）
    for rel in outgoing.get(borrower_id, []):
        if rel["rel"] == "has_loan":
            loan_id = rel["to"]
            loan = entities.get(loan_id, {})
            if loan:
                loan_info = {
                    "id": loan_id,
                    "loan_id": loan["properties"].get("loan_id", "N/A"),
                    "gross_approval": loan["properties"].get("gross_approval", 0),
                    "sba_guaranteed": loan["properties"].get("sba_guaranteed", 0),
                    "approval_date": loan["properties"].get("approval_date", "N/A"),
                    "term_months": loan["properties"].get("term_months", 0),
                    "interest_rate": loan["properties"].get("interest_rate", 0),
                    "status": loan["properties"].get("status", "N/A"),
                    "charge_off_amount": loan["properties"].get("charge_off_amount", 0),
                    "jobs_supported": loan["properties"].get("jobs_supported", 0)
                }
                result["loans"].append(loan_info)
                result["relations"].append({
                    "from": borrower_id,
                    "type": "has_loan",
                    "to": loan_id
                })
    
    # 提取借款银行（borrows_from关系）
    bank_ids = []
    for rel in outgoing.get(borrower_id, []):
        if rel["rel"] == "borrows_from":
            bank_id = rel["to"]
            bank_ids.append(bank_id)
            bank = entities.get(bank_id, {})
            if bank:
                bank_info = {
                    "id": bank_id,
                    "name": bank["properties"].get("name", "N/A"),
                    "city": bank["properties"].get("city", "N/A"),
                    "state": bank["properties"].get("state", "N/A"),
                    "fdic_number": bank["properties"].get("fdic_number", "N/A"),
                    "ncua_number": bank["properties"].get("ncua_number", "N/A")
                }
                result["banks"].append(bank_info)
                result["relations"].append({
                    "from": borrower_id,
                    "type": "borrows_from",
                    "to": bank_id
                })
    
    # 提取所属行业（operates_in关系）
    for rel in outgoing.get(borrower_id, []):
        if rel["rel"] == "operates_in":
            industry_id = rel["to"]
            industry = entities.get(industry_id, {})
            if industry:
                result["industry"] = {
                    "id": industry_id,
                    "naics_code": industry["properties"].get("naics_code", "N/A"),
                    "description": industry["properties"].get("description", "N/A")
                }
                result["relations"].append({
                    "from": borrower_id,
                    "type": "operates_in",
                    "to": industry_id
                })
    
    # ========== 2阶邻居提取（仅当depth >= 2时） ==========
    
    if depth >= 2:
        # 提取同银行的其他借款人
        for bank_id in bank_ids:
            # 查找从该银行借款的其他借款人
            for rel in incoming.get(bank_id, []):
                if rel["rel"] == "borrows_from":
                    peer_id = rel["from"]
                    if peer_id != borrower_id:  # 排除当前借款人
                        peer = entities.get(peer_id, {})
                        if peer and peer.get("type") == "Borrower":
                            # 获取该借款人的贷款状态
                            peer_loans = []
                            peer_charge_offs = 0
                            for loan_rel in outgoing.get(peer_id, []):
                                if loan_rel["rel"] == "has_loan":
                                    peer_loan = entities.get(loan_rel["to"], {})
                                    if peer_loan:
                                        peer_loans.append(peer_loan["properties"].get("status", "N/A"))
                                        if peer_loan["properties"].get("status") == "CHGOFF":
                                            peer_charge_offs += 1
                            
                            peer_info = {
                                "id": peer_id,
                                "name": peer["properties"].get("name", "N/A"),
                                "city": peer["properties"].get("city", "N/A"),
                                "state": peer["properties"].get("state", "N/A"),
                                "loan_count": len(peer_loans),
                                "charge_off_count": peer_charge_offs,
                                "has_default": peer_charge_offs > 0
                            }
                            result["peer_borrowers"].append(peer_info)
    
    # ========== 计算风险指标 ==========
    
    # 计算总风险敞口
    total_exposure = sum(loan.get("gross_approval", 0) for loan in result["loans"])
    total_sba_guaranteed = sum(loan.get("sba_guaranteed", 0) for loan in result["loans"])
    
    # 计算违约情况
    charge_off_loans = [l for l in result["loans"] if l.get("status") == "CHGOFF"]
    total_charge_off = sum(l.get("charge_off_amount", 0) for l in charge_off_loans)
    
    # 计算同银行借款人违约率
    peer_default_count = sum(1 for p in result["peer_borrowers"] if p.get("has_default"))
    peer_default_rate = (peer_default_count / len(result["peer_borrowers"]) * 100) if result["peer_borrowers"] else 0
    
    result["risk_indicators"] = {
        "total_exposure": total_exposure,
        "total_sba_guaranteed": total_sba_guaranteed,
        "loan_count": len(result["loans"]),
        "charge_off_count": len(charge_off_loans),
        "total_charge_off": total_charge_off,
        "personal_default_rate": (len(charge_off_loans) / len(result["loans"]) * 100) if result["loans"] else 0,
        "peer_borrower_count": len(result["peer_borrowers"]),
        "peer_default_count": peer_default_count,
        "peer_default_rate": round(peer_default_rate, 2)
    }
    
    return result


def generate_risk_prompt(ego_graph: dict, output_format: str = "text") -> str:
    """
    将Ego-Graph转化为适合LLM理解的风控上下文Prompt
    
    参数:
        ego_graph: extract_ego_graph()返回的子图数据
        output_format: 输出格式，"text"或"json"
        
    返回:
        格式化的风控上下文文本或JSON字符串
        
    说明:
        生成的Prompt包含:
        1. 借款人基本信息
        2. 贷款详情
        3. 关联银行信息
        4. 行业背景
        5. 同银行借款人违约情况
        6. 风险指标汇总
    """
    if "error" in ego_graph:
        return f"错误: {ego_graph['error']}"
    
    if output_format == "json":
        return json.dumps(ego_graph, indent=2, ensure_ascii=False)
    
    # 构建文本格式的Prompt
    lines = []
    
    # 标题
    center = ego_graph["center"]
    lines.append("=" * 60)
    lines.append("【风控分析上下文 - 借款人风险画像】")
    lines.append("=" * 60)
    
    # 1. 借款人基本信息
    lines.append("\n## 一、借款人基本信息")
    lines.append(f"- 企业名称: {center['name']}")
    lines.append(f"- 所在城市: {center['city']}, {center['state']}")
    lines.append(f"- 企业类型: {center['business_type']}")
    lines.append(f"- 实体ID: {center['id']}")
    
    # 2. 贷款详情
    lines.append("\n## 二、贷款详情")
    loans = ego_graph["loans"]
    if loans:
        for i, loan in enumerate(loans, 1):
            status_desc = "已还清" if loan["status"] == "PIF" else ("已核销" if loan["status"] == "CHGOFF" else "当前有效")
            lines.append(f"\n### 贷款 {i}:")
            lines.append(f"- 贷款金额: ${loan['gross_approval']:,.0f}")
            lines.append(f"- SBA担保: ${loan['sba_guaranteed']:,.0f}")
            lines.append(f"- 批准日期: {loan['approval_date']}")
            lines.append(f"- 贷款期限: {loan['term_months']} 个月")
            lines.append(f"- 利率: {loan['interest_rate']}%")
            lines.append(f"- 贷款状态: {status_desc} ({loan['status']})")
            if loan["charge_off_amount"] > 0:
                lines.append(f"- 核销金额: ${loan['charge_off_amount']:,.0f}")
            lines.append(f"- 支持就业: {loan['jobs_supported']} 人")
    else:
        lines.append("暂无贷款记录")
    
    # 3. 关联银行信息
    lines.append("\n## 三、关联银行")
    banks = ego_graph["banks"]
    if banks:
        for bank in banks:
            lines.append(f"\n### {bank['name']}")
            lines.append(f"- 所在地: {bank['city']}, {bank['state']}")
            if bank["fdic_number"] != "N/A":
                lines.append(f"- FDIC编号: {bank['fdic_number']}")
            if bank["ncua_number"] != "N/A":
                lines.append(f"- NCUA编号: {bank['ncua_number']}")
    else:
        lines.append("暂无关联银行信息")
    
    # 4. 行业背景
    lines.append("\n## 四、行业背景")
    industry = ego_graph["industry"]
    if industry:
        lines.append(f"- NAICS代码: {industry['naics_code']}")
        lines.append(f"- 行业描述: {industry['description']}")
    else:
        lines.append("暂无行业信息")
    
    # 5. 同银行借款人违约情况（关键风险传导指标）
    lines.append("\n## 五、同银行借款人风险传导分析")
    peers = ego_graph["peer_borrowers"]
    if peers:
        risk_indicators = ego_graph["risk_indicators"]
        lines.append(f"- 同银行借款人总数: {risk_indicators['peer_borrower_count']}")
        lines.append(f"- 违约借款人数: {risk_indicators['peer_default_count']}")
        lines.append(f"- 同行违约率: {risk_indicators['peer_default_rate']}%")
        
        # 列出违约的借款人
        default_peers = [p for p in peers if p.get("has_default")]
        if default_peers:
            lines.append("\n### 已违约的同银行借款人:")
            for peer in default_peers[:5]:  # 最多显示5个
                lines.append(f"- {peer['name']} ({peer['city']}, {peer['state']}) - {peer['charge_off_count']}笔核销")
    else:
        lines.append("暂无同银行借款人数据")
    
    # 6. 风险指标汇总
    lines.append("\n## 六、风险指标汇总")
    ri = ego_graph["risk_indicators"]
    lines.append(f"- 总风险敞口: ${ri['total_exposure']:,.0f}")
    lines.append(f"- SBA担保总额: ${ri['total_sba_guaranteed']:,.0f}")
    lines.append(f"- 贷款笔数: {ri['loan_count']}")
    lines.append(f"- 已核销笔数: {ri['charge_off_count']}")
    lines.append(f"- 个人违约率: {ri['personal_default_rate']:.2f}%")
    lines.append(f"- 同行违约率: {ri['peer_default_rate']}%")
    
    # 7. 风险评估提示
    lines.append("\n## 七、风险评估提示")
    lines.append("请基于以上信息，分析该借款人的违约风险，并给出风险评估结论。")
    lines.append("重点关注:")
    lines.append("1. 借款人自身的贷款状态和历史违约情况")
    lines.append("2. 关联银行的风险传导可能性")
    lines.append("3. 行业背景对还款能力的影响")
    lines.append("4. 同银行借款人违约率的传染风险")
    
    lines.append("\n" + "=" * 60)
    
    return "\n".join(lines)


# ==================== 风控工具函数 ====================
def get_industry_default_rate(naics_code: str, graph_path: str) -> dict:
    """
    获取指定行业的违约率
    
    风控工具函数：供LLM调用，获取行业的风险画像
    
    参数:
        naics_code: NAICS行业代码
        graph_path: 图谱文件路径
        
    返回:
        包含行业风险指标的字典
    """
    entities, relations = load_graph(graph_path)
    
    # 查找行业实体
    industry_id = f"ind_{naics_code}"
    industry = entities.get(industry_id)
    
    if not industry:
        return {"error": f"行业不存在: {naics_code}"}
    
    # 查找该行业的所有借款人
    borrower_ids = []
    for rel in relations:
        if rel["rel"] == "operates_in" and rel["to"] == industry_id:
            borrower_ids.append(rel["from"])
    
    # 统计贷款和违约情况
    total_loans = 0
    total_amount = 0
    charge_off_loans = 0
    charge_off_amount = 0
    
    for borrower_id in borrower_ids:
        for rel in relations:
            if rel["rel"] == "has_loan" and rel["from"] == borrower_id:
                loan = entities.get(rel["to"], {})
                props = loan.get("properties", {})
                total_loans += 1
                total_amount += props.get("gross_approval", 0)
                if props.get("status") == "CHGOFF":
                    charge_off_loans += 1
                    charge_off_amount += props.get("charge_off_amount", 0)
    
    default_rate = (charge_off_loans / total_loans * 100) if total_loans > 0 else 0
    
    return {
        "naics_code": naics_code,
        "description": industry["properties"].get("description", "N/A"),
        "borrower_count": len(borrower_ids),
        "total_loans": total_loans,
        "total_amount": total_amount,
        "charge_off_loans": charge_off_loans,
        "charge_off_amount": charge_off_amount,
        "default_rate": round(default_rate, 2)
    }


def get_bank_risk_profile(bank_name: str, graph_path: str) -> dict:
    """
    获取银行的风险画像
    
    风控工具函数：供LLM调用，获取银行的风险指标
    
    参数:
        bank_name: 银行名称（支持部分匹配）
        graph_path: 图谱文件路径
        
    返回:
        包含银行风险指标的字典
    """
    entities, relations = load_graph(graph_path)
    
    # 查找银行实体（支持部分匹配）
    bank = None
    bank_id = None
    for eid, entity in entities.items():
        if entity.get("type") == "Bank":
            if bank_name.lower() in entity["properties"].get("name", "").lower():
                bank = entity
                bank_id = eid
                break
    
    if not bank:
        return {"error": f"银行不存在: {bank_name}"}
    
    # 查找该银行的所有借款人
    borrower_ids = []
    for rel in relations:
        if rel["rel"] == "borrows_from" and rel["to"] == bank_id:
            borrower_ids.append(rel["from"])
    
    # 统计贷款和违约情况
    total_loans = 0
    total_amount = 0
    sba_guaranteed = 0
    charge_off_loans = 0
    charge_off_amount = 0
    current_loans = 0
    
    for borrower_id in borrower_ids:
        for rel in relations:
            if rel["rel"] == "has_loan" and rel["from"] == borrower_id:
                loan = entities.get(rel["to"], {})
                props = loan.get("properties", {})
                total_loans += 1
                total_amount += props.get("gross_approval", 0)
                sba_guaranteed += props.get("sba_guaranteed", 0)
                
                status = props.get("status", "")
                if status == "CHGOFF":
                    charge_off_loans += 1
                    charge_off_amount += props.get("charge_off_amount", 0)
                elif status == "CURRENT":
                    current_loans += 1
    
    default_rate = (charge_off_loans / total_loans * 100) if total_loans > 0 else 0
    
    return {
        "bank_id": bank_id,
        "bank_name": bank["properties"].get("name", "N/A"),
        "city": bank["properties"].get("city", "N/A"),
        "state": bank["properties"].get("state", "N/A"),
        "borrower_count": len(borrower_ids),
        "total_loans": total_loans,
        "total_amount": total_amount,
        "sba_guaranteed": sba_guaranteed,
        "charge_off_loans": charge_off_loans,
        "charge_off_amount": charge_off_amount,
        "current_loans": current_loans,
        "default_rate": round(default_rate, 2)
    }


def find_shared_bank_defaulters(borrower_id: str, graph_path: str) -> dict:
    """
    查找同银行的违约借款人
    
    风控工具函数：供LLM调用，识别风险传导源
    
    参数:
        borrower_id: 借款人ID
        graph_path: 图谱文件路径
        
    返回:
        包含同银行违约借款人列表的字典
    """
    entities, relations = load_graph(graph_path)
    
    borrower = entities.get(borrower_id)
    if not borrower:
        return {"error": f"借款人不存在: {borrower_id}"}
    
    # 查找借款人的银行
    bank_ids = []
    for rel in relations:
        if rel["rel"] == "borrows_from" and rel["from"] == borrower_id:
            bank_ids.append(rel["to"])
    
    if not bank_ids:
        return {"error": "该借款人没有关联银行", "defaulters": []}
    
    # 查找同银行的违约借款人
    defaulters = []
    for bank_id in bank_ids:
        bank = entities.get(bank_id, {})
        bank_name = bank.get("properties", {}).get("name", "N/A")
        
        for rel in relations:
            if rel["rel"] == "borrows_from" and rel["to"] == bank_id:
                peer_id = rel["from"]
                if peer_id != borrower_id:
                    peer = entities.get(peer_id, {})
                    if peer and peer.get("type") == "Borrower":
                        # 检查是否有违约贷款
                        has_default = False
                        charge_off_amount = 0
                        for loan_rel in relations:
                            if loan_rel["rel"] == "has_loan" and loan_rel["from"] == peer_id:
                                loan = entities.get(loan_rel["to"], {})
                                if loan.get("properties", {}).get("status") == "CHGOFF":
                                    has_default = True
                                    charge_off_amount += loan.get("properties", {}).get("charge_off_amount", 0)
                        
                        if has_default:
                            defaulters.append({
                                "id": peer_id,
                                "name": peer["properties"].get("name", "N/A"),
                                "city": peer["properties"].get("city", "N/A"),
                                "state": peer["properties"].get("state", "N/A"),
                                "bank": bank_name,
                                "charge_off_amount": charge_off_amount
                            })
    
    return {
        "borrower_id": borrower_id,
        "borrower_name": borrower["properties"].get("name", "N/A"),
        "shared_banks": [entities.get(bid, {}).get("properties", {}).get("name", "N/A") for bid in bank_ids],
        "defaulter_count": len(defaulters),
        "defaulters": defaulters
    }


def calculate_borrower_risk_score(borrower_id: str, graph_path: str) -> dict:
    """
    计算借款人的综合风险分数
    
    风控工具函数：供LLM调用，获取量化的风险评估
    
    参数:
        borrower_id: 借款人ID
        graph_path: 图谱文件路径
        
    返回:
        包含风险分数和评分依据的字典
        
    评分模型:
        - 个人违约历史 (权重40%): 是否有核销记录
        - 同行违约率 (权重30%): 同银行借款人的违约率
        - 行业风险 (权重20%): 所属行业的违约率
        - 贷款特征 (权重10%): 贷款金额、期限等
    """
    entities, relations = load_graph(graph_path)
    
    borrower = entities.get(borrower_id)
    if not borrower or borrower.get("type") != "Borrower":
        return {"error": f"借款人不存在: {borrower_id}"}
    
    # 获取Ego-Graph数据
    ego = extract_ego_graph(borrower_id, 2, graph_path)
    if "error" in ego:
        return ego
    
    # 初始化评分
    score = 0
    max_score = 100
    factors = {}
    
    # 1. 个人违约历史 (权重40分)
    personal_default_rate = ego["risk_indicators"]["personal_default_rate"]
    if personal_default_rate == 0:
        personal_score = 40  # 无违约记录，满分
    elif personal_default_rate < 50:
        personal_score = 20  # 部分违约，中等风险
    else:
        personal_score = 0   # 高违约率，高风险
    score += personal_score
    factors["personal_history"] = {
        "score": personal_score,
        "max_score": 40,
        "default_rate": personal_default_rate,
        "description": "无违约记录" if personal_default_rate == 0 else f"违约率{personal_default_rate:.1f}%"
    }
    
    # 2. 同行违约率 (权重30分)
    peer_default_rate = ego["risk_indicators"]["peer_default_rate"]
    if peer_default_rate == 0:
        peer_score = 30
    elif peer_default_rate < 10:
        peer_score = 20
    elif peer_default_rate < 30:
        peer_score = 10
    else:
        peer_score = 0
    score += peer_score
    factors["peer_risk"] = {
        "score": peer_score,
        "max_score": 30,
        "peer_default_rate": peer_default_rate,
        "description": f"同银行借款人违约率{peer_default_rate}%"
    }
    
    # 3. 行业风险 (权重20分)
    industry_score = 10  # 默认中等分数
    if ego["industry"]:
        industry_data = get_industry_default_rate(ego["industry"]["naics_code"], graph_path)
        if "error" not in industry_data:
            industry_default_rate = industry_data["default_rate"]
            if industry_default_rate < 5:
                industry_score = 20
            elif industry_default_rate < 15:
                industry_score = 10
            else:
                industry_score = 5
    score += industry_score
    factors["industry_risk"] = {
        "score": industry_score,
        "max_score": 20,
        "description": "行业违约风险评分"
    }
    
    # 4. 贷款特征 (权重10分)
    loan_score = 10  # 默认满分
    for loan in ego["loans"]:
        # 短期贷款风险较高
        if loan["term_months"] < 36:
            loan_score = min(loan_score, 5)
        # 大额贷款风险较高
        if loan["gross_approval"] > 1000000:
            loan_score = min(loan_score, 5)
    score += loan_score
    factors["loan_features"] = {
        "score": loan_score,
        "max_score": 10,
        "description": "贷款期限和金额评估"
    }
    
    # 确定风险等级
    if score >= 80:
        risk_level = "低风险"
        risk_color = "绿色"
    elif score >= 60:
        risk_level = "中等风险"
        risk_color = "黄色"
    elif score >= 40:
        risk_level = "较高风险"
        risk_color = "橙色"
    else:
        risk_level = "高风险"
        risk_color = "红色"
    
    return {
        "borrower_id": borrower_id,
        "borrower_name": borrower["properties"].get("name", "N/A"),
        "risk_score": score,
        "max_score": max_score,
        "risk_level": risk_level,
        "risk_color": risk_color,
        "factors": factors,
        "summary": f"风险评分: {score}/{max_score} ({risk_level})"
    }


def generate_risk_report(borrower_id: str, graph_path: str) -> str:
    """
    生成借款人的风险解释报告
    
    参数:
        borrower_id: 借款人ID
        graph_path: 图谱文件路径
        
    返回:
        格式化的风险研判报告文本
        
    说明:
        报告包含:
        1. 借款人基本信息
        2. 风险评分结果
        3. 直接风险因素分析
        4. 关联风险传导路径
        5. 隐藏风险链条
        6. 风险预警建议
    """
    # 获取Ego-Graph
    ego = extract_ego_graph(borrower_id, 2, graph_path)
    if "error" in ego:
        return f"错误: {ego['error']}"
    
    # 获取风险评分
    score_result = calculate_borrower_risk_score(borrower_id, graph_path)
    
    # 获取同银行违约借款人
    defaulters = find_shared_bank_defaulters(borrower_id, graph_path)
    
    # 构建报告
    lines = []
    
    # 标题
    lines.append("=" * 70)
    lines.append("【风险研判报告】")
    lines.append("=" * 70)
    
    # 1. 借款人基本信息
    center = ego["center"]
    lines.append(f"\n借款人: {center['name']}")
    lines.append(f"所在地: {center['city']}, {center['state']}")
    lines.append(f"企业类型: {center['business_type']}")
    
    # 2. 风险评分结果
    lines.append("\n" + "-" * 70)
    lines.append("【一、风险评分结果】")
    lines.append("-" * 70)
    lines.append(f"\n综合风险评分: {score_result['risk_score']}/{score_result['max_score']}")
    lines.append(f"风险等级: {score_result['risk_level']} ({score_result['risk_color']})")
    
    lines.append("\n评分明细:")
    for factor_name, factor_data in score_result["factors"].items():
        lines.append(f"  - {factor_name}: {factor_data['score']}/{factor_data['max_score']}分 ({factor_data['description']})")
    
    # 3. 直接风险因素分析
    lines.append("\n" + "-" * 70)
    lines.append("【二、直接风险因素分析】")
    lines.append("-" * 70)
    
    ri = ego["risk_indicators"]
    lines.append(f"\n贷款概况:")
    lines.append(f"  - 贷款笔数: {ri['loan_count']}")
    lines.append(f"  - 总风险敞口: ${ri['total_exposure']:,.0f}")
    lines.append(f"  - SBA担保金额: ${ri['total_sba_guaranteed']:,.0f}")
    
    if ri['charge_off_count'] > 0:
        lines.append(f"\n⚠️ 违约记录:")
        lines.append(f"  - 已核销贷款: {ri['charge_off_count']}笔")
        lines.append(f"  - 核销金额: ${ri['total_charge_off']:,.0f}")
        lines.append(f"  - 个人违约率: {ri['personal_default_rate']:.2f}%")
    else:
        lines.append(f"\n✓ 无违约记录")
    
    # 4. 关联风险传导路径
    lines.append("\n" + "-" * 70)
    lines.append("【三、关联风险传导路径】")
    lines.append("-" * 70)
    
    # 银行风险
    if ego["banks"]:
        lines.append("\n关联银行风险:")
        for bank in ego["banks"]:
            bank_risk = get_bank_risk_profile(bank["name"], graph_path)
            if "error" not in bank_risk:
                lines.append(f"  - {bank['name']}: 违约率 {bank_risk['default_rate']}%, 贷款 {bank_risk['total_loans']}笔")
                if bank_risk['default_rate'] > 10:
                    lines.append(f"    ⚠️ 该银行违约率较高，存在风险传导可能")
    
    # 行业风险
    if ego["industry"]:
        lines.append("\n行业风险:")
        ind_risk = get_industry_default_rate(ego["industry"]["naics_code"], graph_path)
        if "error" not in ind_risk:
            lines.append(f"  - {ego['industry']['description']}")
            lines.append(f"  - 行业违约率: {ind_risk['default_rate']}%")
            if ind_risk['default_rate'] > 15:
                lines.append(f"  ⚠️ 该行业属于高风险行业")
    
    # 5. 隐藏风险链条
    lines.append("\n" + "-" * 70)
    lines.append("【四、隐藏风险链条】")
    lines.append("-" * 70)
    
    if defaulters["defaulter_count"] > 0:
        lines.append(f"\n⚠️ 发现 {defaulters['defaulter_count']} 位同银行违约借款人:")
        for defaulter in defaulters["defaulters"][:5]:
            lines.append(f"  - {defaulter['name']} ({defaulter['city']}, {defaulter['state']})")
            lines.append(f"    核销金额: ${defaulter['charge_off_amount']:,.0f}")
        
        if ri['peer_default_rate'] > 20:
            lines.append(f"\n  ⚠️ 同银行借款人违约率高达 {ri['peer_default_rate']}%，存在显著的传染风险")
    else:
        lines.append("\n✓ 未发现同银行违约借款人")
    
    # 6. 风险预警建议
    lines.append("\n" + "-" * 70)
    lines.append("【五、风险预警建议】")
    lines.append("-" * 70)
    
    recommendations = []
    
    if score_result['risk_score'] < 40:
        recommendations.append("【紧急】该借款人风险等级较高，建议立即进行深入调查")
    elif score_result['risk_score'] < 60:
        recommendations.append("【关注】该借款人存在一定风险，建议加强监控")
    
    if ri['charge_off_count'] > 0:
        recommendations.append("该借款人有历史违约记录，需重点关注还款能力")
    
    if ri['peer_default_rate'] > 20:
        recommendations.append("同银行借款人违约率较高，建议评估银行的放贷质量")
    
    if ego["industry"]:
        ind_risk = get_industry_default_rate(ego["industry"]["naics_code"], graph_path)
        if "error" not in ind_risk and ind_risk['default_rate'] > 15:
            recommendations.append("所属行业违约率较高，建议关注行业宏观经济形势")
    
    if recommendations:
        for i, rec in enumerate(recommendations, 1):
            lines.append(f"\n{i}. {rec}")
    else:
        lines.append("\n该借款人风险状况良好，建议保持常规监控")
    
    lines.append("\n" + "=" * 70)
    lines.append("报告生成完毕")
    lines.append("=" * 70)
    
    return "\n".join(lines)


# ==================== 模块导出 ====================
__all__ = [
    'load_graph',
    'extract_ego_graph',
    'generate_risk_prompt',
    'get_industry_default_rate',
    'get_bank_risk_profile',
    'find_shared_bank_defaulters',
    'calculate_borrower_risk_score',
    'generate_risk_report'
]
