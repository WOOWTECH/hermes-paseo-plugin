# Hermes Agent Connect

Hermes Agent / Web 插件：啟用後準備固定 Paseo runtime，在受保護的插件頁完成官方加密 relay 配對（可選 Paseo、Woowtech Smart 或 Apporo Smart），於所選的網頁 App 選取 Hermes ACP 模型並建立及接續對話。本版 **0.1.5-rc.7**（候選，尚未發布）。

公開 repo：<https://github.com/WOOWTECH/hermes-paseo-plugin>。下載不需要 GitHub 帳號或 token。

Gitea 原始碼鏡像：<https://git-prod.woowtech.io/mirror/hermes-paseo-plugin>。每 8 小時從 GitHub 拉取 Git 分支與標籤；Release 說明及附件仍以 GitHub 為準。

同事實測網頁：[Agent Connect 配對教學（Hermes 0.23.6／0.1.5-rc.4）](docs/pairing-guide/index.html)。這是 repo 內的靜態網頁，下載 `docs/pairing-guide/` 整個資料夾後用瀏覽器開 `index.html` 即可，不載入外部字型或追蹤程式。涵蓋 Podman、Home Assistant add-on、PaaS 三種部署怎麼打開 Agent Connect，升級到 0.23.6 後要重新登入一次、PaaS 會員自己安裝、服務重啟後的恢復方式，以及 Woowtech Smart、Apporo Smart、Paseo 的完整配對、首輪與續聊、切換、問題排查及手動實測回報。

完整中文教學：[下載、安裝、部署與測試](docs/install.zh-TW.md)。

**0.1.5-rc.5：https 或本機入口沒設 Ingress 網址也能停止、停用、移除；純 http 的 HA 側欄要搭配 add-on 0.1.19 的 Ingress 證明，或先設定 `paseo_ingress_url`**：從 HA 側欄（Ingress）開啟、`paseo_ingress_url` 留空時，rc.4 裝得上，但配對、停止服務與原生停用、移除都回 403 `ORIGIN_DENIED`。rc.5 只放寬「關閉方向」（插件 `/stop` 與主機轉接層攔下的原生 Disable／Delete），配對、啟動、儲存標的、relay、驗收與 Dashboard 重載照舊精確比對。放寬分兩條：

- **瀏覽器證明同源**：已登入、瀏覽器送出 `Sec-Fetch-Site: same-origin`、`Sec-Fetch-Mode: cors`（或 `same-origin`）且 Origin 格式正確時放行，不再要求 Origin 等於設定的網址。瀏覽器只對 https、`localhost`、`127.0.0.1` 送這些標頭，所以**只有這類入口**單靠 rc.5 就能停、拆。
- **HA Ingress 證明**（要 HA add-on 0.1.19）：add-on 的 nginx 在 Ingress 轉送時注入 `X-Forwarded-Woow-Ingress-Proof`（每次開機產生的秘密，檔案路徑在 `HERMES_PASEO_INGRESS_PROOF_FILE`）。已登入、證明正確、Origin 等於 HA 設的 `X-Forwarded-Proto://X-Forwarded-Host`、`Sec-Fetch-Site` 沒送或是 same-origin 時放行。最常見的純 http HA（`http://homeassistant.local:8123`、`http://192.168.x.x:8123`）靠這條才能不填網址就停、拆。沒有這個變數的主機（Podman、k3s、PaaS）行為不變。

其他情況照舊：沒有 Fetch Metadata 也沒有證明的請求（純 http）要精確比對允許清單，允許清單是空的時一律拒絕。原生 Disable／Delete 不再要求一定要有 Fetch Metadata，所以純 http 入口在 `paseo_ingress_url` 填對、或用自動推出的 `http://<IP>:9119` 時，也能停用、移除。**HA add-on 0.1.18 以前**，純 http 的 HA 側欄要先在「Woow Hermes Agent 設定 → `paseo_ingress_url`」填瀏覽器網址：插件 `/stop` 跟著插件生效，原生 Disable／Delete 則要等 add-on 內附的轉接層換成 rc.5 版。Agent Connect 頁會在配對前比對 `/status` 新增的 `allowedOrigins` 與網址列；入口不在清單時先提示要在「Woow Hermes Agent 設定 → `paseo_ingress_url`」（Podman：`HERMES_PASEO_EXTRA_ORIGIN`）填哪個網址，並提供複製按鈕。頁面的版本字樣改為 rc.5，教學按鈕改開 GitHub 會顯示成網頁的[安裝文件配對一節](docs/install.zh-TW.md#5-從-hermes-配對到-paseo)；有截圖的 [docs/pairing-guide/](docs/pairing-guide/) 要下載整個資料夾後開 `index.html`。runtime 不變（`0.11.2-r4`）。`host/dashboard_control.py` 有改，HA add-on、Podman、k3s 與 PaaS chart 內附的副本要各自換版後，原生 Disable／Delete 的修正才會生效；`/stop` 與頁面提示跟著插件更新。

rc.5 在 HAOS 測試機（HA 2026.12.2）搭配 add-on 0.1.19 實測過：純 http、非 localhost 網址、`paseo_ingress_url` 留空時，「停止服務」、原生 Disable／Delete 都成功；跨站與同站異埠的偽造請求仍被擋；配對沒有放寬（rc.5 在網址不在允許清單時直接停用配對按鈕並說明要填的網址）。還原時備份不含 runtime（add-on 0.1.19 起排除）：下次啟動會重新安裝 runtime，配對與設定保留（`tests/restore-without-runtime.test.mjs`）。

**0.1.5-rc.7（候選）：runtime 相依安全更新（ws）**：只換鎖定的 `ws 8.23.0 → 8.23.4`（修 GHSA-rx28-c24h-x234、GHSA-w7p6-25gg-jppr、GHSA-8862-65x6-997w、GHSA-25qv-j4h4-x525 四個 high 等級 DoS 公告），Paseo 仍是 **0.11.2**；新 runtime 為 `0.11.2-r6-5f7513d7a894`。r5（rc.6）加進 `PRIOR_RELEASES`：rc.6 啟動的 daemon 由它自己的 r5 模組停止；保留 r5、r4、r3、r2 回滾。`host/` 沒有改，但 runtime revision 變了：各平台要各自審核新的 manifest pair 後才能改用 rc.7。

**0.1.5-rc.6（候選）：runtime 相依安全更新**：只換鎖定的 `hono 4.13.16 → 4.13.28` 與 `@hono/node-server 2.1.6 → 2.1.13`，Paseo 仍是 **0.11.2**；新 runtime 為 `0.11.2-r5-fbfb05455059`。4.13.26 修了 rc.5 時放行的 [GHSA-fchq-xxfc-3c5m](https://github.com/advisories/GHSA-fchq-xxfc-3c5m)，4.13.27／4.13.28 與 node-server 2.1.13 另外修了上游 repo 已公告、但 npm audit 還沒收錄的多個公告（見 [runtime 審核文件](docs/runtime-security-refresh.md)）。`tests/audit-allowlist.mjs` 的放行清單因此清空：runtime 漏洞檢查不再有任何例外。保留 r4、r3、r2 回滾；rc.4／rc.5 啟動的 daemon 仍由它自己的 r4 模組停止。`host/` 沒有改，但 runtime revision 變了：HA add-on、Podman、k3s 與 PaaS chart 要各自審核新的 manifest pair 後才能改用 rc.6。

**0.1.5-rc.4：Hermes 0.23.6 與安全 runtime**：保留 Paseo **0.11.2**，僅更新鎖定的 `cross-spawn 7.1.1`、`semver 7.8.6`、`ws 8.23.0`；新 runtime 為 `0.11.2-r4-6ed7631fdc1b`。保留 r3 與 r2 回滾，先準備成功再停止舊服務。主機 launcher 保留原生 `--run-module` 並先載入 `hermes_bootstrap`。兩份 manifest 的完整 hash、CI 與升級契約見[runtime 審核文件](docs/runtime-security-refresh.md)。平台需另行審核新 pair 與 adapter，不能繞過既有允許清單。此版不提供 Smart 推播；官方 Hermes Mobile 的通知由另一個 connector 處理，見[通知相容性](docs/notification-compatibility.md)。

**0.1.5-rc.3 介面與教學更新**：選單、頁首捷徑與頁面標題統一為 **Agent Connect**，新增三平台教學入口，並分別顯示外掛版本與 Paseo 底層執行環境版本。既有插件識別、API 路徑、配對身分及儲存的連線標的保留。

**0.1.5-rc.2 安全更新與 runtime 預先準備**：維持 Paseo **0.11.2** 與 Hermes **0.22.5** 的 ACP 設定，僅將兩項相依套件固定為 `hono 4.13.16`、`@hono/node-server 2.1.6`。runtime 改為 `0.11.2-r3-523d451cc096`；先執行 `node bin/control.mjs prepare`，在舊 daemon 持續服務時安裝及驗證新 runtime，確認退出碼 0 且 JSON 的 `installed === true` 後才停止舊 daemon。`prepare` 不改寫設定、不啟停服務、不套品牌補丁。PaaS rollout 依賴 **chart 0.4.10** 的已審核 manifest 允許清單與 prepare-before-stop 流程；chart 0.4.9 會拒絕這份新鎖定檔。rc.2 已於 2026-11-26 發布，PaaS 255、225 已透過實際更新 Job 完成 chart 0.4.10 與 rc.2 部署；255 驗證升級、回復與再升級的同一對話續聊，225 驗證更新後續聊。

0.1.5-rc.1 的連線標的仍是**選擇才生效**：沒有儲存標的時，沿用 rc.9 的 App／relay／CORS 行為、不套品牌補丁。安全 runtime 的安裝獨立於連線標的；Smart 補丁只在啟動明確儲存的 Smart 標的前套用。

安裝前需至少 **1536 MiB 可用空間**；不足時回報 `INSUFFICIENT_DISK`，舊服務不受影響。每次安裝使用私有 npm cache 並清掉；glibc 主機移除不使用的 musl SDK。新版成功啟動後僅清理無程序使用的已知舊 runtime，**一律保留 r3 與 r2 供離線回滾**，不因低空間刪掉它。

目前為公開預覽版本。部署到正式環境前，請在自己的主機完成 Web 安裝／啟用、官方配對及首輪／續聊驗收；各版本的支援範圍與驗收方式見 [實測紀錄](docs/validation.md)。

歷史重測（2026-10-26，0.1.4 系列）：PaaS `.263` 已透過服務專用版本固定及原生 Redeploy，將測試站升至 chart `0.4.0`。Dashboard adapter、原 Hermes 映像、CPU 限制與 10 GiB 磁碟均保留；原配對、部署前對話的記憶續聊、官方 Paseo 新對話與 Dashboard 重載期間的背景驗收通過。平台部署模板整合已完成此環境的實測。

同日追加 [官方 Paseo Web 詳細測試](docs/web-acceptance-20261026.zh-TW.md)：新裝置配對、手機模擬續聊、即時模型／模式切換、中止、雙裝置並行、明確斷線後重連與歷史歸檔通過。附件首測因缺少檔案工具失敗；使用者核准後已啟用原生 `file` 工具，工具載入及原生讀寫測試通過。模型附件回覆與還原後續聊仍待訂閱 HTTP 429 額度恢復後重測，不能宣稱所有功能正常。

測試站使用自己已授權的 Hermes `openai-codex:gpt-6.1-sol`，另已通過三路並行共六段對話、插件資料還原及可控跨節點搬移。早期 0.8B 本機模型的失敗紀錄保留於驗收文件。上述歷史版本可公開下載試用；長期負載、整機災難復原及其他環境仍待驗收。

0.1.4-rc.3 加入由管理者設定的第二個精確 HA Ingress Origin；原本的 Dashboard Origin 與登入保留。HA add-on **0.1.11** 已發布並同步至 [HA App Store](https://github.com/WOOWTECH/Woow_HA_App_Store)。隔離 HAOS 完成原生安裝、官方配對、HA 側欄、Dashboard 重載、真實對話與附件、停用／重啟，以及正式映像升級的資料保留驗證；公開 Gitea URL 也通過原生 Web 安裝。rc.4 補上攔截回覆的錯誤分類。後續八輪實測全部通過：新舊 DeepSeek 對話、Xiaomi 切換與冷啟動續聊，以及官方商店成品的新配對、附件讀取和加密備份還原後續聊；首次新增 project 的必要步驟已補進教學。先前攔截回覆的上游根因仍未確診。詳細範圍見 [HA 驗收報告](docs/ha-acceptance-20261026.zh-TW.md) 與 [HA 安裝步驟](docs/install.zh-TW.md#home-assistant-add-on)。

## 安裝與配對

在 Hermes Web 的插件頁選擇從 GitHub 安裝，輸入 `WOOWTECH/hermes-paseo-plugin`。CLI：

```bash
hermes plugins install WOOWTECH/hermes-paseo-plugin
hermes plugins enable hermes-paseo
```

原生 Agent 插件與 Dashboard 頁面均包含在同一 repo。啟用後開啟 Agent Connect 頁面，按引導準備服務；預設標的是 Paseo，也可先選 Woowtech Smart 或 Apporo Smart（見下節）。產生配對連結後，在新分頁開啟該標的的官方網頁 App，按 Connect 完成綁定。全新 Paseo 裝置若顯示 No projects yet，先用 Add project 選擇或建立工作目錄，再於 New workspace 選定 project、Hermes、模型與權限模式。

配置 0.1.4 主機介面時，仍啟用的服務在容器啟動後會準備 runtime，並在 daemon 意外中斷後恢復，不需開啟瀏覽器。手動停止的狀態會保留；Hermes Web 停用／移除插件前也會先確認服務停止。未配置主機介面時，仍使用可見 Web 頁面的恢復流程，CLI 移除前須先停止服務。

文字對話服務預設不下載額外語音模型，保留使用者既有的明確語音啟用設定。主機介面另依容器 CPU quota 設定本機推理的預設執行緒數，保留管理者明確的環境設定。

首次安裝的後端 API 是否能立即使用，依 Hermes 版本而異。Agent Connect 頁提供「重載 Dashboard → 確認重載」；配置好主機介面後，即使插件 API 尚未載入也可使用，完成後自動回到目前頁面。管理者須先完成一次性 [Dashboard 主機設定](docs/dashboard-control.zh-TW.md)；未配置主機會停用此按鈕並說明原因。

Hermes 0.19 的 Web 插件列表只在頁面載入時讀取。從插件頁安裝或啟用後，請重新整理一次；插件載入後會自動開啟尚未完成的配對指南。

官方 relay 不需要額外 Paseo 密碼。缺少模型登入時，使用 Hermes 的官方模型／登入設定；不要將密碼、OAuth token 或配對連結貼到聊天中。插件不讀取或複製模型憑證。

## 連線標的

插件頁的 **連線標的** 選擇 daemon 使用哪一組 relay 與網頁 App，做法與 Pi 的 Agent Connect 相同：

| 標的 | 網頁 App | relay |
|---|---|---|
| Paseo（預設） | `https://app.paseo.sh` | `relay.paseo.sh:443` |
| Woowtech Smart | `https://smart.woowtech.io` | `relay.woowtech.io:443` |
| Apporo Smart | `https://smart.apporo.ai` | `relay.apporo.ai:443` |

- **選擇才生效**：`connection.json` 不存在時是舊模式，不新增連線標的的 App／relay／CORS 覆寫，不套品牌補丁或建立標的設定備份；仍會安裝本版的安全 runtime。狀態顯示 Paseo（`targetSaved: false`），配對與 rc.9 一樣只核對 App、不核對自訂 relay。第一次按 **儲存連線標的**（包含 Paseo）後，從下一次啟動 daemon 才寫入該標的設定。
- **預設與升級**：手動更新插件不會重啟正在執行的 daemon。新版會用確切 r2 receipt 與程序 revision 控制舊服務，準備 r3 後顯示 `RESTART_REQUIRED`。PaaS chart 0.4.10 須先完成候選版 `prepare`，再停止舊 daemon、安裝插件並啟動；沒儲存標的時仍沿用 rc.9 的連線行為。準備失敗會顯示代碼、磁碟空間與重試倒數，也可按「立即重試準備」；明確的停止操作仍可使用。
- **儲存只是記錄**：選好後按 **儲存連線標的**，選擇存入 `plugin-data/hermes-paseo/connection.json`；這個動作不會詢問或改動執行中的 daemon，也不取用長時間的 runtime 鎖。標的有變時，頁面顯示「標的已儲存，停止再啟動服務後生效」：先結束使用中的對話，按 **停止服務**，待停止完成再按 **恢復服務**，新標的才套用，之後才能產生它的配對連結。在那之前配對與 relay 驗證都會回報 `CONFIGURATION_PENDING`。
- **切換保留身分**：切換標的會作廢舊的配對連結與 relay 驗證結果；daemon 的 server ID 與金鑰保留，已配對的裝置在切回同一標的後仍可使用。
- **套用的內容（管理模式）**：每次啟動 daemon 時，插件依所選標的寫入 `app.baseUrl`、`daemon.relay`（`endpoint`、`publicEndpoint`、`useTls`、`publicUseTls`，TLS 明確寫出）與 `daemon.cors.allowedOrigins`；不屬於這三個標的的 CORS 來源保留，三個 App 的來源以 `URL.origin` 比對（大小寫、預設連接埠、結尾斜線不同的寫法視為同一個，不會重複列出）。不寫入 `daemon.relay.requireProtectedSecurity`（Paseo 0.11.2 的嚴格設定檔不認得它）。
- **一次性備份**：進入管理模式後，第一次為所選標的改寫 `config.json` 之前，插件把它複製成同目錄的 `config.json.pre-agent-connect`（權限 600、一般檔案）。只做一次，不覆蓋任何已存在的備份（不論那是什麼），不經過符號連結；沒有 `config.json` 就沒有可備份的內容。備份失敗時（`CONFIG_BACKUP_FAILED`、`UNSAFE_SYMLINK`）不改寫 `config.json`，也不啟動 daemon。**還原**：先按 **停止服務**，確認已停止，再在服務帳戶下執行：

  ```bash
  cd "$HERMES_HOME/plugin-data/hermes-paseo/daemon"
  cp -p config.json.pre-agent-connect config.json
  rm -f ../connection.json     # 回到「沒選過標的」的舊模式；留著它，下一次啟動又會寫入所選標的的設定
  ```

  最後按 **恢復服務**。自訂的 relay 或 App 網址只會在舊模式下被保留。
- **管理模式會覆蓋自訂的 relay 與 App 網址**：管理模式下，每次啟動 daemon 都用所選標的（Paseo 也一樣）的值寫入這些欄位，所以 `config.json` 裡手動改過的 relay 或 App 網址會在下一次啟動被取代，不只是切換時。需要自訂值的人，不要儲存連線標的；已經儲存過的，先備份 `plugin-data/hermes-paseo/daemon/config.json`（第一次改寫前插件已幫你留了一份，見上）。
- **品牌識別**：Woowtech／Apporo Smart 的網頁 App 要求 daemon 的握手帶有 `brand: {id, name}`。只有選這兩個標的時，插件才會在啟動 daemon 前，以雜湊釘住的小補丁在已安裝的 runtime 內就地修改 daemon 的 `websocket-server.js` 一個檔案並放置一個輔助檔，讓握手帶有所選標的的品牌（補丁內容與驗證見[維運文件](docs/operations.zh-TW.md#品牌識別補丁與升級)）。Paseo 不需要補丁，也不要求補丁：`websocket-server.js` 被改過、讀不到或唯讀，都不會影響預設的 Paseo 啟動；已補丁的 runtime 對 Paseo 保持原樣。已執行的舊 daemon 不會被補丁影響，補丁在下次啟動前才套用。補丁與 `npm ci` 無關：補丁失敗不會讓下一次啟動重新安裝 runtime。
- **配對連結**只會是所選標的的網頁 App（`<網頁 App>/#offer=…`），而且不會寫入任何檔案；舊版留下的 `pairing.private.json` 會在儲存標的時與管理模式啟動時刪除（舊模式不刪）。
- **回滾到 0.1.4-rc.9**：先用新版停止 r3 daemon，再安裝 rc.9 並以保留的 r2 runtime 啟動，無須下載。從沒儲存標的時保留 rc.9 的連線設定；已使用 Smart 標的時，先切回 Paseo 並完成停止／恢復，確認連結是 `app.paseo.sh` 再回滾。rc.9 不認得 Smart 配對網址；詳見[回滾步驟](docs/operations.zh-TW.md#回滾到-014-rc9)。

## 通知相容性

本版的 Smart 品牌識別與 ACP 對話不代表支援手機推播。固定的 Paseo 0.11.2 runtime 沒有 Smart 原生 App 要求的 `server_info.features.woowtechPush` 與對應 relay sender；只將 Hermes 核心升到 0.23.6，不會增加這項能力。裝置通知偏好另需 `pushNotificationPreferences`；既有 runtime 只有 token 撤銷能力。不要用修改版本字串或單加能力旗標消除更新提示。確切協定、來源與伺服器／手機分開驗收步驟見[通知相容性](docs/notification-compatibility.md)。

## 在 Hermes 對話調用插件

插件提供 `paseo_status`、`paseo_start`、`paseo_stop`、`paseo_models`、`paseo_chat`、`paseo_continue`。若 profile 已限定工具集，請在 Hermes 工具設定將 `hermes_paseo` 納入需要使用的工具集；插件保留原有白名單，不會改成全部開放。

單次 CLI 對話可明確選用：

```bash
hermes chat --toolsets hermes_paseo --query "請用 paseo_status 查看連線狀態"
```

也可用 `/paseo` 查看引導，`/paseo status`、`/paseo start`、`/paseo stop` 直接控制。配對邀請由受保護的 Dashboard 頁面取得。

## 環境與資料

Linux、Python 3.11+、Node.js 22.19.0+、npm、util-linux flock；Hermes 須支援原生 Dashboard plugins 與 `hermes acp`，並已安裝 ACP extra。插件不自動替換 Hermes 核心或 Python 環境。

每個 Hermes profile 的 plugin-data/hermes-paseo 存放 runtime、Paseo home、狀態與初始化紀錄；不與 Pi plugin 或使用者原來的 Paseo home 混用。停止後保留手動暫停、登入與對話資料。Hermes 0.19 沒有公開卸載 callback，停用／移除插件前請先在 Paseo 頁按「停止服務」，或執行 `/paseo stop`，確認 `/paseo status` 中 `daemon.running=false` 後再停用；此版本不宣稱停用按鈕會自動清理背景 daemon。其他同容器已安裝的 Claude Code、Codex、Pi 會被偵測；缺少或未登入的 provider 不宣稱能對話。

狀態與診斷不等同真正模型回覆；對話驗收會使用帳號額度，完成後歸檔此次測試 agent、保留紀錄。配對 URL 只在受保護設定頁傳遞，不寫入任何檔案，API 使用 no-store/no-referrer。

入口代理若清空 Origin 或改寫 Host，必須先驗證允許的正式 Origin，並保留／拒絕瀏覽器 cross-site Fetch Metadata；不可只依靠重寫後的後端 Origin 判斷。

若 HTTPS 入口經 HTTP 代理後遺失原本協定或 Host，由管理者使用 Hermes 服務帳戶為該 profile 設定正式 Origin：

```bash
python3 ~/.hermes/plugins/hermes-paseo/bin/configure-origin.py https://hermes.example.com
```

自訂 `HERMES_HOME` 時請改用該 profile 下的插件路徑，並沿用相同環境。設定寫入私有 `plugin-data/hermes-paseo/dashboard-origin.json`，要求本帳戶擁有、無其他帳戶讀寫權限；禁止 credentials、path、query、fragment。插件只接受這個精確 Origin，仍拒絕 cross-site Fetch Metadata，不信任客戶端任意 Forwarded 標頭。這個設定不包含密碼，也不更改 Hermes 登入。

## 開發驗證

```bash
node --test tests/*.test.mjs
python -m unittest discover -s tests -p 'test_*.py'
node --check dashboard/dist/index.js
node tests/audit-allowlist.mjs runtime   # npm audit，只放行清單內未到期的公告
```

需要 `python3`（3.11+）在 `PATH` 上：`tests/target-parity.test.mjs` 以 `python3` 讀取橋接檔的標的表，與 Node 端及 Dashboard 的三份表比對；Python 單元測試另需 `fastapi`、`httpx` 與 `PyYAML`（CI 安裝同一組）。

[維運與可重複驗收](docs/operations.zh-TW.md) 包含有上限的真實並行測試工具，以及已實測的插件備份還原範圍。部署及實測結果會記錄於 docs/validation.md。各平台的登入與額度會變化，必須以新的首輪及續聊驗證為準。

## 官方介面

- [Hermes 原生插件](https://hermes-agent.nousresearch.com/docs/developer-guide/plugins)
- [Hermes Dashboard 擴充](https://hermes-agent.nousresearch.com/docs/user-guide/features/extending-the-dashboard)
- [Paseo Hermes ACP](https://github.com/getpaseo/paseo/blob/main/docs/custom-providers.md)

MIT；Paseo runtime 隔離、程序擁有權及狀態鎖實作沿用 WOOWTECH Pi Paseo plugin 0.1.3，見 NOTICE.md。
