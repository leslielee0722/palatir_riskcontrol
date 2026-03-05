#!/usr/bin/env python3
"""
DeepSeek-R1 风险分析脚本

本脚本结合GraphRAG子图提取和DeepSeek-R1大模型，
实现智能化的企业贷款风险分析。

使用方法:
    python deepseek_risk_analyzer.py --id borr_xxx --graph memory/ontology/graph.jsonl
    
环境变量:
    DEEPSEEK_API_KEY: DeepSeek API密钥（也可通过--api-key参数传入）
"""

# ==================== 标准库导入 ====================
import argparse          # 命令行参数解析
import json              # JSON数据处理
import os                # 操作系统接口
import ssl                # SSL证书处理
import urllib.request    # HTTP请求（标准库）
import urllib.error      # HTTP错误处理
from typing import Optional  # 类型提示

# 导入GraphRAG检索模块
from graph_retriever import extract_ego_graph, generate_risk_prompt


# ==================== 配置常量 ====================
# DeepSeek API配置（使用软编码，支持环境变量覆盖）
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "sk-f5bf847abe574b088b0be86d152368c5")
DEEPSEEK_API_URL = os.environ.get("DEEPSEEK_API_URL", "https://api.deepseek.com/v1/chat/completions")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-reasoner")


# ==================== DeepSeek API调用函数 ====================
def call_deepseek_api(prompt: str, api_key: str, model: str = DEEPSEEK_MODEL) -> dict:
    """
    调用DeepSeek-R1 API进行风险分析
    
    参数:
        prompt: 风控上下文提示词
        api_key: DeepSeek API密钥
        model: 使用的模型名称
        
    返回:
        包含分析结果的字典
    """
    # 构建请求头
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}"
    }
    
    # 构建请求体
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": """你是一位专业的金融风控分析师，擅长基于知识图谱数据进行风险评估。

你的任务是分析借款人的风险状况，并给出专业的风险评估报告。

分析时请重点关注：
1. 借款人自身的财务状况和还款能力
2. 历史违约记录及其影响
3. 关联银行的风险传导可能性
4. 所属行业的宏观经济风险
5. 同银行借款人的违约传染风险

请用中文输出结构化的风险分析报告，包含：
- 风险等级评估（低/中/高/极高）
- 关键风险因素分析
- 风险传导路径识别
- 风险预警建议"""
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "stream": False
    }
    
    try:
        # 创建请求对象
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(
            DEEPSEEK_API_URL,
            data=data,
            headers=headers,
            method='POST'
        )
        
        # 创建SSL上下文（解决证书验证问题）
        ssl_context = ssl.create_default_context()
        ssl_context.check_hostname = False
        ssl_context.verify_mode = ssl.CERT_NONE
        
        # 发送请求并获取响应
        with urllib.request.urlopen(req, timeout=120, context=ssl_context) as response:
            result = json.loads(response.read().decode('utf-8'))
        
        return {
            "success": True,
            "content": result.get("choices", [{}])[0].get("message", {}).get("content", ""),
            "reasoning_content": result.get("choices", [{}])[0].get("message", {}).get("reasoning_content", ""),
            "usage": result.get("usage", {}),
            "model": model
        }
        
    except urllib.error.URLError as e:
        return {
            "success": False,
            "error": f"网络请求失败: {str(e)}"
        }
    except urllib.error.HTTPError as e:
        # 尝试读取错误响应内容
        try:
            error_body = e.read().decode('utf-8')
            error_info = json.loads(error_body)
            error_msg = error_info.get("error", {}).get("message", str(e))
        except:
            error_msg = str(e)
        return {
            "success": False,
            "error": f"API请求失败 (HTTP {e.code}): {error_msg}"
        }
    except json.JSONDecodeError:
        return {
            "success": False,
            "error": "API响应解析失败"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"未知错误: {str(e)}"
        }


def analyze_borrower_risk(borrower_id: str, graph_path: str, api_key: str, 
                          depth: int = 2, output_format: str = "text") -> dict:
    """
    分析借款人风险的完整流程
    
    参数:
        borrower_id: 借款人ID
        graph_path: 图谱文件路径
        api_key: DeepSeek API密钥
        depth: 子图提取深度
        output_format: 输出格式
        
    返回:
        包含完整分析结果的字典
    """
    # 第一步：提取Ego-Graph子图
    print(f"正在提取借款人 {borrower_id} 的风险上下文...")
    ego_graph = extract_ego_graph(borrower_id, depth, graph_path)
    
    if "error" in ego_graph:
        return {
            "success": False,
            "error": ego_graph["error"],
            "stage": "graph_extraction"
        }
    
    # 第二步：生成风控Prompt
    print("正在生成风控分析上下文...")
    risk_prompt = generate_risk_prompt(ego_graph, "text")
    
    # 第三步：调用DeepSeek API
    print("正在调用DeepSeek-R1进行风险分析...")
    api_result = call_deepseek_api(risk_prompt, api_key)
    
    if not api_result.get("success"):
        return {
            "success": False,
            "error": api_result.get("error"),
            "stage": "api_call",
            "ego_graph": ego_graph,
            "prompt": risk_prompt
        }
    
    # 返回完整结果
    return {
        "success": True,
        "borrower_id": borrower_id,
        "borrower_name": ego_graph["center"]["name"],
        "risk_indicators": ego_graph["risk_indicators"],
        "analysis": api_result.get("content", ""),
        "reasoning": api_result.get("reasoning_content", ""),
        "usage": api_result.get("usage", {}),
        "model": api_result.get("model", ""),
        "ego_graph": ego_graph if output_format == "json" else None
    }


def print_analysis_result(result: dict):
    """
    打印分析结果
    
    参数:
        result: 分析结果字典
    """
    if not result.get("success"):
        print(f"\n❌ 分析失败: {result.get('error')}")
        print(f"   失败阶段: {result.get('stage', 'unknown')}")
        return
    
    print("\n" + "=" * 70)
    print("【DeepSeek-R1 风险分析报告】")
    print("=" * 70)
    
    # 借款人基本信息
    print(f"\n借款人: {result['borrower_name']}")
    print(f"借款人ID: {result['borrower_id']}")
    
    # 风险指标摘要
    ri = result.get("risk_indicators", {})
    if ri:
        print("\n--- 风险指标摘要 ---")
        print(f"总风险敞口: ${ri.get('total_exposure', 0):,.0f}")
        print(f"贷款笔数: {ri.get('loan_count', 0)}")
        print(f"个人违约率: {ri.get('personal_default_rate', 0):.2f}%")
        print(f"同行违约率: {ri.get('peer_default_rate', 0)}%")
    
    # AI分析结果
    print("\n" + "-" * 70)
    print("【AI风险分析】")
    print("-" * 70)
    print(result.get("analysis", "无分析结果"))
    
    # 推理过程（如果有）
    reasoning = result.get("reasoning")
    if reasoning:
        print("\n" + "-" * 70)
        print("【推理过程】")
        print("-" * 70)
        print(reasoning)
    
    # API使用情况
    usage = result.get("usage", {})
    if usage:
        print("\n" + "-" * 70)
        print("【API使用统计】")
        print("-" * 70)
        print(f"模型: {result.get('model', 'unknown')}")
        print(f"输入tokens: {usage.get('prompt_tokens', 0)}")
        print(f"输出tokens: {usage.get('completion_tokens', 0)}")
        print(f"总tokens: {usage.get('total_tokens', 0)}")
    
    print("\n" + "=" * 70)


# ==================== 主函数 ====================
def main():
    """
    主函数：解析命令行参数并执行风险分析
    """
    parser = argparse.ArgumentParser(
        description="DeepSeek-R1 风险分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
    # 使用环境变量中的API Key
    python deepseek_risk_analyzer.py --id borr_76e84d63 --graph memory/ontology/graph.jsonl
    
    # 通过参数传入API Key
    python deepseek_risk_analyzer.py --id borr_76e84d63 --api-key "your-api-key" --graph memory/ontology/graph.jsonl
    
    # 输出JSON格式
    python deepseek_risk_analyzer.py --id borr_76e84d63 --format json --graph memory/ontology/graph.jsonl
        """
    )
    
    # 必需参数
    parser.add_argument("--id", "-i", required=True, dest="borrower_id", 
                        help="借款人ID")
    
    # 可选参数
    parser.add_argument("--graph", "-g", default="memory/ontology/graph.jsonl",
                        help="图谱文件路径（默认: memory/ontology/graph.jsonl）")
    parser.add_argument("--api-key", "-k", default=None,
                        help="DeepSeek API密钥（如未提供，将从环境变量DEEPSEEK_API_KEY读取）")
    parser.add_argument("--depth", "-d", type=int, default=2,
                        help="子图提取深度（默认: 2）")
    parser.add_argument("--format", "-f", choices=["text", "json"], default="text",
                        help="输出格式（默认: text）")
    parser.add_argument("--model", "-m", default=DEEPSEEK_MODEL,
                        help=f"DeepSeek模型名称（默认: {DEEPSEEK_MODEL}）")
    
    args = parser.parse_args()
    
    # 获取API Key（优先级：命令行参数 > 环境变量 > 默认值）
    api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY") or DEEPSEEK_API_KEY
    
    if not api_key:
        print("错误: 未提供API密钥")
        print("请通过以下方式之一提供API密钥:")
        print("  1. 使用 --api-key 参数")
        print("  2. 设置环境变量 DEEPSEEK_API_KEY")
        return
    
    # 执行风险分析
    result = analyze_borrower_risk(
        borrower_id=args.borrower_id,
        graph_path=args.graph,
        api_key=api_key,
        depth=args.depth,
        output_format=args.format
    )
    
    # 输出结果
    if args.format == "json":
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_analysis_result(result)


# 程序入口
if __name__ == "__main__":
    main()
