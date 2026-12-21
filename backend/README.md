# 後端(FastAPI + SQLAlchemy + PostgreSQL)

## 啟動
先確認資料庫已啟動(在專案根目錄執行 `docker compose up -d`,主機埠 5455)。

```
cd backend
python -m venv .venv
```
啟用虛擬環境(擇一):
```
.venv\Scripts\activate          # Windows cmd
.venv\Scripts\Activate.ps1      # Windows PowerShell
source .venv/Scripts/activate    # Git Bash
source .venv/bin/activate        # macOS/Linux
```
啟用後(提示字元前出現 `(.venv)`)安裝並啟動:
```
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```

- 服務位址:http://localhost:8000
- API 文件(Swagger):http://localhost:8000/docs
- 健康檢查:http://localhost:8000/api/health
- 開發時想要改程式自動重啟,加上 `--reload`。

## 第一次啟動會做什麼
1. 自動建立資料表(沒有使用 migration 工具,表已存在就略過)。
2. 寫入展示資料:5 種金屬、模擬商品與別名、客戶、帳號。資料庫**完全是空的**時,另外建立完整展示資料(內容在 `app/seed_data.py`):6 個帳號(1 主管、2 經理、3 業務)、8 位客戶、10 項商品、固定金屬價格,以及 22 張涵蓋所有狀態的訂單與狀態紀錄(含 AI 建立與業務調價的範例)。已經有資料的資料庫不會被動到。
3. 資料庫沒有任何價格時,立刻抓一次今日金屬價格。
4. 啟動排程:每天 09:00、12:00、17:00(台灣時間)更新價格。

展示帳號(密碼皆為 `demo1234`):帳號 `admin`、`manager`、`sales`

## 設定
不設定也能跑(AI 助理除外),預設值在 `app/common/config.py`。要自訂時,複製 `.env.example` 成同目錄的環境設定檔再修改,或直接設定同名環境變數。

| 變數 | 預設 | 說明 |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://mqa:mqa@localhost:5455/mqa` | 資料庫連線字串 |
| `JWT_SECRET` | 開發用字串 | 登入 token 簽章密鑰,正式環境務必更換 |
| `CORS_ORIGINS` | `http://localhost:5173` | 允許的前端網址,逗號分隔 |
| `SMTP_USER`、`SMTP_PASSWORD` | 空 | Gmail 信箱與應用程式密碼;留空則不寄信,只寫 log |
| `GOOGLE_API_KEY` | 空 | AI 助理用的 Gemini 金鑰;留空則 `/api/chat` 回 503 |
| `CHAT_MODEL` | `gemini-3.5-flash-lite` | AI 助理的模型 |
| `CHAT_DEBUG_USER` | `sales` | 只給 `adk web` 的 `quote_agent` 用:沒有登入者時以哪個帳號執行 |

## 目錄
- `app/main.py`:應用程式入口、排程
依「功能」分資料夾,每個功能自己包 `model.py`(資料表)、`schema.py`(輸入驗證與回傳格式)、`router.py`(API 端點),需要時再加 `service.py` 等:
- `app/common/`:共用,不屬於任何單一功能(`config`、`db`、`security`、`deps` 權限與登入、`clock`、`email`)
- `app/auth/`、`user/`、`customer/`:登入、使用者管理、客戶
- `app/product/`:商品、配料、別名(含管理端商品維護)
- `app/price/`:金屬與每日價格;`service.py` 負責抓價與手動價格(含管理端)
- `app/setting/`:定價設定(數量折扣級距)
- `app/order/`:報價與訂單合一;`pricing.py` 是報價計算引擎(所有金額只在這裡算),`schema.py` 依角色決定回傳欄位(sales 不含成本與毛利),`notify.py` 寄 Email 通知
- `app/overview/`:總覽統計與通知(已讀未讀)
- `app/chat/`:AI 報價助理(Google ADK + Gemini)。`agent.py` 是 agent 與系統提示,`tools.py` 是 AI 可用的工具(直接呼叫既有 router 函式並帶入登入者,權限與金額計算完全沿用),`router.py` 是 `POST /api/chat`
- `adk_agents/`:給 `adk web` 用的入口,每個子資料夾是一個 agent(`quote_agent_admin`/`_manager`/`_sales` 固定身分),只在本機除錯使用
- `app/main.py`(啟動與排程)、`app/seed.py`(建表與展示資料)
- `app/seed.py`:展示資料,也可單獨執行 `python -m app.seed`

## AI 助理與 adk web
在 `.env` 設定 `GOOGLE_API_KEY` 後重啟,前端聊天視窗會呼叫 `POST /api/chat`(需登入)。

想看 AI 每一步的模型呼叫與工具參數,在 `backend` 目錄執行 `adk web adk_agents --port 8100`,打開 http://localhost:8100,左上角選 `quote_agent_admin` / `_manager` / `_sales` 切換身分。`adk web` 沒有登入機制,不要部署。

## AI 評估集(黃金試題)
`adk_agents/quote_agent_sales/basic.evalset.json` 與 `quote_agent_manager/basic.evalset.json` 是 AI 助理的固定試題,比對每題的**工具呼叫軌跡**(呼叫了哪些工具、參數是否完全相同),回覆文字不比對;門檻設在同資料夾的 `test_config.json`。試題都不會寫入資料庫,但依賴展示資料(例如單據 ID 2 屬於別的業務)。
```
pip install -r requirements-eval.txt
adk eval adk_agents/quote_agent_sales adk_agents/quote_agent_sales/basic.evalset.json
adk eval adk_agents/quote_agent_manager adk_agents/quote_agent_manager/basic.evalset.json
```
也可以在 `adk web` 選好 agent 後,從左側 **Evals** 分頁執行。改了系統提示、工具或換模型後都應重跑。每題會實際呼叫模型,會用到 API 額度。

## 測試(pytest)
```
pip install -r requirements-dev.txt
pytest
```
- 需要資料庫已啟動。測試會自動建立**獨立的 `mqa_test` 資料庫**(原資料庫名稱加 `_test`),每次清空重建展示資料,不會動到開發用的資料。
- `tests/test_pricing.py`:報價計算(四捨五入、量大折扣、單價、改數量重算)
- `tests/test_orders.py`:業務只看得到自己的單、看不到成本毛利、不能核可、待報價取消
- `tests/test_chat.py`:AI 工具的權限與統計正確、每日次數上限(不呼叫模型,不需金鑰)
- `tests/test_a_seed_gold.py`:展示資料 gold test(與 `python -m gold.seed_stats` 相同)
- GitHub Actions 也會跑。

## 開發用檢查
`pip install -r requirements-dev.txt` 會多裝 ruff,執行 `ruff check app` 檢查程式碼(設定在 `ruff.toml`)。GitHub Actions 也會跑同樣的檢查。

## 重置資料
在專案根目錄執行 `docker compose down -v` 會刪除資料庫 volume,下次啟動會重新建表並寫入展示資料。

## 展示資料的統計與 gold test
`gold/seed_stats.py` 統計資料庫的使用者、客戶、商品、各狀態訂單張數與金額、原物料用量等,並與標準答案 `gold/seed_gold.json` 比對(只讀,不改資料)。數字只取決於 `seed_data.py` 的固定內容,與日期、即時金屬價格無關。
```
python -m gold.seed_stats            # 比對,不一致時列出差異並以代碼 1 結束
python -m gold.seed_stats --show     # 只印出目前統計
python -m gold.seed_stats --write    # 改了 seed_data.py 且確認是預期時,更新標準答案
```
要驗證「空資料庫建立」:建一個全新資料庫,把 `DATABASE_URL` 指向它,執行 `python -m app.seed` 後再跑上面的比對。
