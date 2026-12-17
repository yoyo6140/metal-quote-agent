# 前端(React + Vite + TypeScript + Tailwind)

## 啟動
```
cd frontend
npm install
npm run dev
```
開啟 http://localhost:5173

- 需要先啟動後端(預設 http://localhost:8000),開發模式下 `/api` 會由 Vite 代理過去(設定在 `vite.config.ts`)。
- 展示帳號:`admin@demo.com`、`manager@demo.com`、`sales@demo.com`,密碼皆為 `demo1234`。

## 其他指令
| 指令 | 用途 |
| --- | --- |
| `npm run build` | 型別檢查並打包到 `dist/` |
| `npm run preview` | 預覽打包結果 |
| `npm run lint` | 程式碼檢查 |

## 目錄
- `src/api.ts`:API 呼叫與格式化工具
- `src/auth.tsx`:登入狀態
- `src/ui.tsx`:共用元件與樣式
- `src/pages/`:各頁面(報價、訂單、客戶、金屬價格、系統管理)

## 部署
`npm run build` 產生的 `dist/` 是純靜態檔,由網頁伺服器提供,並把 `/api` 反向代理到後端。
