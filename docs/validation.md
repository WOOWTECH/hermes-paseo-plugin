# Hermes Paseo 驗收紀錄

## 0.1.5-rc.5：關閉方向放寬與 HA Ingress 證明（2026-12-23，HAOS 測試機）

測試機：HAOS 18.1、HA 2026.12.2、Supervisor 2026.12.4，搭配 add-on `0.1.19-candidate.4e8c774`（內附本版 `host/` 四檔，與 `f2867ffb` 逐位元相同）。瀏覽器用 `http://haos32.test`（非 https、非 localhost），`paseo_ingress_url` 留空。

| 項目 | 結果 |
|---|---|
| 非可信來源 | 184 筆相關請求帶 `Sec-Fetch-Site` 的 0 筆；頂層與 Ingress iframe 的 `isSecureContext` 都是 false |
| 原生 Disable／Delete（rc.4 與 rc.5 各一次） | 200；之後列表顯示停用、刪除後列表沒有這個插件 |
| rc.5「停止服務」 | 200，daemon 停止，15 秒內沒有被拉起 |
| rc.5 配對 | 按鈕停用，畫面點名 `paseo_ingress_url` 並顯示目前網址 |
| 偽造請求 | 跨站 401、同站異埠 403，之後插件仍在執行；頁面自加的證明標頭被 nginx 覆蓋（Disable 200） |
| 備份不含 runtime | 兩份候選部分備份 runtime 0 項、連結 0 |

單元測試新增 `tests/restore-without-runtime.test.mjs`（還原後重裝 runtime、配對與設定保留；沒網路時失敗乾淨、之後可恢復）。CI 的「Locked dependency audit」因 `hono 4.13.16` 的 GHSA-fchq-xxfc-3c5m（2026-12-22 公告，低風險，只影響 Lambda 轉接器）顯示失敗；以 lockfile 找出依賴 hono 的套件（含 `@hono/node-server`、`@modelcontextprotocol/sdk`、`@anthropic-ai/claude-agent-sdk`），連同 `@getpaseo/server`、`@getpaseo/cli` 下載原始碼檢查，都沒有引用 `hono/aws-lambda` 或 `hono/lambda-edge`。負責人 2026-12-23 同意只放行這一個公告：audit 步驟改跑 `node tests/audit-allowlist.mjs runtime`（npm audit JSON；只容許 hono 上的 GHSA-fchq-xxfc-3c5m 及只經由 hono 繼承的套件，2027-01-31 到期，其他公告照常失敗；`tests/audit-allowlist.test.mjs` 9 項，含從含空白／中文路徑執行的 CLI 退出碼）。換 hono 版本另出一版。

## 0.1.5-rc.2：安全 runtime 與停止前準備（2026-11-26，本機）

基於 Step1 `d63578d`；runtime／橋接／UI 核心檢查點為 `3e034d4`。Paseo 維持 **0.11.2**，Hermes 的 `extends: acp` provider 與模型／mode 程式碼不變，目標相容版本仍為 Hermes **0.22.5**。只更新 `hono 4.13.13 → 4.13.16` 與 `@hono/node-server 2.1.4 → 2.1.6`；lock diff 沒有其他套件變更。新 revision 為 `0.11.2-r3-523d451cc096`，完整 manifest hash 見[維運文件](operations.zh-TW.md#paas-自動更新器與本版)。

本機 Linux、UID 1000、Node **22.23.3**、Python **3.11.2**，結果如下：

| 驗證 | 結果與範圍 |
|---|---|
| `node --test tests/*.test.mjs` | **235/235 通過**（最終完整重跑）；涵蓋既有 opt-in、Smart patch、ACP 模型保護、鎖、relay、UI 回歸，以及程序使用相對 runtime 路徑時保守保留目錄。 |
| `python -m unittest discover -s tests -p 'test_*.py'` | **120/120 通過**；新增準備失敗保留 serving phase、8 次退避上限、立即重試、嚴格布林 installed、明確停止及停止排隊等測試。 |
| React／Chromium | 全部情境通過，包含準備失敗／低空間／立即重試及原有 opt-in 流程；Playwright **1.64.1**，現有 Chromium build **1234**（Chrome for Testing **151.0.7922.34**）。API 與官方 App 是本機 fixtures，無付費模型呼叫。 |
| `npm audit --omit=dev --prefix runtime` | **0 vulnerabilities**；兩份 manifest SHA-256 與審核 pair 一致。 |
| 原生 plugin-guard v11 | 以提供的 `scan_compare.py`、Hermes upstream 與 rc.9 基準，掃描乾淨候選原始碼樹及 `.mjs` 鏡像；**23 → 23，新增 0**，完整 signature 不變。不是實際 chart 更新器執行。 |
| chart 候選內容 gate | 協調者回報 chart **0.4.10**（`a81a2a2`）的實際 `validate_candidate` 對核心 `3e034d41ce8634ae4790098b02ab7d502f205cf3` 的乾淨 Git archive 與 rc.9 比較通過；`runtime_changed: true`，host／capabilities／原生掃描（含 `.mjs`）gate 均通過。這是該固定 SHA 的內容檢查，未執行服務更新。 |
| 套件邊界 | `host/` 與 rc.9 沒有差異；`plugin.yaml` 僅 version 行改為 rc.2。沒有 0.17.4 設定正規化、`CONFIG_INCOMPATIBLE` 或內建 Hermes provider 遷移。 |

**安裝驗證**：在本 worktree 的隔離資料目錄，以 UID 1000 執行真實 `node bin/control.mjs prepare`（真實 npm 下載），退出 0、`installed: true`；CLI／server 都是 0.11.2，Hono 套件版本符合上表。再次準備成功，receipt 的 mtime 不變，`.npm-cache` 已移除，glibc 的 musl SDK 目錄皆已移除；磁碟使用約 **565 MiB**。沒有建立 daemon home、沒有套品牌補丁、沒有啟動真實 daemon。這是單一 x64 安裝結果，不是其他架構的容量保證。

**升級／清理測試**：使用活著的本機 stand-in supervisor 與標記呼叫來源的 0.11.2 lifecycle fixtures，確認 r3 準備前後 status／chat／stop 都使用確切 r2 模組；同版本不足以授權未知 revision、錯誤 receipt 或符號連結。準備不改 config（包含壞 JSON）、server ID、金鑰、選定標的，不做 config migration。失敗安裝、timeout、空間不足、快取清理與乾淨重試均通過。r1 只在新 daemon 可連線後清理；活著的同 UID 使用者、未知／未來／連結目錄保留，r2 永遠保留供回滾。

**混合 UID 邊界**：測試用程序表 fixture 明確包含另一 UID 的 root／s6 類程序，驗證先判 UID、跳過它的不可讀 metadata，失敗安裝可清理並重試；同 UID metadata 不可讀仍拒絕清理。真實安裝及失敗重試測試都以非 root UID 1000 執行，但本機 PID namespace 只有 UID 1000，所以**沒有宣稱已在真實混合 UID HA／PaaS 容器驗收**。

重現方式（所有暫存寫入 worktree 內）：

```bash
mkdir -p artifacts/tmp
TMPDIR="$PWD/artifacts/tmp" node --test tests/*.test.mjs
TMPDIR="$PWD/artifacts/tmp" PYTHONDONTWRITEBYTECODE=1 /data/pi-agent/home/work/hermes-validation-1126-venv/bin/python -m unittest discover -s tests -p 'test_*.py'
node --check dashboard/dist/index.js
npm audit --omit=dev --prefix runtime --cache "$PWD/artifacts/npm-cache"
```

本次只提交本機分支；**未推送、合併、打 tag、發 Release 或改動服務／叢集**。chart **0.4.10** 必須放行這個完整 manifest pair，並在舊 daemon 停止前驗證候選 `prepare` 的退出碼與嚴格 `installed === true`（不要求 `configCheck`）。仍須由獨立沙盒／chart 工作完成真實 Hermes 0.22.5 對話、升級／回滾及 rollout 驗收；下方 Step1／rc.9 歷史實測不能當成 rc.2 live 驗收。

## 歷史 0.1.5-rc.1：連線標的（Paseo、Woowtech Smart、Apporo Smart）

本版讓 Dashboard 選擇 daemon 使用的 relay 與網頁 App，預設仍是 Paseo。**不更動 daemon（仍是 Paseo 0.11.2），也不更動 runtime 鎖定檔**：`runtime/`、`host/`、`bin/` 與 0.1.4-rc.9 位元組相同，`plugin.yaml` 只改 `version` 行（歷史 Step1：`git diff 1101a5d d63578d --stat` 可重現）。

自動測試（2026-11-25，本機 Node 22.23.3、Python 3.12 與 3.11）：Node 162 項、Python 112 項全數通過；`node --check dashboard/dist/index.js` 通過。React／Chromium 瀏覽器測試（本機 Playwright 1.62.0 與 Chromium 1255，不是 CI 鎖定的 1.64.1）全部情境通過，新增「儲存標的後等待套用、停止再恢復、產生並開啟 Woowtech Smart 配對連結（opener 與 referrer 為空）」「未儲存的選擇在頁面輪詢後仍保留」「舊後端沒有標的欄位時維持僅 Paseo」；API 與官方網頁皆為本機模擬。三份標的表（Node、Python 橋接、Dashboard）有一致性測試，並以改動任一欄位證明測試會失敗。

Hermes 原生安全掃描：以 Hermes v0.22.5 的 plugin-guard v11（含 `.mjs` 鏡像）模擬更新器的 `scan_signature` 比對（候選版減基準版）：rc.9 與本版都是 23 項，新增 0 項；`public_pair` 沿用 rc.9 被標記的那一行原文。這是比對方式的模擬，不是 PaaS 更新器本身的執行結果。

**真實 daemon 煙霧測試**（隔離的 HOME／Hermes 目錄／TMPDIR，假的 `claude`／`codex`／`pi`／`hermes` 指令一律失敗，沒有模型流量；`npm ci` 與各 relay 主機為真實連線）共 155 項檢查全部通過，三個情境：

1. **全新安裝**（69 項）。新程式碼首次啟動即在 daemon 出現前補丁 runtime（`npm ci` 一次）；每個標的（Paseo、Woowtech Smart、Apporo Smart，依序切換並切回）都確認：`config.json` 的 app、relay（endpoint、publicEndpoint、`useTls`、`publicUseTls` 明確為 true）與 CORS 正確、`webUi.enabled` 為 true；寫出的設定通過**該 runtime 真實的 0.11.2 嚴格設定檔檢查**，且把 `requireProtectedSecurity` 加進去會被它拒絕（所以不寫是對的）；執行中的 daemon 回報該標的的 relay；daemon 環境帶 `HERMES_PASEO_CONNECTION_TARGET`、沒有 `PASEO_` 的 relay／App 設定；以 0.11.2 的官方用戶端讀回的 `server_info` 握手帶有 `brand: {id, name}`（paseo／woowtech／apporo 各自正確）；配對連結是該標的的網頁 App、路徑 `/`，Python 橋接同樣只放行這一個；磁碟上沒有配對邀請；對各標的自己的 relay 做端到端 relay 檢查（DNS 解析紀錄只出現該標的的 relay 主機）通過；待套用期間 `pair` 與 `relay` 回報 `CONFIGURATION_PENDING`；server ID 與金鑰的雜湊在所有切換中不變。
2. **從 rc.9 升級**（71 項）。rc.9 自己安裝並啟動 daemon（`npm ci` 一次、握手沒有品牌）後，新程式碼：讀到執行中的舊 daemon（running、reachable、視為 Paseo、沒有待套用），舊 daemon 照常配對；再按「啟動」時同一個 supervisor、沒有重啟、沒有 `npm ci`、安裝紀錄與 `websocket-server.js` 都沒動，也沒有替它寫入不能即時重載的 relay 設定；選 Woowtech Smart 後待套用、舊 daemon 的握手仍沒有品牌、`pair`／`relay` 被拒、再按「啟動」只回報 `restart_required`；rc.9 留下的 `pairing.private.json`（含邀請）在新版啟用時被刪除。停止 → 啟動後：**同一個 release 目錄就地補丁、`npm ci` 仍只有那一次**、設定套用、握手帶 `woowtech`、server ID 與金鑰不變、relay 檢查通過；Apporo Smart 與 Paseo 各再走一遍。
3. **回滾**（15 項）。rc.9 套在已補丁的 runtime 上：判定就緒、不重新安裝、能啟動，握手品牌是預設的 `paseo`，配對 Paseo 正常；新程式碼套用 Apporo Smart 後 rc.9 能啟動但**拒絕該 Smart 配對連結**（`PAIRING_ORIGIN_INVALID`），與文件所述一致；切回 Paseo 後 rc.9 又能配對；server ID 與金鑰全程不變。

結束時沒有任何程序或暫存目錄指向測試用的 HOME，暫存目錄已刪除。

**沒有驗證的項目**

- **沒有做真實 Hermes 0.22.5 的對話回歸**（`chat`／`continue` 經插件到真實 `hermes acp`）。那需要從 PyPI 安裝 Hermes，而這次的網路只准用於 npm 與各 relay 主機；改用本機 uv 快取離線安裝 Hermes v0.22.5（`uv sync --frozen --offline --extra acp`）也失敗，快取沒有它鎖定的 wheel（`nemo-relay`、`pillow` 等），所以沒有做。補丁只在握手多加一個欄位，daemon 其餘檔案、ACP 供應者設定與對話程式碼都與 rc.9 相同，但這是推論，不是對話測試。
- 沒有從真實瀏覽器用 Woowtech／Apporo Smart 的網頁 App 完成配對與對話；已驗證的是 daemon 握手帶品牌、配對連結的形狀，以及經各標的真實 relay 的端到端連線（官方 CLI 用戶端）。
- 沒有執行 PaaS 更新器本身、HA add-on 映像或正式 Dashboard 的原生更新。
- **本版不能發佈成 Release。** `npm audit --omit=dev --prefix runtime` 目前回報 2 項 moderate（`hono` 4.13.13、`@hono/node-server` 2.1.4 的上游新公告；對 rc.9 的檔案樹結果相同，鎖定檔位元組相同），CI 的 `Locked dependency audit` 因此是紅燈，`main` 最近兩次每週排程也一樣。PaaS 更新器（chart 0.4.9）取版本最高的已發布 Release，不看 pre-release 旗標，`v0.1.5-rc.1` 高於 rc.9；它要求五項檢查全綠，否則在 `record_failure` 之前就以 `release_checks_not_green` 失敗，沒有重試上限，所以每台服務的每日 Job 與 `probe` 每天失敗，什麼都不安裝。較低的 tag 贏不了它，修稽核需要更新鎖定檔（會被 `dependency_manifest_changed` 擋下，要走 chart 配合的另一條流程），只推 tag 更新器看不到。因此在稽核轉綠且 chart 允許新鎖定檔之前只推 tag、不發佈 Release，用 `hermes plugins install … --ref <sha> --force --enable` 在專用服務試用；細節見[維運文件](operations.zh-TW.md#paas-自動更新器與本版)。
- 只在 Linux 測試。

## 0.1.4-rc.6：官方 relay 迴路自我驗證

`relayVerified` 在 rc.5 以前是保留欄位：程式只讀取、從不寫入，所以永遠是 `false`，與 relay 是否可用無關。rc.6 補上實際驗證：`control.mjs relay`（Dashboard API `POST /relay`；Dashboard 的啟動流程在 daemon 就緒後會自動檢查，從未驗證或上次成功已超過 24 小時才再做）用剛產生的配對邀請，從本機以官方 Paseo 用戶端經 `relay.paseo.sh` 連回同一個 daemon，完成端對端加密握手並讀取 daemon 狀態。成功寫入 `relayVerified: true` 與 `relayVerifiedAt`；失敗寫入 `false` 並回傳 `RELAY_UNVERIFIED`。

- 邀請等同存取憑證，只存在記憶體，不寫入狀態檔、日誌或回應。
- 驗證涵蓋出站連線、官方 relay 轉送與加密握手；不代替瀏覽器配對、模型對話或手機網路的實測。
- 結果是單次時間點，請看 `relayVerifiedAt`；relay 之後中斷不會自動把欄位改回 `false`，需要再執行一次。
- 2026-10-27 在 PaaS 兩台 Hermes（rc.5，以官方 CLI 用 pairing URL 做同一種連線）實測：兩台都在約 7 秒內經 relay 讀回 daemon 的 agent 清單。
- 2026-10-28 rc.6 經 PaaS 自動更新器（Hermes chart 0.4.3）從真實 GitHub pre-release 完成第一次自動安裝：先在專用測試服務，通過後才在使用中的服務；兩台各 12 項檢查全數通過。更新 Job 約 52–55 秒完成（`reload` → `verified`）；外掛為發佈的 commit `39775c4`，Plugin Doctor 正常、註冊的工具／掛鉤數與 rc.5 相同（6／1）；更新帳本記錄上一版 rc.5，沒有待處理或失敗項目；Pod 沒有重啟，Paseo daemon 以新程式碼重啟、Dashboard 重載後恢復；rc.6 自己的 relay 檢查約 6 秒經 `relay.paseo.sh` 通過（兩台 `relayVerified` 皆為 `true`）；第二次執行更新器回報 `unchanged`。
- 同一次實測的限制：更新並重載 Dashboard 後約一分半鐘內沒有觀察到自動的 relay 檢查（原本為 `false` 的使用中服務維持 `false`，直到手動執行 `control.mjs relay`）。自動檢查掛在使用者開啟 Paseo 頁面所觸發的啟動流程上，Pod 重啟或自動更新不會觸發。

## 0.1.4-rc.5：Hermes 模型選擇防護

插件發起的 Hermes 驗收、建立對話及續聊會在送出訊息前核對代理回報的實際模型；不一致或沒有可靠回報時返回 `MODEL_SELECTION_UNAVAILABLE`。模型清單只代表可選項，不保證切換成功。這項檢查只覆蓋插件的呼叫路徑；使用者直接在 Paseo Web 建立的對話仍須核對實際模型。Node 89 項、Python 81 項與本機 Chromium 介面測試通過；此處不宣稱遠端配對或所有模型對話均已驗收。

## 最新：HA 官方商店 0.1.11 續測通過

隔離 HAOS 上的八輪真實對話全部通過，包含新舊 DeepSeek 對話、Xiaomi 切換、冷啟動、官方商店全新安裝／配對與附件，以及加密備份還原後續聊。首次使用需先 Add project，已補入教學。詳見 [HA 實機驗收與證據](ha-acceptance-20261026.zh-TW.md)。原 PaaS 訂閱的待重測項目保留如下，不能用 HA 的成功代替。

## 歷史：2026-10-26 PaaS 官方 Paseo Web 詳細測試

已新增 [完整 Web 測試矩陣、問題原因與重測步驟](web-acceptance-20261026.zh-TW.md)。Web 0.13.0／daemon 0.11.2 下，新裝置配對、兩模型文字對話、三種模式實際套用、中止後續聊、雙裝置並行、手機模擬、斷線保留草稿／重送、改名、搜尋及歸檔操作通過。

**最新未完成項目：** 附件首測因 ACP 缺少檔案工具而失敗。使用者已明確核准並套用 `[file, hermes_paseo]`，新 ACP 實例載入 10 個工具，原生 handler 讀取同一附件及臨時檔案讀寫／修改／搜尋通過，CLI／其他配置不變。模型附件回覆與還原後續聊仍受前次訂閱供應商 HTTP 429 影響，需額度恢復後重測。下方歷史對話成功紀錄保留，不代表帳號目前仍有可用額度，也不取代這兩項重測。

## 0.1.4-rc.2：2026-10-25／26 專用服務實測

**最新重測結論：雲端模型的核心連線與對話驗收已通過，完整商業上線驗收仍有待辦。** 使用者已在專用 Hermes 完成 ChatGPT／Codex 訂閱授權；以該帳號可用的 `openai-codex:gpt-6.1-sol` 重跑官方 UI、原生工具及容器重建後的真實對話，結果如下。早期 0.8B 本機模型兩次冷啟動失敗仍保留，不能將更換模型後的成功視為該本機模型已修復。

核心插件實作沿用 `5ccff6f2b64f4c0761b70be98c2a60b9695a69b7`，已經從 Hermes 原生 Plugins 頁安裝到專用測試服務；0.1.4-rc.2 新增並行驗收工具、對應測試與維運文件，未更換 daemon／主機 adapter 核心。環境為 Hermes 0.22.5、Python 3.14.9、Node 26.12.1、Linux x64、s6、單一 profile、2 CPU／6 GiB RAM；受登入保護的 HTTPS Dashboard 經反向代理存取，使用本 repo 的主機 adapter。以下是此環境的證據，不代表所有 Hermes 映像或部署模板皆適用。

### 維運驗收追加：2026-10-25

| 項目 | 本輪實測結果與邊界 |
| --- | --- |
| 並行真實對話 | 以 `openai-codex:gpt-6.1-sol` 分兩輪、每輪三路並行，六段對話共十二次模型回覆全部通過；首輪與續聊均檢查新的 assistant cursor、自己的隨機代碼及其他對話的代碼未混入。所有 agent／工作區歸檔確認，無需人工清理；SDK 測試約 80.5 秒，含外部執行程序約 81.6 秒。這是有上限的小量測試，未證明最大容量。 |
| 第二個雲端模型 | 官方 Paseo 實際選取 `openai-codex:gpt-6-luna`，首輪與未重複提供代碼的記憶續聊通過並歸檔，約 29.3 秒。這是第二個模型的抽樣，其他模型與帳號額度狀態仍須個別驗收。 |
| 十分鐘狀態觀察 | 四路同時請求、每批後間隔五秒，約 602 秒完成 404 次已登入狀態請求，零錯誤、容器零重啟、cgroup 記憶體事件未增加。HTTP 中位數約 559 ms、p95 約 3399 ms、最大約 4993 ms；期間包含真實並行與模型切換。稀疏記憶體採樣起始約 1866 MiB、結束約 1587 MiB，採樣最高約 1890 MiB；不能代表瞬間峰值或洩漏檢測。這不是長期 soak、飽和負載或 SLA 驗收。 |
| 插件資料還原 | 停止並保存暫停意圖後，將 165 個持久檔案備份至另一個私人儲存位置，再從該備份替換原資料。checksum 全部一致，安裝／伺服器／配對金鑰身分保留，Origin 為 600。原對話記憶續聊通過；官方 Paseo 使用原配對再完成兩輪，約 30.3 秒。Hermes 原生帳號、session、runtime 及模型快取保留，因此不是完整主機災難復原。 |
| 可控跨節點搬移 | 僅調整專用 StatefulSet 的暫時排程條件，讓 PVC 在另一個健康節點重新掛載。無瀏覽器約 154.8 秒恢復；原身分／配對保留，官方 UI 首輪與記憶續聊通過。還原排程條件後約 94.9 秒再次恢復，兩個容器重啟計數均為 0。未模擬斷電、網路分割或強制磁碟卸載。 |
| Helm 模板修正 | 選用式、預設停用的 chart `0.4.0` 已發布至 Gitea Helm／OCI，完整倉庫 CI 通過；17 組 Hermes 測試包含新行為回歸 55 項。另修復共用 Console checker 的埠占用問題，新增 6 項回歸。兩個 channel 重新下載套件完全相同，26 個檔案 hash 符合驗證候選。2026-10-26 已透過 PaaS `.263` 的服務專用版本固定與原生 Redeploy 部署到測試服務，實際掛載及對話驗證通過；沒有更改全租戶模板。 |

新增可重複使用的 `tests/live-concurrency.mjs`，需要明確 `--run` 與模型 ID；預設三路，最多四路、兩輪、八段對話。建立與清理無法確認時保留私人復原紀錄，不重送可能計費的請求。首次實機執行在初始化發現 Node 26 對 CommonJS `ws` 模組的匯出格式不同，尚未呼叫模型即失敗；加入相容處理與實際 CommonJS namespace 回歸後，重新通過上述並行測試。這是新驗收工具的修正；插件 daemon 核心沿用前版，舊候選版 tag 保持不變。

本輪本機 Node 回歸 84 項、Python 回歸 70 項通過。備份範圍、復原順序與並行測試命令見 [維運與可重複驗收](operations.zh-TW.md)。

### 雲端模型授權後的實測

| 項目 | 最新結果 |
| --- | --- |
| 帳號與模型設定 | 由原生 Dashboard 啟動裝置授權，使用者本人完成確認；讀回 `openai-codex` 已登入，再以原生模型設定介面選用帳號清單建議的 `gpt-6.1-sol`。舊設定已私人備份；未複製本開發對話的登入憑證。 |
| 官方 Paseo UI | 重新啟動 Paseo 後，使用原配對裝置，選定雲端模型及 Default 模式；首輪正確回覆隨機代碼，續聊記住未再次完整提供的代碼，測試 agent／工作區均歸檔。整段約 31.7 秒。 |
| 背景驗收 | 提交約 0.22 秒回傳 202，重新整理沿用同一工作，Dashboard 重載與關閉提交瀏覽器後仍完成。後端結果明確記錄雲端模型、首輪／續聊通過，以及 agent／工作區歸檔。 |
| 原生模型調用工具 | 原生 Hermes 雲端模型實際呼叫一次 `paseo_status`；最終 assistant 回傳 prompt 沒有提供的初始化 ID，退出碼 0。沒有用工具輸出或畫面 echo 代替最終回覆判定。 |
| 六個原生 handler | status、models、真實 chat／continue、stop／start 全部重新通過；完成歸檔。start 為背景啟動，測試等待 reachable 後才判定成功。 |
| 冷啟動與授權持久保存 | 容器重建約 70.5 秒無瀏覽器自動恢復，原配對與模型登入保留，預設仍為雲端模型；已登記依賴環境、ACP 工具範圍與 Origin 私有權限均保留。官方 UI 再次選模型，首輪與記憶續聊通過並歸檔，整段約 30.4 秒。 |
| 模式與防護重驗 | 雲端模型的 Default、Accept edits、Don't ask 經正式 SDK 切換，讀回 `runtimeInfo.modeId` 與 `currentModeId` 確認生效，最後還原 Default 並歸檔測試資料；此切換測試沒有發送模型訊息。重建後的未登入 401、跨 Origin 403、非法 body／profile query 400 與無意外重載也重新通過。 |
| 閒置本機引擎 | 透過原生介面停止不再使用的本機引擎並停用其自動啟動，保留模型檔。當下 cgroup 記憶體用量約由 4.09 GiB 降至 1.48 GiB，匿名記憶體減少約 2.59 GiB；重建後仍保持停用，雲端設定不變。這是同機前後觀察，並非容量或 SLA 承諾。 |

這次變更是測試服務的帳號與模型配置，插件實作及候選版 tag 未改動。此處的 ChatGPT／Codex 訂閱是 Hermes 的模型供應者，不代表已安裝獨立 Codex CLI companion。模型名稱與可用範圍以各帳號的實際清單為準。

### 已通過的真實流程

| 項目 | 結果與證據範圍 |
| --- | --- |
| 原生 Web 安裝／更新 | Plugins Git pull 與刪除後重新安裝皆完成；檢查回應內容及實際 Git SHA。HTTP 200 且 `ok:false` 的掃描阻擋不算成功。 |
| 初始化／配對 | 正常登入後自動進入引導、runtime 啟動、開啟官方 Paseo Connect，完成加密 relay 配對。 |
| 正式 Paseo UI | 從 `app.paseo.sh` 建立工作區、選模型、選 Default，首輪回覆及未重複提供完整 marker 的記憶續聊皆通過；以 daemon 的新 assistant 訊息確認，未使用畫面上的 user echo 判定。 |
| 模型／模式 | 實際列出 Hermes 模型；Default、Accept edits、Don't ask 在官方 UI 可見，三個模式透過正式 SDK 逐一切換後確認生效，再還原 Default。 |
| 插件背景驗收 | 修復後重跑 Web POST 約 0.13 秒回傳 202；首輪／續聊真實通過。重新整理沿用同一工作，關閉提交瀏覽器及重載 Dashboard 後仍完成；UI 顯示成功，驗收 agent 與工作區均歸檔、歷史保留。 |
| 原生 Hermes 工具 | 六個已註冊工具 handler 實測；status／models、真實 chat／continue、測試歸檔與停止／恢復皆成功。另由模型真正調用 `paseo_status`，回傳 prompt 未提供的初始化 ID，程序正常結束。 |
| 暫停／恢復 | 手動停止後重新整理仍維持暫停；恢復後可連線。`/paseo stop` 與 `/paseo start` 均實際執行。 |
| Dashboard 內重載 | 按插件頁「重載 Dashboard → 確認重載」，確認 generation 改變、API 恢復及頁面自動回來，無須進 PaaS。取消操作不重載。 |
| 原生停用／移除／重裝 | 先確認背景 daemon 已停止，再停用或刪除來源。重新啟用／安裝後，關閉瀏覽器且阻止前端送 start，主機仍自行恢復；設定、安裝身分與配對資料保留。 |
| Pod 重建 | 已測無瀏覽器的背景恢復；保留安裝身分，更新容器身分；保留必要 fsGroup，Origin 私有檔案重新掛載後仍為服務帳戶擁有且 600。修復 PM 後重跑約 73 秒恢復；ACP 工具配置修正後再重建約 80 秒恢復，實際工具範圍、已登記依賴環境及配對身分均保留。 |
| API 防護 | 未登入 401、跨 Origin 重載 403、非法 body 400、跨 profile／重複或多餘 query 均 400，且沒有意外重載。 |

早期測試使用透過 Hermes 原生本機模型介面安裝的 `Qwen3.5-0.8B-Q4_K_M` CPU 模型，後續改用上述雲端模型。兩者都是真實推論，不使用假的模型回覆。原生 Tool Search 對這個小模型的工具名稱與參數造成失敗，專用測試 profile 改為 eager 工具 schema 後，真正的工具調用曾通過；插件不會代替使用者修改模型登入或工具集白名單。先前不符合該主機 64K context 最低要求的模型被正常拒絕，沒有降低主機檢查。

### 修正與自動驗證

- Paseo 固定版本仍為 0.11.2，受管 runtime 依賴修訂為 `0.11.2-r2-71709cd7872f`；全新安裝的 npm runtime audit 為 0 項已知弱點。
- 修正 profile query 相容性、登入 middleware 順序、fsGroup remount、舊容器 PID 重用、單次控制程序完成後不退出，以及 `/paseo start` 未真正啟動的問題。
- 長時間模型驗收改為耐久背景工作，避免反向代理 HTTP 524。中斷會明確顯示未完成，不會自動重送可能付費的模型工作。
- 文字服務預設不下載未啟用的語音模型。主機 wrapper 依 cgroup／CPU affinity 設定 llama.cpp／OpenMP 預設執行緒；明確配置的值保留。
- 69 個 Node 測試及 70 個 Python 測試通過。React／Chromium UI 回歸覆蓋背景工作、重新整理、重載及重複提交；該組使用 mock API，與上述真實 relay／模型證據分開。
- [此實作的五組 CI](https://github.com/WOOWTECH/hermes-paseo-plugin/actions/runs/40185856336) 全數通過，包含最低與目前 Node／Python、瀏覽器驗證及供應鏈檢查。
- 狀態 API 的小樣本為 16 次請求、並行 4、錯誤 0；中位數約 73 ms、最大約 96 ms。這不是容量測試或 SLA。

### 修復後再驗證與使用限制

原生「Restart Gateway」與 PM 依賴阻擋已修復。原映像只有 in-tree 套件及依賴清單，內部啟動入口需要已登記環境；官方 `hermes pm repair` 原先因 5 GiB 磁碟不足失敗。取得擴容及副本遷移授權後，先建立第三份副本並確認三份均為 RW，再移除低空間節點的指定副本、恢復兩份健康副本，將此服務磁碟擴至 10 GiB 並完成 filesystem remount。未降低 Longhorn 空間門檻，也未改其他磁碟或全域設定。

官方修復以原本八個 extras 重建環境，退出碼 0；官方流程自行清除失敗標記，沒有手動刪除恢復標記或繞過依賴檢查。原生內部入口的版本查詢及 `acp --check` 均退出 0，Hermes 仍為 0.22.5。Dashboard 原生 Gateway 重啟已確認工作退出 0、s6 程序身分換新、Gateway Running 與 Paseo 可連線，無須進 PaaS。

修復後再重建容器，已登記環境保留、沒有修復標記，Paseo 無瀏覽器自動恢復。官方 Paseo 使用原裝置重新連線，實際選模型及 Default 模式，首輪與未提供完整 marker 的記憶續聊再度通過，agent 與工作區均歸檔。 插件背景驗收亦重新通過，提交約 0.13 秒回傳 202；重新整理、Dashboard 重載及關閉提交瀏覽器後仍完成，UI 成功與 agent／工作區歸檔均已確認。

此輪發現專用測試 profile 的 Tool Search 值誤含額外引號，導致小模型反覆搜尋工具而超時；以官方 `hermes config set tools.tool_search.enabled off` 修正後曾重新驗收通過。當時僅根據 YAML 判定 ACP 工具範圍不足，後續修正如下。全域 `hermes-cli` 白名單保留。原生 `plugins doctor` 與 `plugins validate` 也通過（6 個工具、1 個 hook）；validate 仍提醒程序身分檢查與主機 adapter 使用內部讀取介面，故版本相容性需依實測矩陣驗證。

實際 PVC 與 PaaS 保存的容量紀錄均已同步為 10 GiB，`persistence.data.size` 亦為 `10Gi`；重新讀取確認持久保存。只調整此測試服務兩個容量值，其他部署值不變，未更換訂閱方案或觸發平台重新部署。兩份磁碟副本維持健康。

### 早期本機模型的冷啟動反覆驗證

1. 首次重跑：小模型錯誤調用另一個插件的工具，未回覆測試代碼。實際解析發現，雖然 `platform_toolsets.acp` 只列 `hermes_paseo`，缺少 `known_plugin_toolsets.acp` 時 Hermes 0.22.5 仍會自動加入未記錄的插件。
2. 配置修復：該版 CLI 對 `--platform acp` 顯示不支援卻退出 0。使用同版原生工具選單的 `_save_platform_tools` 保存 ACP 選擇及已知插件後，重新解析只剩 `hermes_paseo`；比較確認一般 CLI 工具及其他配置不變。這是此測試服務的配置修復，插件不自動改使用者工具範圍。
3. 重建與再測：容器約 80 秒自動恢復，實際工具範圍及 Tool Search 設定保留。但相同官方 UI 對話測試再次逾時：0.8B 模型違反「不要使用工具」要求，調用 `paseo_chat` 建立額外代理。已取消／歸檔父測試代理，並依工具回傳的精確 ID 歸檔兩個子代理，保留歷史與共用工作區；確認沒有殘留的未歸檔 Hermes 測試代理。
4. 替代模型容量檢查：透過原生 Dashboard 下載流程取得 `Qwen3.5-2B-Q4_K_M`，模型原生 context 為 262144。以容器額度預留 Hermes 空間後，供模型的 4 GiB 預算被原生估算器拒絕；最低 64K 視窗估計約 5.0 GiB，256K 約 6.2 GiB。未啟用該模型、未降低 context 門檻、未增加主機資源；容量檢查後已用原生刪除流程移除此次下載，保留原模型並收回約 1.2 GiB 空間。
5. 隨後同配置的背景驗收通過：提交約 0.22 秒回傳 202，重新整理沿用同一工作，重載 Dashboard 及關閉提交瀏覽器後仍完成首輪／記憶續聊，UI 顯示成功，agent 與工作區歸檔均確認。這次成功證明背景流程可運作，但沒有消除前兩次冷啟動失敗，不能宣稱模型穩定性已修復。登入、跨 Origin 及非法請求防護亦重新通過。

模型下載成功、服務 ready、工具清單正確及單次對話通過，都不能取代反覆實測。使用者之後完成雲端模型授權，已依本頁上方紀錄重新通過首輪／續聊、工具操作及容器冷啟動驗收。上述本機模型失敗仍保留，不列為可穩定使用的測試配置。配置細節見 [ACP 工具範圍](install.zh-TW.md#小模型測試的-acp-工具範圍)。

目前不能宣稱無條件正式上線。另有以下範圍尚未驗證：

- 雲端模型授權與上述兩個雲端模型已實測通過；其他模型、額度耗盡、撤銷登入與長期 token 更新尚未逐一驗證。此 Hermes 容器未安裝獨立 Claude Code、Codex、Pi，不列為可用 companions。
- 語音／聽寫未啟用、未驗收。原映像缺少部分語音解壓縮工具；需要該功能時另行部署及測試。
- 已通過三路並行、插件資料還原及可控跨節點搬移；大量負載、長期 soak、整機／整卷災難復原、非預期節點故障及 SLA 仍未完成。
- 專用服務已通過 PaaS `.263`／chart `0.4.0` 的原生 Redeploy 與掛載保留；其他平台或未保存服務專用 values 的部署仍須另行驗收。

配對憑證、模型 API key、登入 cookie、對話逐字稿及測試帳號資料不放入公開驗收文件。

### PaaS 部署設定預檢（2026-10-25 後續）

已以平台實際組裝的服務 values 對候選 `hermes-agent` chart `0.4.0` 執行伺服器 dry-run。22 項比對通過；現有映像、環境、資源、安全設定、健康檢查與 PVC 符合預期，adapter 四個來源檔案與已安裝版本相同。Helm revision 與運行中的 Pod template 均未變動。

預檢發現三個既有 CPU 執行緒限制只保存在 Pod template，已補存至該服務 `extraEnv`；其他 Helm values 逐項比對不變。採用平台當下的 `10Gi`，避免沿用舊 Helm revision 的 `5Gi`。完整流程見 [部署前比對](dashboard-control.zh-TW.md#部署前比對與服務專用版本)。

當時正式平台為 `.261`，服務專用版本固定功能尚未部署，因此該次 dry-run 不列為 PaaS Redeploy 通過。2026-10-26 平台升到 `.263` 後，已完成下方的原生 Redeploy 實測。

後續已修復阻擋 chart CI 的測試工具缺陷：舊 Console checker 假定公開埠號的下一個埠可用，強制占用該埠可重現 missing listener／ttyd 與 `ConnectionRefusedError`。修正版為三個 listener 分別選埠，等待有期限的帶驗證 HTTP 回應，檢查自己的 ttyd，並遮蔽啟動失敗日誌中的憑證。新增 6 項回歸、24 次並行啟動與兩個 chart 的 fake／real ttyd 測試通過；沒有改動 Console 的 production template。原 CI 未保留子程序日誌，不能斷言原失敗執行的埠占用者。

Chart `0.4.0` 隨後通過 push／PR 全倉庫 CI 並發布。Gitea Helm 與 OCI 的回下載套件逐位元相同，全部 26 個檔案 hash 符合驗證候選；套件 SHA-256 為 `8e5918aa94237c51e36a1794e09414749dec05d68a05f47560643d5d7fa251ce`。Gitea index 未提供 digest，因此使用實際下載內容與候選檔案清單驗證，沒有將缺少的 index digest 誤記為已比對。

### 原生 PaaS Redeploy：2026-10-26

正式平台 ORM 確認為 `18.0.1.0.263`，服務專用版本固定欄位已可用。將專用測試服務設為 `pinned`、目標 chart `0.4.0`，固定原本已驗收的 Hermes 映像並保存 adapter values，再呼叫平台原生 `action_redeploy`。沒有直接執行手動 Helm upgrade，也沒有修改觀測版本帳本或共用商品範本。

- 原生動作約 39 秒返回；平台最終為 Running，部署核對完成且無錯誤。Helm 為 deployed、revision 3、chart 0.4.0；原版本為 revision 2／0.3.13。
- 新 Pod 在沒有開啟瀏覽器時自動恢復 Paseo；觀察程序約 85 秒確認 Ready／reachable。這段時間從觀察開始計算，並非完整停機時間或 SLA。
- 20 項部署比對通過：原映像與實際 imageID、環境、資源、安全設定、健康檢查、fsGroup、Helm 與實際掛載、保存及實際磁碟容量 10 GiB。兩個容器皆零重啟；Longhorn 為 healthy、兩份副本。
- 10 項身分／環境比對通過：安裝、伺服器與配對金鑰、正式 Origin 內容不變，Origin 為 600；模型登入、預設模型、CPU 限制、插件 commit 與已登記依賴環境保留；容器身分更新為新容器。
- 重新部署前建立的真實雲端對話，在部署後仍能回覆之前記住的隨機代碼；測試 agent／工作區歸檔。
- 官方 Paseo 使用已配對裝置重新連線，實際選取 `gpt-6.1-sol` 與 Default；首輪、新 assistant 訊息的記憶續聊及歸檔全部通過，約 30.6 秒。第一次 UI runner 參數誤用另一個模型顯示名稱，停在選單且沒有建立 agent／送出模型訊息；改用頁面實際名稱後重新驗證。
- Dashboard 背景驗收約 0.19 秒回傳 202；重新整理、確認重載 Dashboard 及關閉提交瀏覽器後仍使用同一工作，首輪／記憶續聊、UI 成功與歸檔全部通過。
- 六個原生 handler 再次通過：status、models、真實 chat／continue、stop／start；約 32.1 秒完成，等待恢復 reachable 才通過並確認測試資料歸檔。另由原生 Hermes 模型實際呼叫一次 `paseo_status`，最終 assistant 正確回傳 prompt 未提供的初始化 ID，退出 0。
- Default、Accept edits、Don't ask 透過正式 SDK 逐一切換，讀回 runtime／current mode 確認，再還原 Default 並歸檔；此項不發送模型訊息。
- 未登入 401、跨 Origin 403、非法 body／profile query 400 均通過，這些拒絕請求未觸發 Dashboard 重載。

## 歷史：0.1.2／Hermes 0.19

2026-10-12；以下為 0.1.2 首次對話驗收。使用者授權實測目標為 woowtech Hermes，Hermes 0.19.0 / Python 3.13.5 / Node 22.22.3。未升級 Hermes 映像或更改既有模型登入。

已使用 Hermes 的服務帳戶在 profile 專用目錄準備並啟動固定 Paseo 0.11.2 runtime。官方 ACP catalog 實測取得 13 個模型，以及 Default、Accept Edits、Don't Ask 三個模式；預設 `custom:chatgpt/gpt-5.6-sol`。

透過真實 Paseo daemon 建立 Hermes agent：首輪 assistant 正確回覆測試 marker；第二輪記住前文並回覆相同 marker。驗收通過並歸檔此次測試 agent，保留對話紀錄。CLI 存在或模型清單不被當作對話成功證據。

同容器尚未安裝 Claude Code、Codex、Pi，因此本次不宣稱三者已可對話。插件會偵測已安裝的 companions，登入需使用各官方流程。

固定 runtime 的執行依賴稽核為 0 項已知弱點。本機 Node/runtime/UI 測試 42/42，Python bridge/API 測試 42/42，均通過；跨程序狀態鎖、程序群組 timeout 清理、profile 隔離、背景啟動／停止競態、配對資訊遮罩、同源／body 檢查、UI 自動引導與暫停保存均有行為驗證。新增回歸涵蓋啟用中 daemon 中斷恢復、保留手動停止、HTTPS Origin 經 HTTP 反代、拒絕偽造 Forwarded 標頭與不安全 Origin 設定檔。

已從公開 repo 使用目標 Hermes 的官方 CLI 完成安裝與啟用，位置為 `/opt/data/plugins/hermes-paseo`，實作 source commit `f4398dc6bb471dd80c30dbe36cf19a0cbe73fed2`。原設定保存在同 profile 的私人備份，僅重載 Dashboard；重載後 health 200、ok=true、版本仍為 0.19.0。未登入的插件 API 返回 401，登入保護保留。

- [0.1.2 實作 CI](https://github.com/WOOWTECH/hermes-paseo-plugin/actions/runs/38213815753) 通過；公開 main 可匿名下載 ZIP（HTTP 200）。
- 安裝後重新完成 Hermes 首輪、記憶續聊及測試歸檔，全部通過。
- 實際 React／Chromium 的本機 DOM 驗證通過：啟用導向、第一次 start、手機 390 px、不在儲存體保存配對邀請、停止／恢復、卸載 UI 後停止輪詢。這部分的 API 為模擬資料。
- 另以正式插件的私人邀請完成官方 Paseo Connect，透過 relay 讀取本容器工作區，成功選取現有 Hermes 模型。
- 官方 Paseo UI 實際顯示 Default、Accept edits、Don't ask 三個模式；使用 Default 送出首輪與續聊，得到正確的記憶回覆，兩次測試均通過並已歸檔此次建立的 agent、保留紀錄。

每台主機的 Web 驗收須包含正常登入、GUI 安裝／啟用、插件載入後自動導向，以及從受保護頁產生配對。官方 CLI 安裝、Paseo UI 實測與模擬 DOM 不代替這一段。Hermes 0.19 安裝／啟用後須重新整理一次；遺失外部協定或 Host 的反代需由管理者設定精確正式 Origin，詳見 README。

Hermes 0.19 沒有公開插件建立全新 native 對話的介面：初始化使用耐久的插件流程紀錄，並可掛接後續真實 session，沒有虛構 Hermes 對話 ID。其首次安裝的 Dashboard API 需要重載一次。後續啟用由頁面引導進入配對流程。

支援範圍為 Linux 單一 Hermes profile。尚未建立長期 soak、大量並行模型對話或 SLA／容量承諾。

Hermes 0.19 停用／移除沒有公開卸載 callback：必須先用插件頁或 `/paseo stop` 停止 daemon，再停用／移除。不能把 host 關閉工具入口當作背景服務已停止。

此站台的 `toolsets` 限定為 `hermes-cli`；在此預設下，模型看不到新插件工具。這是原白名單保留的結果，Paseo 配對與 Hermes ACP 對話已正常。原生工具需單次使用 `--toolsets hermes_paseo` 或由使用者將該工具集納入 profile；此次沒有把全域白名單改成全部開放。

目標 0.19 的 CLI 沒有 `plugins doctor` 子命令，因此不宣稱已在該 CLI 跑過 doctor。已使用其官方 install／enable 及實際對話驗證；公開 CI 和本機 bridge 註冊測試另有明確範圍。

已再以 CLI 單次選取 `hermes_paseo` 工具集，讓模型僅調用 `paseo_status` 並回傳真正、不可猜測的初始化 ID；回傳值吻合，且初始化紀錄已掛接真實 native session。原 profile 的 `hermes-cli` 白名單保持原樣。

## 0.1.3：Dashboard 內重載

在配置主機端 adapter 的 s6 Hermes 環境，以正常登入的 Chromium 完成原生 Plugins Git pull 更新，以及 Paseo 頁的「重載 Dashboard → 確認重載」。確認伺服器 generation 改變、插件 API 恢復、自動重新整理原頁、Paseo daemon 可連線及配對按鈕可操作；手機尺寸也可看到控制按鈕。

取消操作保留原 generation。未登入與跨 Origin 的重載請求均被拒絕，沒有重啟程序。原生 Hermes 版本及 ACP 指令仍可使用。此段驗證重載與初始化控制流程，模型首輪／續聊驗收見上方紀錄。

實測發現 volume remount 的 fsGroup 會把 Origin 私有檔案從 600 改為 660。已加入檢查既有 profile UID 的部署選項，保留原有私有檔案檢查；重新執行 Origin 設定後，在真實 Pod 重建與 volume remount 下仍維持 600。

本機 Node/runtime/UI 測試 48/48、Python bridge/host/installer 測試 51/51 通過；[實作與修正 CI](https://github.com/WOOWTECH/hermes-paseo-plugin/actions/runs/38234388548) 通過。回歸包含 SPA 兜底路由順序、首次 API 404、明確確認、重複點擊、斷線觀察、不同 generation 與 API readiness、timeout、保留手動暫停、服務 PID 驗證、Origin/body 防護及拒絕錯誤 profile UID。

此功能要求一次性 [主機端設定](dashboard-control.zh-TW.md)。一般插件安裝不會自行改寫主機 CLI；沒有主機介面時按鈕會停用。Kubernetes 手動掛載與儲存選項需要納入正式部署模板，才能在 Helm 重建工作負載時保留。


## 2026-10-26：HA Ingress 發布與公開鏡像

0.1.4-rc.3 增加由主機管理者提供的 `HERMES_PASEO_INGRESS_ORIGIN`，作為既有私有 primary Origin 之外的第二個精確來源。插件 API、Dashboard 重載及原生停用／移除共用相同來源限制；錯誤設定、跨站請求、未登入及任意 Forwarded 標頭不能取得授權。既有 primary Origin 檔案及 profile lifecycle 不變。

本機驗證：81 項 Python、84 項 Node 與既有 React／Chromium fixture 測試通過。HA add-on 0.1.11 已發布並經正常流程同步 App Store；另建全新 HAOS 完成原生安裝、真正側欄 iframe、官方配對、Dashboard 重載、首輪／續聊、附件讀取、原生停用／重新啟用與附加元件重啟。正式發布映像的 rootfs、設定與資料保留已逐項驗證。詳細紀錄及限制見 [HA 實機報告](ha-acceptance-20261026.zh-TW.md)。

公開 Gitea pull mirror 已建立於 <https://git-prod.woowtech.io/mirror/hermes-paseo-plugin>；匿名 clone、Git 完整性、來源 refs、標籤及手動同步通過，設定每 8 小時更新。尚未等待完整 8 小時排程週期；GitHub Release metadata／附件不在 Git 鏡像範圍。


## 2026-10-26：rc.4 攔截回覆判斷

HA 正式映像上的單輪 DeepSeek 記憶續聊已執行：LiteLLM 記錄一次成功請求，13 個輸出 tokens、US$0.000542164；assistant 回覆提示被攔截，沒有原始記憶碼，故內容驗收未通過。沒有新增工具呼叫或子代理，未重送，專用金鑰已撤銷。這項結果不等於先前的 401 或憑證恢復錯誤，詳見 [HA 實機報告](ha-acceptance-20261026.zh-TW.md)。

rc.4 將觀察到的精確攔截回覆分類為 `PROVIDER_PROMPT_BLOCKED`，避免 idle 被對話工具誤報為 completed；引用此字句的一般敘述不匹配。兩個回歸測試先失敗後通過，完整 Node 86 項、Python 81 項通過。此修補未更動供應商的攔截規則，也未增加模型請求。

## 2026-10-26：HA 續測與正式商店成品

後續本輪八輪官方 Paseo Web 真實對話全部通過，涵蓋新舊 DeepSeek 對話、Xiaomi 切換、歸檔還原／冷啟動續聊、正式商店 0.1.11 全新安裝與配對、附件原生 read_file 及加密備份還原後記憶。首次裝置缺 project 的前置失敗已定位並補進教學。60 次四路唯讀檢查及 607.2 秒穩定性觀測通過；11 筆供應商請求共 US$0.0021995292，短效金鑰已撤銷，測試工作區歸檔。詳見 [HA 實機報告](ha-acceptance-20261026.zh-TW.md)。本輪沒有重測原 PaaS 訂閱的 429，也沒有宣稱長期 SLA 或整機災難復原。
