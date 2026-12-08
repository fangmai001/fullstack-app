# fullstack-app

給朋友用的小型網站。前端 Vite（JS），後端 FastAPI（Python），部署在單台 VPS，用 Docker Compose 管理。

## 架構

```
瀏覽器 ── https://example.com ──▶ caddy（80/443，自動 HTTPS）
   │                               ├─ /        → 前端靜態檔（build 後打包進 caddy image）
   │                               └─ /api/*   → backend:8000 ──▶ db:5432（PostgreSQL）
   │                                                 │
   │                                                 └─ 簽發 presigned URL
   └──── 直接上傳 / 下載檔案 ────▶ Cloudflare R2（物件儲存）
```

- 只有 `caddy` 對外開 port，`backend` 與 `db` 只在 Compose 內部網路。
- 前後端同網域，前端一律用相對路徑呼叫 `/api`，不處理 CORS。
- 後端所有路由掛在 `/api` 底下。
- 檔案不經過後端，瀏覽器直接與 R2 傳輸，後端只負責權限檢查與簽發網址。

## 專案結構

```
fullstack-app/
├── frontend/              # Vite，Dockerfile 為 multi-stage（node build → caddy）
├── backend/               # FastAPI + Alembic
├── Caddyfile              # 正式環境（打包進 caddy image）
├── Caddyfile.dev          # 本機開發：/ 轉給 Vite dev server
├── compose.yaml           # 正式環境設定
├── compose.override.yaml  # 本機開發：熱重載、開放 db port
├── scripts/               # 備份、同步、cron 範例
├── .env.example
└── README.md
```

## 環境變數

| 變數 | 必填 | 說明 |
|---|---|---|
| `DOMAIN` | ✓ | 對外網域，Caddy 依此申請憑證；本機用 `localhost` |
| `APP_ENV` | | `development` / `production`，預設 `development` |
| `POSTGRES_USER` | ✓ | 資料庫使用者 |
| `POSTGRES_PASSWORD` | ✓ | 資料庫密碼 |
| `POSTGRES_DB` | ✓ | 資料庫名稱 |
| `DATABASE_URL` | ✓ | 後端連線字串，host 為 `db` |
| `GOOGLE_CLIENT_ID` | ✓ | Google OAuth 用戶端 ID |
| `GOOGLE_CLIENT_SECRET` | ✓ | Google OAuth 用戶端密鑰 |
| `ALLOWED_EMAILS` | | 允許登入的 Email 白名單（逗號分隔），空白表示不限制 |
| `R2_ACCOUNT_ID` | ✓ | Cloudflare 帳號 ID |
| `R2_ACCESS_KEY_ID` | ✓ | R2 API 金鑰 |
| `R2_SECRET_ACCESS_KEY` | ✓ | R2 API 密鑰 |
| `R2_BUCKET` | ✓ | Bucket 名稱 |
| `UPLOAD_MAX_MB` | | 單檔上限，預設 `20` |
| `R2_BACKUP_BUCKET` | | 備份同步的 bucket，預設 `fullstack-app-backup` |
| `DB_PORT` | | 本機開發時 db 對外 port，預設 `5432`（被占用時改 `5433`） |

`.env` 不進 git。正式環境的值另外保存在密碼管理器。
本機開發建議另開一個 R2 bucket 與 Google OAuth 用戶端，不要和正式環境共用。

## 登入

- **方式**：Google 登入（OAuth），不自行保存密碼。
- **流程**：`/api/auth/login` 導向 Google → `/api/auth/callback` 驗證後建立 session → 導回前端。
- **Session**：存在 PostgreSQL `sessions` 表，瀏覽器只拿到 session ID cookie：
  `HttpOnly; Secure; SameSite=Lax; Path=/`，有效期 30 天。
- **CSRF**：會改變資料的 API（POST / PUT / PATCH / DELETE）要求帶 `X-Requested-With` header。
- **登出**：`POST /api/auth/logout`，刪除資料庫中的 session。
- **前端**：
  - `GET /api/auth/me` 取得目前使用者。
  - 路由守衛：沒登入就導向登入頁。
  - API 回 401 時統一導回登入頁。
- **Google Cloud Console 設定**：Authorized redirect URI 要加 `https://<DOMAIN>/api/auth/callback`，本機另加 `http://localhost/api/auth/callback`。

## 檔案上傳

檔案存在 Cloudflare R2，資料庫只存 metadata（`files` 表：UUID、原始檔名、類型、大小、擁有者）。

- **上傳流程**：
  1. 前端 `POST /api/files` 送出檔名、類型、大小。
  2. 後端檢查權限與大小上限，以 UUID 作為物件 key，回傳 presigned PUT URL（10 分鐘有效）。
  3. 前端直接 PUT 到 R2。
  4. 前端 `POST /api/files/{id}/complete`，後端確認物件存在，標記為完成。
- **下載**：`GET /api/files/{id}` 檢查權限後，回傳 presigned GET URL（5 分鐘有效），並帶 `Content-Disposition: attachment`。
- **安全**：
  - 物件 key 一律用 UUID，原始檔名只存資料庫。
  - 檔案類型用白名單，完成上傳時讀檔頭確認，不只看副檔名。
  - Bucket 不公開，所有存取都經過 presigned URL。
- **R2 Bucket CORS**：允許 `https://<DOMAIN>`（本機 bucket 允許 `http://localhost`）的 `PUT`、`GET`，沒設定的話瀏覽器會擋掉直傳。
- **允許類型**：JPEG、PNG、GIF、WebP、PDF（`backend/app/storage.py` 的 `ALLOWED_TYPES`）。
- **清理**：每日排程刪除超過 24 小時仍未完成上傳的紀錄與物件（`python -m app.cleanup`，同時清除過期 session；排程見 `scripts/crontab.example`）。

## 筆記

純文字筆記，存在 PostgreSQL `notes` 表（不經過 R2），每人可建立多則，只看得到自己的。

- **API**：`GET/POST /api/notes`、`GET/PUT/DELETE /api/notes/{id}`。列表只回前 100 字預覽。
- **前端**：首頁「我的筆記」列出各則；點進 `/notes/{id}` 編輯，停止輸入 1 秒自動保存，`Ctrl+S` 立即保存，未保存時關閉頁面會提醒。
- **衝突處理**：`PUT` 須帶上次取得的 `updated_at`，與資料庫不同（例如另一個分頁改過）回 `409`，前端停止保存並提示重新整理，不會互相覆蓋。
- **上限**：標題 200 字、內文 100,000 字。

## 開發

```bash
cp .env.example .env          # 填入 Google OAuth 與 R2 的值
docker compose up --build
docker compose exec backend alembic upgrade head   # 第一次啟動或有新 migration 時
```

`http://localhost`。override 會自動載入：前後端熱重載、db 開放 `5432`（僅 127.0.0.1）方便用 GUI 工具連線。
開發時 API 文件在 `http://localhost/api/docs`（正式環境關閉）。

## 部署

正式環境**一定要加 `-f compose.yaml`**，避免載入 override。

```bash
git pull
docker compose -f compose.yaml up -d --build
docker compose -f compose.yaml exec backend alembic upgrade head
```

部署後確認：`curl https://example.com/api/health` 回 `{"status":"ok"}`。

### 反向代理設定

Uvicorn 啟動參數加上 `--proxy-headers --forwarded-allow-ips=<caddy 所在網段>`（已設定：compose 網段固定為 `172.30.0.0/24`，透過 `FORWARDED_ALLOW_IPS` 環境變數傳入），讓後端拿到使用者的真實 IP 與 HTTPS 協定。沒設定的話，OAuth callback 網址和 log 裡的 IP 都會錯。

## 資料庫 Migration

使用 Alembic，migration 檔放在 `backend/alembic/versions/`。

```bash
# 本機修改 model 後產生 migration，review 後再 commit
docker compose exec backend alembic revision --autogenerate -m "說明"
docker compose exec backend alembic upgrade head
```

- 部署時先 build、再跑 `upgrade head`。
- 有破壞性變更（刪欄位、改型別）時，先手動備份一次再部署。

## Health Check

`GET /api/health` → `200 {"status":"ok"}`，會檢查資料庫連線。
UptimeRobot 每 5 分鐘打一次，失敗寄信通知。

## 備份

- **資料庫**：每日 03:00 cron 執行 `pg_dump -Fc`，存於主機 `~/backups/`，保留 14 天；每週同步到 R2 另一個 bucket（`fullstack-app-backup`）。
  腳本為 `scripts/backup.sh`、`scripts/backup-sync.sh`，cron 設定照 `scripts/crontab.example` 加入 `crontab -e`。
- **檔案**：存在 R2，不隨主機遺失。開啟 bucket 的物件版本控制或定期複製到備份 bucket，防止誤刪。
- **還原**：`pg_restore -d <db> --clean <dump檔>`。每季演練一次，可還原到本機環境驗證。

## Logging

所有服務設定 Docker `json-file` log driver，`max-size: 10m`、`max-file: 3`，避免 log 塞滿磁碟。

## 基礎設施

| 項目 | 資訊 |
|---|---|
| 主機 | AWS Lightsail，東京，Ubuntu 24.04，1 GB RAM + 2 GB swap |
| 靜態 IP | `<IP>` |
| SSH | `ssh ubuntu@<IP>`，僅允許金鑰登入 |
| 防火牆 | Lightsail 與 ufw：只開 22 / 80 / 443 |
| 網域 / DNS | `<網域商>`，A 記錄指向靜態 IP |
| 物件儲存 | Cloudflare R2，帳號 `<帳號>`，bucket：`fullstack-app`、`fullstack-app-backup` |
| OAuth | Google Cloud 專案 `<專案名稱>` |
| 帳號 | AWS 帳號 `<帳號>`，已設 Budgets 警報 |
| 監控 | UptimeRobot `<帳號>` |
