# AI 交接紀錄

給接手的 AI 看的簡短狀態說明。**開始工作前先讀這份;完成一段工作後更新它。** 規格以 `AI agent 報價系統設計文件.md` 為準,這份只記「現況、決策、陷阱」。

最後更新:2026-12-17(CI 已拆成前後端兩個檔案)

## 現況
- **第一階段(手動流程)已完成**:登入與三種角色、商品與客戶、每日抓價、新增報價單、審核、狀態切換、Email 通知、系統管理。
- **第二階段(AI 聊天自動報價)尚未開始**:`/api/chat`、Claude 工具(`search_products`、`search_customers`、`create_order`、`get_today_prices`、`get_order`)都還沒做。
- GitHub:`yoyo6140/metal-quote-agent`,`main` 已推送(2026-12-17 已改寫歷史移除舊 commit 的 Claude 共同作者並強制推送,commit 編號因此改變;本機備份分支 `backup-before-rewrite` 可刪);CI 分成 `.github/workflows/ci-backend.yml` 與 `ci-frontend.yml`(用 paths 篩選,只改一邊不會跑另一邊),**尚未確認在 GitHub 上實際跑過**(後端用 Python 3.14)。
- 未 commit 的改動以 `git status` 為準。

## 技術與啟動
- 後端 FastAPI + SQLAlchemy 2 + PostgreSQL;前端 React + Vite + TypeScript + Tailwind v4 + shadcn/ui(base-ui 版,不是 Radix)。
- 資料庫 `docker compose up -d`,**主機埠 5455**(容器內 5432)。正式環境資料庫不對外開埠。
- 後端 `cd backend && python -m uvicorn app.main:app --port 8000`;前端 `cd frontend && npm run dev`(5173,`API_TARGET` 可改代理目標)。
- 展示帳號(密碼 `demo1234`):帳號 `admin`、`manager`、`sales`。完整步驟見各層 README。

## 已確定的設計決策(都是使用者拍板)
- **報價與訂單是同一張單**(`orders` / `order_items`,沒有 quotes 表)。流程:待報價 → 待審核 → 已下單 → 生產中 → 已出貨(終點,已移除「已交付」狀態);另有已拒絕、已取消兩個終點。
  - 業務手動按「確認要買」送審;經理核可即下單;拒絕要填原因且是終點。
  - 待報價、待審核可改單價與數量,核可後鎖定。已出貨後不可取消。新增單據時就要選客戶。
- **帳號與信箱分開**:`users.username` 是登入帳號,`email` 選填、只用來收通知。
- **商品配料直接記公克數**(`product_materials.grams` = 1 件用幾公克),沒有「每件重量」和「比例」。
- **匯率寫死 1 美元 = 30 新台幣**(`services/prices.py` 的 `USD_TWD`),沒有設定入口。
- 金額只在後端 `services/pricing.py` 計算,Decimal + ROUND_HALF_UP;sales 的回傳資料不含成本與毛利(`serializers.py`)。
- **帳號管理權限階層**(`routers/users.py` 的 `MANAGEABLE`,前端 `api.ts` 的 `manageable` 要同步):admin 只能新增/編輯/刪除經理與業務,**不能新增 admin**,也不能編輯其他 admin 與自己;manager 只能管理業務(「系統管理」只看到「使用者」分頁,看不到價格/商品/規則);sales 看不到「系統管理」。改角色時,目標角色也要在可管理範圍內(不能升級成 admin)。admin 看得到全部使用者列(admin 列僅供檢視),manager 只看到業務。唯一的 admin 是種子帳號。
- **總覽頁**(`/overview`,登入後預設頁):當月訂單數與總金額(只算已下單以後的單據,以建立日期的台灣時間月份計)、四張狀態卡(待審核/已下單/生產中/已出貨)、通知一覽(取 `order_status_logs`,每頁 10 筆)。後端 `routers/overview.py`,前端 `pages/Overview.tsx`;業務只看到自己的單據。尚未實機驗證(僅 build 通過)。
- **通知已讀/未讀**:新表 `notification_reads`(user_id, log_id,新表由 `create_all` 自動建,不需 ALTER)。未讀 = 自己看得到、沒已讀紀錄、且不是自己做的操作。總覽通知列未讀有紅點、整列點擊即已讀;右上角鈴鐺(`components/NotificationBell.tsx`)顯示未讀數與最新 5 筆,每 30 秒輪詢,點項目標已讀並進該單。API:`GET /api/overview/notifications[/unread]`、`POST /api/overview/notifications/{id}/read`。未實機驗證。
- 介面:確認/刪除/取消/核可/送審/切換狀態/覆蓋價格一律彈窗確認(`components/confirm.tsx` 的 `useConfirm`);新增、編輯使用者與商品用彈窗;訂單列表每頁 12 筆,有搜尋、日期區間、狀態篩選;價格走勢圖已移除(後端 history API 保留);登入頁可顯示密碼;按鈕統一手指游標。

## 待決與未做
- 鐵、鎢模擬價:規格是「基準價 × (1 ± 1.5%)」,程式目前是從前一天價格隨機漫步,**兩者不一致,等使用者決定**。
- 待報價的單目前不能取消,沒成交的報價會一直停著,**等使用者決定**。
- 規格書裡兩張圖(系統架構、單據狀態)是圖片,狀態圖仍是舊流程,需使用者重畫。
- 價格來源 gold-api.com 上線前要確認授權。

## 陷阱(踩過的)
- **沒有 migration 工具**,只用 `create_all`,它不會改既有資料表。改欄位時要手動 `ALTER`(已做過:`users.username`、`product_materials.grams`、刪 `products.unit_weight_g`、合併報價與訂單表)。
- 使用者常自己開著前後端。**程式碼改了但他們的後端沒重啟,會出現前端空白或 API 格式不符**;驗證請另開埠(後端 8001、前端 5174 加 `--bypass-lock`),且**只停自己啟動的程序**,不要動使用者的 8000/5173。
- 驗證完要清掉自己建的測試單,不要動使用者自己建立的資料。
- shadcn CLI 的坑:會把冷門套件 `cn` 加回 `package.json`(應改用 `clsx` + `tailwind-merge` 的 `@/lib/utils`);因為 tsconfig 沒有 `baseUrl`,有時會把檔案建在 `frontend/@/` 這個錯誤資料夾,要搬回 `src/` 並刪掉。
- Windows:cmd 不吃 `.venv/Scripts/python` 這種斜線路徑,啟用虛擬環境後直接用 `python`。Git Bash 的 curl 直接帶中文 JSON 會編碼錯誤,測試請用 Python 送請求並設 `PYTHONUTF8=1`。
- `.env` 類檔案不要讀、不要改(使用者權限規則禁止);範例在 `backend/.env.example`。

## 檢查指令
- 後端:`cd backend && ruff check app`(`ruff.toml` 只開真正的錯誤)。
- 前端:`cd frontend && npm run lint && npm run build`。
