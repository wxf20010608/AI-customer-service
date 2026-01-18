"""
意图分类器
"""
from typing import Dict, Any, List
import re
import structlog
# 使用开源模型替代OpenAI
# from langchain_openai import ChatOpenAI
from app.core.model_manager import get_llm
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import PromptTemplate

from app.agents.base_agent import BaseAgent
from app.core.config import AIConfig

logger = structlog.get_logger()


class IntentClassifier(BaseAgent):
    """意图分类智能体"""
    
    def __init__(self):
        super().__init__("IntentClassifier")
        self.intent_patterns = self._load_intent_patterns()
        self.intent_examples = self._load_intent_examples()
    
    def _setup_llm(self):
        """设置语言模型"""
        # 使用开源模型
        self.llm = get_llm()
        # config = AIConfig.get_openai_config()
        # self.llm = ChatOpenAI(
        #     model=config["model"],
        #     temperature=0.1,  # 分类任务使用较低温度
        #     max_tokens=100,   # 分类结果较短
        #     **config
        # )
    
    def _setup_tools(self):
        """设置工具"""
        # 意图分类不需要外部工具
        pass
    
    def _load_intent_patterns(self) -> Dict[str, List[str]]:
        """加载意图匹配模式"""
        return {
            "order_query": [
                r"订单.*查询",
                r"查.*订单",
                r"订单.*状态",
                r"订单.*进度",
                r"物流.*信息",
                r"快递.*查询",
                r"发货.*了吗",
                r"什么时候.*到",
                r"订单号.*\d+",
                r"我的.*订单"
            ],
            "order_cancel": [
                r"取消.*订单",
                r"退.*订单",
                r"不要.*了",
                r"退款",
                r"申请.*退货"
            ],
            "product_recommend": [
                r"推荐.*产品",
                r"产品.*推荐",
                r"什么.*好用",
                r"买.*什么",
                r"有.*什么.*推荐",
                r"适合.*的",
                r"性价比.*高",
                r"最新.*产品",
                r"热销.*商品",
                r"推荐.*商品",
                r"商品.*推荐"
            ],
            "product_info": [
                r"产品.*介绍",
                r"商品.*详情",
                r"参数.*配置",
                r"功能.*特点",
                r"使用.*方法",
                r"价格.*多少",
                r"有.*现货",
                r"库存.*情况"
            ],
            "complaint": [
                r"投诉",
                r"不满意",
                r"质量.*问题",
                r"服务.*差",
                r"态度.*不好",
                r"要.*投诉",
                r"举报"
            ],
            "technical_support": [
                r"技术.*支持",
                r"使用.*问题",
                r"怎么.*用",
                r"不会.*操作",
                r"故障",
                r"bug",
                r"错误",
                r"异常",
                r"帮助.*使用"
            ],
            "general_chat": [
                r"你好",
                r"在吗",
                r"聊天",
                r"无聊",
                r"天气",
                r"今天.*怎么样",
                r"谢谢",
                r"再见"
            ]
        }
    
    def _load_intent_examples(self) -> Dict[str, List[str]]:
        """加载意图示例"""
        return {
            "order_query": [
                "我想查询一下我的订单状态",
                "订单什么时候能到？",
                "帮我看看订单号12345的物流信息",
                "我的快递发货了吗？"
            ],
            "order_cancel": [
                "我想取消刚才下的订单",
                "可以退款吗？",
                "这个订单我不要了",
                "申请退货退款"
            ],
            "product_recommend": [
                "有什么好用的手机推荐吗？",
                "买什么笔记本电脑比较好？",
                "推荐一些性价比高的产品",
                "最近有什么新品上市？"
            ],
            "product_info": [
                "这个产品的详细参数是什么？",
                "价格多少钱？",
                "有现货吗？",
                "这个商品怎么使用？"
            ],
            "complaint": [
                "我要投诉你们的服务",
                "产品质量有问题",
                "客服态度很差",
                "对你们很不满意"
            ],
            "technical_support": [
                "这个软件怎么安装？",
                "遇到了技术问题",
                "系统出现错误",
                "不知道怎么操作"
            ],
            "general_chat": [
                "你好",
                "今天天气怎么样？",
                "谢谢你的帮助",
                "再见"
            ]
        }
    
    def _rule_based_classify(self, text: str) -> Dict[str, Any]:
        """基于规则的意图分类"""
        text_lower = text.lower()
        intent_scores = {}
        
        for intent, patterns in self.intent_patterns.items():
            score = 0
            matched_patterns = []
            
            for pattern in patterns:
                if re.search(pattern, text_lower):
                    score += 1
                    matched_patterns.append(pattern)
            
            if score > 0:
                intent_scores[intent] = {
                    "score": score,
                    "patterns": matched_patterns
                }
        
        if intent_scores:
            # 选择得分最高的意图
            best_intent = max(intent_scores.keys(), key=lambda x: intent_scores[x]["score"])
            confidence = min(intent_scores[best_intent]["score"] * 0.3, 1.0)
            
            return {
                "intent": best_intent,
                "confidence": confidence,
                "method": "rule_based",
                "matched_patterns": intent_scores[best_intent]["patterns"]
            }
        
        return {
            "intent": "general_chat",
            "confidence": 0.3,
            "method": "rule_based",
            "matched_patterns": []
        }
    
    async def _llm_classify(self, text: str) -> Dict[str, Any]:
        """基于LLM的意图分类"""
        try:
            # 构建提示模板
            system_prompt = """你是一个专业的意图分类器，负责分析用户输入并识别其意图。

可能的意图类别：
1. order_query - 订单查询：查询订单状态、物流信息、发货情况等
2. order_cancel - 订单取消：取消订单、退款、退货等
3. product_recommend - 产品推荐：寻求产品推荐、比较产品等
4. product_info - 产品信息：询问产品详情、价格、库存等
5. complaint - 投诉建议：对产品或服务的投诉、不满等
6. technical_support - 技术支持：使用问题、技术故障、操作指导等
7. general_chat - 一般聊天：问候、闲聊、感谢等

请分析用户输入，返回最可能的意图和置信度（0-1之间的数字）。

示例格式：
意图：order_query
置信度：0.9
原因：用户询问订单状态

现在请分析以下用户输入："""

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=f"用户输入：{text}")
            ]
            
            response = await self.invoke_llm(messages, temperature=0.1)
            
            # 解析LLM响应
            intent, confidence = self._parse_llm_response(response)
            
            return {
                "intent": intent,
                "confidence": confidence,
                "method": "llm_based",
                "llm_response": response
            }
            
        except Exception as e:
            logger.error("LLM意图分类失败", error=str(e))
            return {
                "intent": "general_chat",
                "confidence": 0.5,
                "method": "llm_fallback",
                "error": str(e)
            }
    
    def _parse_llm_response(self, response: str) -> tuple:
        """解析LLM响应"""
        try:
            lines = response.strip().split('\n')
            intent = "general_chat"
            confidence = 0.5
            
            for line in lines:
                if '意图：' in line or 'Intent:' in line:
                    intent = line.split('：')[-1].split(':')[-1].strip()
                elif '置信度：' in line or 'Confidence:' in line:
                    conf_str = line.split('：')[-1].split(':')[-1].strip()
                    try:
                        confidence = float(conf_str)
                    except ValueError:
                        confidence = 0.5
            
            # 验证意图是否有效
            valid_intents = list(self.intent_patterns.keys())
            if intent not in valid_intents:
                intent = "general_chat"
            
            # 确保置信度在有效范围内
            confidence = max(0.0, min(1.0, confidence))
            
            return intent, confidence
            
        except Exception as e:
            logger.error("解析LLM响应失败", error=str(e))
            return "general_chat", 0.5
    
    async def classify(self, text: str) -> Dict[str, Any]:
        """分类用户输入意图"""
        try:
            # 首先尝试规则分类
            rule_result = self._rule_based_classify(text)
            
            # 如果规则分类置信度较高，直接返回
            if rule_result["confidence"] >= 0.8:
                logger.info("使用规则分类", 
                           intent=rule_result["intent"],
                           confidence=rule_result["confidence"])
                return rule_result
            
            # 否则使用LLM分类
            llm_result = await self._llm_classify(text)
            
            # 结合两种方法的结果
            if rule_result["confidence"] > 0.5 and llm_result["confidence"] > 0.7:
                # 如果两种方法结果一致，提高置信度
                if rule_result["intent"] == llm_result["intent"]:
                    final_confidence = min((rule_result["confidence"] + llm_result["confidence"]) / 2 + 0.2, 1.0)
                    return {
                        "intent": rule_result["intent"],
                        "confidence": final_confidence,
                        "method": "combined",
                        "rule_result": rule_result,
                        "llm_result": llm_result
                    }
            
            # 选择置信度更高的结果
            if llm_result["confidence"] >= rule_result["confidence"]:
                logger.info("使用LLM分类", 
                           intent=llm_result["intent"],
                           confidence=llm_result["confidence"])
                return llm_result
            else:
                logger.info("使用规则分类", 
                           intent=rule_result["intent"],
                           confidence=rule_result["confidence"])
                return rule_result
                
        except Exception as e:
            logger.error("意图分类失败", error=str(e))
            return {
                "intent": "general_chat",
                "confidence": 0.3,
                "method": "error_fallback",
                "error": str(e)
            }
    
    async def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """处理输入数据"""
        if not self.validate_input(input_data):
            raise ValueError("输入数据验证失败")
        
        text = input_data["text"]
        result = await self.classify(text)
        
        return {
            "intent": result["intent"],
            "confidence": result["confidence"],
            "method": result["method"],
            "details": result
        }
    
    def get_required_fields(self) -> List[str]:
        """获取必需字段列表"""
        return ["text"]
    
    def get_supported_intents(self) -> List[str]:
        """获取支持的意图列表"""
        return list(self.intent_patterns.keys())
    
    def add_intent_pattern(self, intent: str, patterns: List[str]):
        """添加意图模式"""
        if intent not in self.intent_patterns:
            self.intent_patterns[intent] = []
        self.intent_patterns[intent].extend(patterns)
    
    def get_intent_info(self) -> Dict[str, Any]:
        """获取意图信息"""
        return {
            "supported_intents": self.get_supported_intents(),
            "pattern_count": {intent: len(patterns) for intent, patterns in self.intent_patterns.items()},
            "example_count": {intent: len(examples) for intent, examples in self.intent_examples.items()}
        }
