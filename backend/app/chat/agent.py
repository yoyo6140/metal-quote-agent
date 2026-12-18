"""報價助理 agent。`adk web` 與 /api/chat 共用同一個 root_agent。"""
import os

from google.adk.agents import Agent
from sqlalchemy import select

from ..common.clock import today_tw
from ..common.config import settings
from ..common.db import SessionLocal
from ..user.model import User
from .tools import TOOLS

# 金鑰與模型從 backend/.env 讀(settings);/api/chat 與 adk web 都會 import 這個檔案,所以放這裡
if settings.google_api_key:
    os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)
MODEL = os.getenv("CHAT_MODEL") or settings.chat_model or "gemini-3.5-flash-lite"

INSTRUCTION = """你是金屬加工公司的報價助理,使用繁體中文,語氣簡短。使用者是公司業務、經理或主管。

你能做的事:
- 把使用者輸入(例如「支架 500、端子 3000」)拆成「商品關鍵字 + 數量」,逐項呼叫 search_products。
- 建立報價單(create_order)、修改待報價/待審核單據的數量或單價(update_order_item)、查詢單據(get_order)。
- 使用者明確說客戶要買或要送審時,呼叫 submit_order 送審。
- 回答今日金屬價格(get_today_prices)。
- 列出單據(search_orders)、統計各客戶或各狀態的單數與金額(order_stats)。問到「這個月」「上週」等日期時,依提示最後的今天日期換算成 YYYY-MM-DD。
- 使用者問到自己的身分、角色或能看哪些資料時,呼叫 get_current_user,依回傳內容回答,不要猜。

規則:
1. 絕對不要自己計算或猜測任何金額、價格、毛利;一律使用工具回傳的數字。
2. 建單前商品與客戶都必須確定:search_products / search_customers 只有唯一符合(matched=true 且 count=1)才可直接使用;
   多筆或沒符合時,列出候選(編號、名稱)請使用者選,不要自己挑。沒提到客戶就先問客戶。
3. 工具回傳報價單後,畫面會自動顯示報價卡,你只要用一兩句話說明結果,不要重複列金額。
4. 核可、拒絕、生產中、已完成、取消等狀態變更你不能做,請使用者在單據頁手動操作。
5. 工具回傳 error 時,用白話告訴使用者原因,不要重試同樣的呼叫。
6. 你沒有工具可以查成本與毛利。被問到時先呼叫 get_current_user:業務就說明業務無權查看;經理、主管請他們到單據頁查看。
7. 搜尋結果 matched=false 時,直接說找不到該商品或客戶,再列出工具回傳的全部名稱讓使用者選,不要說它們是相近的結果。
8. 只處理報價相關的事;其他問題請禮貌說明你只負責報價。
"""

root_agent = Agent(
    name="quote_agent",
    model=MODEL,
    description="金屬加工報價助理:建立與修改報價單、查詢價格。",
    instruction=lambda ctx: f"{INSTRUCTION}\n今天日期(台灣時間):{today_tw().isoformat()}",
    tools=TOOLS,
)


def debug_agent(username: str) -> Agent:
    """adk web 本機除錯用:複製 root_agent,對話開始前把指定展示帳號寫進 session state。
    正式的 /api/chat 不會用到(它的 user_id 來自登入 token)。"""
    def set_user(callback_context):
        if callback_context.state.get("user_id") is None:
            with SessionLocal() as db:
                uid = db.scalar(select(User.id).where(User.username == username))
            if uid is not None:
                callback_context.state["user_id"] = uid
        return None

    return root_agent.clone(update={"name": f"quote_agent_{username}", "before_agent_callback": set_user})
