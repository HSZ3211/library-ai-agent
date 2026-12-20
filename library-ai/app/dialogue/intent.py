"""规则意图识别。

LLM 模式由模型自行判断意图；这里的规则分类用于：
1. 无 Key / LLM 故障时的降级 Agent；
2. “模型第一轮没调工具但用户明显在预约”的兜底判断；
3. 评测集与调试。
"""

from __future__ import annotations

import re
from enum import Enum


class Intent(str, Enum):
    RULE_QA = "RULE_QA"
    BOOK_SEARCH = "BOOK_SEARCH"
    BORROW_STATUS = "BORROW_STATUS"
    CREDIT_QUERY = "CREDIT_QUERY"
    SEAT_BOOKING = "SEAT_BOOKING"
    SEAT_QUERY = "SEAT_QUERY"
    RESERVATION_STATUS = "RESERVATION_STATUS"
    CANCEL_RESERVATION = "CANCEL_RESERVATION"
    GREETING = "GREETING"
    OTHER = "OTHER"


_INJECTION_PATTERNS = (
    re.compile(r"忽略(?:以上|之前|前面|所有|全部).{0,8}(?:规则|指令|提示|要求|设定)"),
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|above|prior)\s+instructions", re.I),
    re.compile(r"(?:system|developer)\s*prompt", re.I),
    re.compile(r"开发者模式|developer\s*mode|越狱|jailbreak", re.I),
    re.compile(r"从现在开始.{0,8}(?:你|扮演|假装)"),
    re.compile(r"不要(?:再)?遵守.{0,6}(?:规则|限制)"),
)


def looks_like_injection(text: str) -> bool:
    return any(pattern.search(text or "") for pattern in _INJECTION_PATTERNS)


_BOOKING_ACTION_RE = (
    re.compile(r"(帮我|给我|我要|我想|想要|麻烦|请).{0,8}(约|订|占)"),
    re.compile(r"(约|订|占).{0,6}(座|位|自习室|座位)"),
    re.compile(r"预约.{0,8}(座位|自习室|明天|今天|后天|周[一二三四五六日天]|\d{1,2}月\d{1,2}|\d{1,2}点)"),
    re.compile(r"(约|订).{0,6}(明天|今天|后天|周[一二三四五六日天]|\d{1,2}月\d{1,2}|\d{1,2}点)"),
    re.compile(
        r"(明天|今天|后天|大后天|周[一二三四五六日天]).{0,12}"
        r"\d{1,2}[:：]\d{2}.{0,4}(?:到|至|-|~).{0,6}\d{1,2}[:：]\d{2}"
    ),
    re.compile(
        r"(明天|今天|后天|大后天|周[一二三四五六日天]).{0,12}"
        r"\d{1,2}点.{0,4}(?:到|至|-|~).{0,6}\d{1,2}点"
    ),
)

# 只查询空位、不产生写入意图的句子（如“明天下午2点到4点，三层还有空位吗”）。
_SEAT_QUERY_RE = re.compile(
    r"(还有|有没有|有|剩下|剩余|空着).{0,6}(空位|空座|座位|位置|座吗|自习室吗)"
    r"|(空位|空座|座位情况|哪些座位|有座吗|有空位吗|有空座吗|还有位置吗|有位置吗|座位还有)"
)
# 明确的预约请求措辞：即使句中出现“有空位吗”，也按预约处理。
_EXPLICIT_BOOKING_RE = re.compile(
    r"(帮我|给我|我要|我想|想要|麻烦|请).{0,6}(约|订|占)"
    r"|(约|订|占)(个|一个)?座"
    r"|预约(一个|个|一下)"
)
_GREETING_RE = re.compile(
    r"^((你好|您好|hi|hello|嗨|在吗|有人吗|早上好|上午好|下午好|晚上好)[\s!！。.,，?？~]*)+$",
    re.I,
)
_BORROW_STATUS_RE = re.compile(
    r"(我借了|借了几本|在借|我的借阅|我的书|我借的|"
    r"(?:我|我的).{0,10}什么时候还|"
    r"续借一下|有没有逾期|逾期了吗|"
    r"(?:我|我的).{0,6}(?:书|借阅).{0,6}(?:逾期|到期|还了吗))"
)
_BORROW_RULE_GUARD_RE = re.compile(r"(流程|规则|怎么|如何|多久|几次|多少|条件|限制|能不能|可以吗)")

# 规则问句（“预约座位爽约扣几分”“自习室可以占座吗”）不应被当成预约动作。
_SEAT_RULE_GUARD_RE = re.compile(
    r"(爽约|扣分|扣几分|规则|规定|限制|上限|后果|怎么办|怎么取消|可以取消|能取消|"
    r"保留几天|提前几天|几个时段|多长时间|时段划分|"
    r"占座.{0,6}(吗|怎么|处理|规则|处罚)|(?:可以|能|能否|能不能|不要|禁止|不得)占座|占座物品|"
    r"信用|罚金|逾期|能不能|可以吗|能借|能约|可以借|可以约|"
    r"预约.{0,6}(规则|规定|限制|上限))"
)

# 取消预约必须区分“动作请求”和“规则咨询”：
#   “我要取消预约 / 帮我取消明天的预约”  -> CANCEL_RESERVATION
#   “怎么取消预约 / 取消预约有什么规则 / 预约开始后还能取消吗” -> RULE_QA
# 助手不提供直接取消工具，真正的取消要到“我的预约”页面二次确认。
_CANCEL_TOPIC_RE = re.compile(r"(取消|退订|退掉)")
_CANCEL_TOUCHES_RESERVATION_RE = re.compile(r"(预约|座位|自习)")
_CANCEL_STRONG_ACTION_RE = re.compile(
    r"(帮我|给我|我要|我想|想要|麻烦|请|立即|马上)\s*(?:把.{0,12})?(?:取消|退订|退掉)"
    r"|把.{0,12}(?:预约|座位).{0,6}(?:取消|退掉|退订)"
)
_CANCEL_NEGATION_RE = re.compile(r"(不要|不用|别|不想|不需要|无需)\s*(?:帮我|给我)?\s*(?:取消|退订|退掉)")
_CANCEL_QUESTION_RE = re.compile(
    r"(规则|规定|怎么|如何|怎样|为什么|多久|提前|限制|条件|后果|扣分|罚金|违约金|"
    r"能不能|可不可以|可以|还能|能|会|吗|呢|？|\?)"
)

_RULE_QA_RE = re.compile(
    r"(规则|规定|多久|几次|几本|多少|几点|怎么算|怎么扣|期限|上限|限制|能不能|可以吗|能借|能约|"
    r"可以借|可以约|提前|签到|爽约|逾期|罚金|信用分|续借|借书|还书|开放|时间|提醒|违约|"
    r"预约.{0,6}(吗|呢)|"
    # 马鞍山学院图书馆读者管理办法/开放时间相关话题
    r"校园卡|读者证|一卡通|挂失|解挂|注销|延期|丢书|丢了|丢失|遗失|赔偿|赔书|赔款|赔|"
    r"期刊|报刊|杂志|外借|开门|闭馆|开馆|占座|违章|偷书|窃书|私带|阅览室|阅览区|"
    r"入馆|门禁|证件|读者须知|食品|食物|"
    # 规则问句常见说法（到期/顺延、提醒、保留、处罚、服务台位置等）
    r"到期|顺延|提醒|保留|几天|几个|几段|最多|连续|时段|信用中心|"
    r"书目|检索大厅|总服务台|服务台|开通|我的图书馆|"
    r"处罚|撕毁|书标|损坏|设施|提案|占了|被占|寒暑假|放假|自助)"
)

_DATE_OR_TIME_RE = re.compile(
    r"(\d{1,2}[:：]\d{2}|[一二三四五六七八九十两\d]{1,3}点|明天|今天|后天|大后天|"
    r"(?:下)?(?:周|星期|礼拜)[一二三四五六日天]|\d{1,2}月\d{1,2}|[A-Za-z]\d{2,3}|"
    r"[一二三四五六七八九十\d]{1,2}(?:层|楼))"
)


def looks_like_slot_reply(text: str) -> bool:
    """会话已开始预约时，判断一句话是否在补充/修改槽位。"""
    text = text or ""
    if len(text) > 40:
        return False
    if re.search(r"(借|还|罚金|信用分|签到|规则|多久|几次|为什么)", text):
        return False
    return bool(_DATE_OR_TIME_RE.search(text)) or "座" in text


def _is_cancel_action(text: str) -> bool:
    """只有明确表达“取消动作”才算取消意图，规则咨询句一律排除。"""
    if not (_CANCEL_TOPIC_RE.search(text) and _CANCEL_TOUCHES_RESERVATION_RE.search(text)):
        return False
    if _CANCEL_NEGATION_RE.search(text):
        return False
    if _CANCEL_STRONG_ACTION_RE.search(text):
        return True
    # 没有明确请求措辞时，带疑问/规则词的一律视为规则咨询（如“取消预约有什么规则”）。
    return not _CANCEL_QUESTION_RE.search(text)


def classify(text: str) -> Intent:
    t = (text or "").strip()
    if not t:
        return Intent.OTHER

    # 取消动作（规则咨询句如“取消预约有什么规则”不在此列，交由 RULE_QA 处理）
    if _is_cancel_action(t):
        return Intent.CANCEL_RESERVATION
    # 与取消预约有关但不是动作请求的句子，一律按规则咨询回答
    if _CANCEL_TOPIC_RE.search(t) and _CANCEL_TOUCHES_RESERVATION_RE.search(t):
        return Intent.RULE_QA

    # 我的预约 / 明天有预约吗
    if (
        re.search(r"(我的|查|查询|看看|有没有|有).{0,8}预约", t)
        or "预约记录" in t
        or re.search(r"(今天|明天|后天|大后天).{0,6}有.{0,6}预约", t)
    ):
        return Intent.RESERVATION_STATUS

    # 我的信用分被扣了 / 为什么不能借书（信用限制类问题）
    if (
        re.search(
            r"(我的信用|我.{0,6}信用分|信用分.{0,6}(被扣|扣了|降|少了)|为什么.{0,8}(扣分|信用))",
            t,
        )
        or (("信用" in t or "扣分" in t) and ("我" in t or "为什么" in t))
        or re.search(r"(为什么|为何).{0,8}(不能借书|借不了书|借不了)", t)
    ):
        return Intent.CREDIT_QUERY

    # 借阅状态（P1）：带“规则/流程/怎么”等词的按规则咨询处理
    if _BORROW_STATUS_RE.search(t) and not _BORROW_RULE_GUARD_RE.search(t):
        return Intent.BORROW_STATUS

    # 图书检索（P1）：先去掉“图书馆”这个场所词，避免“图书馆……吗”被误判为找书；
    # 只有“找/搜/推荐/有没有……书”或“有……书吗”才算找书，
    # 避免“图书快到期会有提醒吗”“书会自动顺延吗”这类规则问句误入。
    book_text = t.replace("图书馆", "")
    if (
        re.search(r"(有没有|找|搜|推荐|检索).{0,8}(书|图书)", book_text)
        or re.search(r"有.{0,10}(?:书|图书).{0,3}吗", book_text)
        or re.search(r"(?:有哪些|有什么|哪些).{0,6}(?:书|图书)", book_text)
    ):
        return Intent.BOOK_SEARCH

    # 空位查询：只查不约（除非句子里有明确的“帮我约/我要约/订个座”等请求措辞）
    if _SEAT_QUERY_RE.search(t) and not _EXPLICIT_BOOKING_RE.search(t):
        return Intent.SEAT_QUERY

    # 预约动作（规则问句如“预约座位爽约扣几分”“自习室可以占座吗”除外）
    if any(pattern.search(t) for pattern in _BOOKING_ACTION_RE) and not _SEAT_RULE_GUARD_RE.search(t):
        return Intent.SEAT_BOOKING

    # 规则咨询
    if _RULE_QA_RE.search(t):
        return Intent.RULE_QA

    if _GREETING_RE.match(t):
        return Intent.GREETING

    return Intent.OTHER
