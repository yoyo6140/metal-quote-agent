# metal-quote-agent
AI Agent報價系統 會每日自動抓取最新金屬資料 然後透過對話 產生新的報價單

設計文件:`AI agent 報價系統設計文件.md`。目前完成第一階段(手動流程),第二階段(AI 聊天報價)尚未開始。

## 前置需求
- Docker(跑 PostgreSQL)
- Python 3.12 以上
- Node.js 20 以上

## 本機啟動
依序開三個終端機,都從專案根目錄出發。

### 1. 資料庫
```
docker compose up -d
```
PostgreSQL 在主機埠 **5455**(容器內 5432),帳號/密碼/資料庫皆為 `mqa`。資料存在 Docker volume,關掉容器不會遺失。

### 2. 後端(http://localhost:8000)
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
- 第一次啟動會自動建立資料表、寫入展示資料(商品、客戶、三個帳號),並抓一次今日金屬價格。
- 之後每天 09:00、12:00、17:00(台灣時間)自動更新價格。
- API 文件:http://localhost:8000/docs

### 3. 前端(http://localhost:5173)
```
cd frontend
npm install
npm run dev
```
開發模式下 `/api` 會自動代理到後端 8000 埠。

## 展示帳號
密碼皆為 `demo1234`

| 角色 | 帳號(登入用) |
| --- | --- |
| 主管 admin | `admin` |
| 經理 manager | `manager` |
| 業務 sales | `sales` |

## 設定(選用)
不設定也能跑,預設值已寫在 `backend/app/config.py`。要自訂時,複製 `backend/.env.example` 成 `backend/` 底下的環境設定檔再修改,或直接設定同名環境變數:

| 變數 | 說明 |
| --- | --- |
| `DATABASE_URL` | 資料庫連線字串 |
| `JWT_SECRET` | 登入 token 簽章密鑰,正式環境務必更換 |
| `CORS_ORIGINS` | 允許的前端網址,逗號分隔 |
| `SMTP_USER`、`SMTP_PASSWORD` | Gmail 信箱與應用程式密碼;留空則不寄信,只寫 log |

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
