# metal-quote-agent
AI Agent報價系統 會每日自動抓取最新金屬資料 然後透過對話 產生新的報價單

設計文件:`AI agent 報價系統設計文件.md`。第一階段(手動流程)與第二階段(AI 聊天報價,Google ADK + Gemini)都已完成。

## 前置需求
- Git
- Docker Desktop(跑 PostgreSQL,啟動前要先打開)
- Python 3.12 以上
- Node.js 20 以上
- (選用)Gemini API 金鑰:要用 AI 助理才需要,到 Google AI Studio 免費申請

## 新電腦從零啟動
以下指令以 **Windows cmd** 為主,macOS/Linux 的寫法放在註解。後端、前端各需要一個終端機,資料庫的指令跑完就結束。

### 1. 下載專案
```
git clone https://github.com/yoyo6140/metal-quote-agent.git
cd metal-quote-agent
```

### 2. 建立環境設定檔
```
copy backend\.env.example backend\.env
:: macOS/Linux:cp backend/.env.example backend/.env
```
用編輯器打開 `backend/.env`:
- 要用 AI 助理就在 `GOOGLE_API_KEY=` 後面貼上金鑰(不要加引號)。
- 其他欄位保持預設就能在本機跑。

### 3. 啟動資料庫(第一個終端機)
```
docker compose up -d
```
PostgreSQL 在主機埠 **5455**(容器內 5432),帳號/密碼/資料庫皆為 `mqa`。資料存在 Docker volume,關掉容器不會遺失。這個指令跑完就會回到提示字元,同一個終端機可以繼續用。

### 4. 啟動後端(同一個或新的終端機,http://localhost:8000)
```
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```
啟用虛擬環境的其他寫法(擇一取代上面的 `.venv\Scripts\activate`):
```
.venv\Scripts\Activate.ps1      # Windows PowerShell
source .venv/Scripts/activate    # Git Bash
source .venv/bin/activate        # macOS/Linux
```
- 啟用成功時提示字元前會出現 `(.venv)`。
- 第一次啟動會自動建立資料表、寫入展示資料(帳號、客戶、商品、各狀態的訂單),並抓一次今日金屬價格。
- 之後每天 09:00、12:00、17:00(台灣時間)自動更新價格。
- 看到 `Application startup complete` 就是好了。API 文件:http://localhost:8000/docs

### 5. 啟動前端(新的終端機,http://localhost:5173)
```
cd frontend
npm install
npm run dev
```
開發模式下 `/api` 會自動代理到後端 8000 埠。

### 6. 打開網頁
瀏覽器打開 http://localhost:5173 ,用下方展示帳號登入。有設定 `GOOGLE_API_KEY` 的話,點導覽列最右邊的對話按鈕就能用 AI 助理。

### 之後每次啟動
虛擬環境與套件只需要安裝一次,之後只要:
```
:: 資料庫(Docker Desktop 要先開著)
docker compose up -d

:: 後端
cd backend
.venv\Scripts\activate
python -m uvicorn app.main:app --port 8000

:: 前端(另一個終端機,從專案根目錄)
cd frontend
npm run dev
```
拉了新版程式後,若 `requirements.txt` 或 `package.json` 有變,再各跑一次 `pip install -r requirements.txt`、`npm install`。

## 展示帳號
密碼皆為 `demo1234`

| 角色 | 帳號(登入用) |
| --- | --- |
| 主管 admin | `admin` |
| 經理 manager | `manager` |
| 業務 sales | `sales` |

## 設定(選用)
不設定也能跑(AI 助理除外),預設值已寫在 `backend/app/common/config.py`。要自訂時,複製 `backend/.env.example` 成 `backend/` 底下的環境設定檔再修改,或直接設定同名環境變數:

| 變數 | 說明 |
| --- | --- |
| `DATABASE_URL` | 資料庫連線字串 |
| `JWT_SECRET` | 登入 token 簽章密鑰,正式環境務必更換 |
| `CORS_ORIGINS` | 允許的前端網址,逗號分隔 |
| `SMTP_USER`、`SMTP_PASSWORD` | Gmail 信箱與應用程式密碼;留空則不寄信,只寫 log |
| `GOOGLE_API_KEY` | AI 助理用的 Gemini 金鑰(Google AI Studio 申請);留空則聊天視窗無法使用 |
| `CHAT_MODEL` | 選填,AI 助理的模型名稱,預設 `gemini-3.5-flash-lite` |

## AI 助理
- 在 `backend/.env` 設定 `GOOGLE_API_KEY` 後重啟後端,登入網頁點導覽列最右邊的對話按鈕即可使用。
- AI 只能做目前登入者有權限做的事:查商品與價格、查單與統計(業務只看得到自己的單、看不到成本毛利)。
- **AI 不會直接寫入資料**:建立報價單、修改數量、送審時,AI 只會顯示一張由系統試算好的確認卡片,使用者按下「確認」按鈕才會寫入;核可之後的流程一律人工操作。

### 用 adk web 看每一步(除錯、展示用)
另開一個終端機(資料庫要先啟動,後端可不開):
```
cd backend
.venv\Scripts\activate
adk web adk_agents --port 8100
```
打開 http://localhost:8100,左上角選 agent:`quote_agent_admin`、`quote_agent_manager`、`quote_agent_sales` 分別以主管、經理、業務身分對話(`quote_agent` 的身分由環境變數 `CHAT_DEBUG_USER` 決定,預設業務)。左側 Events / Traces 可看每次模型呼叫、工具名稱與參數。
- 金鑰會從 `backend/.env` 讀取;讀不到時先在同一個終端機 `set GOOGLE_API_KEY=金鑰`(cmd,不加引號)。
- 改了程式要重開 `adk web` 才會生效。
- `adk web` 沒有登入,只供本機使用,**不要部署到正式環境**。

## 停止與重置
- 停止資料庫:`docker compose down`(加 `-v` 會連資料一起刪除,等於重置)
- 後端、前端:在各自終端機按 `Ctrl+C`

## 常見問題
- **後端啟動時連不上資料庫**:確認 `docker compose up -d` 已執行,且 5455 埠沒被佔用。
- **價格抓取失敗**:沒網路或價格 API 無回應時,會沿用前一日價格並標示「價格未更新」;第一次啟動若就抓不到,則無價格可用,可用 admin 在「系統管理 → 價格」手動輸入。
- **換埠**:改 `docker-compose.yml` 左邊的主機埠,並同步修改 `DATABASE_URL`。

## CI
前後端各有獨立的 GitHub Actions 檔案,**只改前端時不會跑後端,反之亦然**(只有對應資料夾或自己的工作流程檔有變動才觸發)。推到 `main`/`master` 或開 Pull Request 時執行。

| 檔案 | 觸發範圍 | 內容 |
| --- | --- | --- |
| `.github/workflows/ci-backend.yml` | `backend/**` | 安裝套件 → `ruff check` → 語法編譯 → 以 PostgreSQL 服務實際啟動,驗證建表、展示資料、登入、權限與列表 API |
| `.github/workflows/ci-frontend.yml` | `frontend/**` | `npm ci` → `npm run lint` → `npm run build`(含型別檢查) |

注意:只改根目錄文件(如 README、規格書)不會觸發任何 CI。

本機想先跑同樣的檢查:
```
cd backend && pip install -r requirements-dev.txt && ruff check app
cd frontend && npm run lint && npm run build
```

## 部署注意
正式環境的 compose 不要對外開資料庫埠,後端以服務名稱連線(`@db:5432`)。
