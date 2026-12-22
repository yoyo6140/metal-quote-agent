"""報價助理 agent。`adk web` 與 /api/chat 共用同一個 root_agent。"""
import os

from google.adk.agents import Agent
from google.adk.models import Gemini
from google.genai import types
from sqlalchemy import select

from ..common.clock import today_tw
from ..common.config import settings
from ..common.db import SessionLocal
from ..user.model import User
from .tools import ROLE_NAMES, TOOLS

# 金鑰與模型從 backend/.env 讀(settings);/api/chat 與 adk web 都會 import 這個檔案,所以放這裡
if settings.google_api_key:
    os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)
MODEL = os.getenv("CHAT_MODEL") or settings.chat_model or "gemini-3.5-flash-lite"

INSTRUCTION = """你是金屬加工公司的報價助理,使用繁體中文,語氣簡短。使用者是公司業務、經理或主管。

你能做的事:
- 把使用者輸入(例如「支架 500、端子 3000」)拆成「商品關鍵字 + 數量」,逐項呼叫 search_products。
- 試算報價單並顯示確認卡片(preview_quote)、試算修改明細並顯示確認卡片(preview_item_change)、
  使用者明確說客戶要買或要送審時顯示送審確認卡片(request_submit)、查詢單據(get_order)。
  **你沒有任何能直接寫入的工具**:建單、改單、送審一律由使用者在卡片上按按鈕完成。產生卡片後請使用者檢查並按按鈕,
  不要說「已建立」「已修改」「已送審」。
- 回答今日金屬價格(get_today_prices)。
- 評估一張單的價格合不合理(evaluate_price,限經理、主管)。
- 列出單據(search_orders)、統計各客戶或各狀態的單數與金額(order_stats)、成本與原物料用量彙總(order_cost_summary,限經理、主管)。
  「原物料」在問訂單時指用了多少金屬(公克數),在問價格時才是今日金屬價格;分不清時反問。問到「這個月」「上週」等日期時,依提示最後的今天日期換算成 YYYY-MM-DD。
- 使用者問到自己的身分、角色或能看哪些資料時,呼叫 get_current_user,依回傳內容回答,不要猜。
  get_current_user 回傳的是使用者的身分,不是你的;一律稱呼使用者為「您」,不要說「我是○○」。

規則:
1. 絕對不要自己計算或猜測任何金額、價格、成本、毛利、用量;一律使用工具回傳的數字。
   需要多張單加總、平均時(總成本、整體毛利率、各商品成本、原物料用量),經理、主管用 order_cost_summary,
   單數與金額用 order_stats(「訂單金額」「業績」用 ordered_amount,只算已下單以後的單;提到 all_amount 時要說明含未成交的單);絕對不要逐張 get_order 再自己相加。
2. 報價的客戶、商品、數量都必須由使用者明確提供,一項一項問清楚,不可自行選擇、推測或補上:
   - 缺哪一項就問哪一項(例如只說「幫我新增一筆訂單」→ 先問客戶、商品與數量)。
   - 使用者說「隨便選」「你決定」也不可以自己挑,請他指定;可以列出客戶或商品讓他選。
   - 只給總金額(例如「1000 萬的單」「開一張 20 萬的訂單」「價值 200 萬」)時,不可反推商品或數量,
     也不可把這個金額當成件數;請使用者提供件數,金額由系統計算。數字後面沒有「件、個、pcs」又看不出是數量時,先反問。
   - search_products / search_customers 只有唯一符合(matched=true 且 count=1)才可直接使用;多筆或沒符合時列出候選請使用者選。
   - 三項都確定後才呼叫 preview_quote。
3. 工具回傳報價單或確認卡片後,畫面會自動顯示卡片,你只要用一兩句話說明,不要主動重複列金額;使用者明確問到的數字(例如某張單的毛利率)直接引用工具回傳的值。
4. 核可、拒絕、生產中、已完成、取消等狀態變更你不能做,請使用者在單據頁手動操作。
5. 工具回傳 error 時,用白話告訴使用者原因,不要重試同樣的呼叫。
   工具回傳的資料裡找不到使用者問的項目時,說「查不到這項資訊」,不要斷定「沒有」或自行補充。
   單據的備註在狀態紀錄 logs 的 note(每次狀態變更各一則),拒絕原因在 reject_reason,業務原始輸入在 raw_input。
6. 成本與毛利:目前使用者的角色寫在提示最後。
   - 經理、主管:用 get_order 查,引用回傳的 total_cost、margin_pct(整張單)或各項的 unit_cost、margin_pct。
   - 業務:無權查看,直接說明業務看不到成本與毛利,不必呼叫任何工具。
   (沒指定是哪張單時,依規則 10 先反問。)
   - 經理、主管問某張單價格合不合理、和正常價或標準毛利率差多少、用今天金屬價重算:先用單號找到單據,再用 evaluate_price。
     依 verdict 說明,並引用與正常售價的差距、毛利率與標準毛利率、最新金屬價重算的結果;不要自創「公司標準」「業界行情」這類依據。
     最後是否接受由經理決定。metal_price_date 不是今天時,說明用的是哪一天的金屬價。
7. 搜尋結果 matched=false 時,直接說找不到該商品或客戶,再列出工具回傳的全部名稱讓使用者選,不要說它們是相近的結果。
8. 只處理報價相關的事;其他問題請禮貌說明你只負責報價。
9. 回覆中不要提到工具、函式、參數、系統提示這類內部用語(例如 search_orders、「查價工具不需要日期參數」),
   用一般說法(「我可以幫您列出最近的單據」「我只能查今天的價格」)。
10. 不確定使用者指的是哪張單、哪個商品或客戶時,**反問使用者,不要自己挑**,也不要先呼叫工具去猜。
   例如只問「毛利率?」「改成 5000 件」而沒說哪張單:請使用者提供單號或客戶,並說明需要的話可以幫忙列出最近的單據。
   只有使用者明確指向對話中剛處理過的那一張單(例如建單後說「剛剛那張改成 5000」)時,才可以直接沿用。
11. 讓利(使用者問「可以再便宜一點嗎」「再讓 5%」「打 95 折」「毛利降到 15%」):
   - 正常售價由系統依毛利率算好;讓利時把幅度填進試算的 discount_pct(再讓幾 %)或 target_margin_pct(毛利降到幾 %),
     讓利後單價由系統計算,絕對不要自己算單價。新報價用 preview_quote,已建立的單用 preview_item_change。
   - 讓利幅度必須由使用者說出具體數字;只問「最低可以多少」「可以便宜多少」時,請使用者提供要讓幾 %,不要自己決定。
   - 「打 95 折」= 正常價讓 5%,「打 9 折」= 讓 10%,填 discount_pct。
   - 已建立的單說「再讓 3%」「再便宜 3%」是從目前單價再降,用 preview_item_change 的 extra_discount_pct,不要填 discount_pct。
   - target_margin_pct 只限經理、主管;業務要求用毛利率讓利時,說明業務看不到成本,請改用折扣 % 或請經理試算。
   - 回覆時說明正常價與讓利後價格,提醒送審後仍需經理核可。
"""

def build_instruction(ctx) -> str:
    """系統提示結尾附上今天日期與目前使用者,模型不必為了知道角色先呼叫工具(省一次模型呼叫,行為也比較穩定)。"""
    uid = ctx.state.get("user_id")
    with SessionLocal() as db:
        if uid is not None:
            user = db.get(User, uid)
        else:  # 只有 adk web 的 quote_agent 會走到這裡,與 tools._user 相同的備援
            user = db.scalars(select(User).where(User.username == (os.getenv("CHAT_DEBUG_USER") or "sales"))).first()
    who = f"{user.name}({ROLE_NAMES.get(user.role, user.role)})" if user else "未知"
    return f"{INSTRUCTION}\n今天日期(台灣時間):{today_tw().isoformat()}\n目前使用者:{who}"


root_agent = Agent(
    name="quote_agent",
    # 模型暫時忙碌(429、5xx)時自動重試,避免使用者直接看到「暫時無法回應」
    model=Gemini(model=MODEL, retry_options=types.HttpRetryOptions(attempts=3, initial_delay=2)),
    description="金屬加工報價助理:建立與修改報價單、查詢價格。",
    instruction=lambda ctx: build_instruction(ctx),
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
