# OutcomeAgent

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文**

**告訴 Codex 你想達成什麼，以及如何驗收。** 在 macOS 上，只要開啟一個本機 Codex 對話，就能透過 OutcomeAgent v3 協調開發工作。規劃者拆解任務，開發者在各自的工作樹中修改程式，再由其他代理程式獨立測試並審查證據。

舉例來說，CSV 匯出功能即使通過所有單元測試，還是可能漏掉第二頁的資料。請驗證者重新開啟匯出的檔案，逐筆核對符合篩選條件的紀錄 ID。只要少了一筆，團隊就有可以重現、追查的錯誤。

| 元件 | 功能 | 使用範圍 |
| --- | --- | --- |
| [OutcomeAgent v3](outcome/guide.md) | 六個工程角色、任務佇列、Git 工作樹與 PR 檢查 | 每個 Codex 主目錄安裝一次 |
| [QuantRoles 1.0](QuantRoles/README.md) | 研究台股與美股的六個角色及八項工具 | 依專案選擇是否安裝 |
| [QuantLab v14](QuantLab/README.md) | 離線查詢 184 個候選特徵、66 個標籤與 37 張模型或方法卡 | 直接從本機儲存庫開啟 |

本指南的三種語言版本都涵蓋相同的操作流程。角色指令、安裝程式訊息、技術手冊及研究目錄以簡體中文為主。你可以指定 Codex 用繁體中文回覆。

## 1. 在 macOS 安裝

請使用支援自訂子代理程式的本機 Codex 用戶端與系統內建的 Bash，並將 OutcomeAgent 放在應用程式的儲存庫之外。安裝程式無須 Python。任務佇列與 PR 追蹤工具需使用 Python 3.9 以上版本。使用工作樹時，建議搭配 Git 2.28 以上版本，並確認目標儲存庫至少已有一次提交。

```bash
mkdir -p "$HOME/Developer"
git clone https://github.com/benjaden77/OutcomeAgent.git "$HOME/Developer/OutcomeAgent"
cd "$HOME/Developer/OutcomeAgent"
less install.sh
```

按 **q** 離開預覽。安裝前請先閱讀[全域規則](rules.md)。若電腦上已有這個儲存庫，請直接進入現有目錄，略過複製步驟。

```bash
/bin/bash install.sh --install && /bin/bash install.sh --check
```

安裝程式會使用 `CODEX_HOME` 指定的目錄，預設為 `~/.codex`。它會將六個 TOML 檔案放入 `agents/`，把輔助工具複製到 `outcome/`，並在 `AGENTS.md` 及現有且非空白的 `AGENTS.override.md` 中維護帶有標記的區段。變更前的檔案會備份至 `outcome-backup.*`，`config.toml` 則維持原樣。安裝無須管理員權限，也無須登入 GitHub。

## 2. 確認 Codex 已載入角色

在**你自己的專案中開啟新的本機對話**，將以下訊息貼到 Codex。

```text
OutcomeAgent v3，請進行唯讀演練，以繁體中文回覆。
請分別委派 integration_planner 和 outcome_reviewer 獨立判斷。
閱讀器在第 37 頁顯示「已儲存」，重新啟動後卻回到第 1 頁，筆記也不見了。
所有單元測試都通過。你會查哪些證據？請列出實際呼叫的角色及驗收結論。
禁止寫入檔案、連網、建立任務佇列或工作樹。
```

檢查活動紀錄中是否出現兩項委派。審查者應分別檢查重新開啟後的頁碼與筆記，並判定這次驗收未通過。`--check` 只會核對安裝檔案。實際委派成功，才能確認用戶端已載入角色。若無法委派，請檢查 Codex 主目錄、專案層級的覆寫設定，以及用戶端對子代理程式的支援情形。

在對話中直接提到 **OutcomeAgent v3** 即可。安裝程式不會註冊 `$outcome-agent` 捷徑、啟動排程或連接不同的對話。

**兩個本機對話獨立驗收** · [設定方案 B](handoff/README.zh-TW.md)，由 Codex 開發端提交原始證據，ChatGPT Work 主審先獨立判斷，再將修正要求交回開發端。

## 3. 指定開發範圍與嘗試次數

```text
OutcomeAgent v3，請修正這個專案的 CSV 匯出功能。
匯出內容須涵蓋所有頁面中符合目前篩選條件的紀錄，並排除其他使用者的資料。
先重現問題，再於各自獨立的本機工作樹中修改。請另一個代理程式重新開啟 CSV，
逐筆核對 ID、筆數與總金額，並測試篩選結果為空的情況。請針對同一筆提交進行審查。
最多嘗試 6 次，同時最多執行 2 項任務。不要推送。請回報提交版本、驗證證據與剩餘風險。
```

| 角色 | 職責 |
| --- | --- |
| `integration_planner` | 釐清相依關係、各自可修改的範圍及整合順序 |
| `outcome_researcher` | 查核證據，提出可驗證的小型實驗 |
| `outcome_builder` | 重現問題、實作及執行開發端測試 |
| `outcome_verifier` | 獨立重測使用者的操作流程、檢驗反例並執行迴歸測試 |
| `outcome_reviewer` | 對照原始驗收標準，審查同一版本的實際成果 |
| `outcome_github` | 以唯讀方式檢查 PR、CI 與審查狀態 |

主對話負責管理佇列與整合。各項修改可獨立進行時，選用 **Swarm**。若要從相同基準比較多個方案，選用 **Arena**。若要在維持正確性檢查的前提下逐步改善指標，選用 **Hillclimb**。每份計畫預設最多嘗試六次，同時最多執行兩項任務。候選方案與重試都會計入總次數。

**接續進度**時，請指明計畫名稱，讓 Codex 先核對佇列、版本、目前負責人與剩餘次數。每份計畫只由一個主對話協調。

**交付至 GitHub** 是選用功能。遠端操作需要推送權限，並須先登入 GitHub CLI（`gh`）。請向主對話指明儲存庫和目標分支，明確授權將通過驗收的整合分支推送至遠端、建立或更新草稿 PR，並要求它檢查最新提交的 CI 結果。合併與部署須另行指示。詳見 [Git 協作流程](outcome/workflow.md)。

## 4. 試用選配的研究工具

### QuantRoles · 安裝至個別專案

請在**另一個研究專案的根目錄**執行下列指令。該目錄須包含 `.git` 或 `AGENTS.md`。若 OutcomeAgent 位於其他位置，請調整路徑。需要 Python 3.9 以上版本及 IANA 時區資料。

```bash
OA="$HOME/Developer/OutcomeAgent"
python3 -I -B "$OA/QuantRoles/install.py" --install
python3 -I -B "$OA/QuantRoles/install.py" --check
```

安裝程式會寫入專案指令、`.codex/agents/quant_*.toml` 與 `.outcome-quant/`。提交前請先檢查本機變更。接著開啟新的本機對話，試試這項唯讀任務。

```text
OutcomeAgent v3，請委派 quant_data 和 quant_risk 盤點現有資料。
請分開評估選股與高頻交易執行，說明根據五檔報價能確認哪些撤單資訊。
禁止下載、寫入、訓練、回測或下單。請以繁體中文回覆。
```

### QuantLab · 離線查詢

在本機的 OutcomeAgent 儲存庫中，開啟 HTML 檔案，或使用 Python 3.10 以上版本的標準函式庫查詢。

```bash
cd "$HOME/Developer/OutcomeAgent"
open QuantLab/methods.html
python3 -I -B QuantLab/plan.py route HF01
python3 -I -B QuantLab/plan.py route MF04
python3 -I -B QuantLab/plan.py pipeline QF10
```

`HF01` 與 `MF04` 分別顯示高頻與中頻研究流程。`QF10` 說明如何排查委託已受理卻零成交的情況。這些查詢只讀取本機的方法定義。目錄列出可供研究的選項，無法據此判斷模型是否已完成訓練或策略能否獲利。

**試用模擬資料**時，無須安裝上述兩個擴充元件。請在本機的 OutcomeAgent 儲存庫中依序執行以下兩行指令。

```bash
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00+08:00
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00.030+08:00
```

第一次查詢應顯示開盤成交資訊仍未知。第二次應顯示開盤價為 100，成交 4,000 股。兩次查詢相隔 30 毫秒，可用來檢驗系統何時才看得到這筆資料。請將行情資料、存取憑證與私人實驗紀錄保存在儲存庫之外。這套工具不會進行實盤下單。

## 5. 測試、更新與移除

在本機的 OutcomeAgent 儲存庫中執行下列離線檢查。核心 Git 測試使用暫存的本機儲存庫及模擬的 GitHub CLI。兩組 QuantLab 測試只檢查文件與研究規劃。

```bash
python3 -I -B -m unittest discover -s tests
python3 -I -B -m unittest discover -s QuantRoles/tests
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_docs.py'
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_plan.py'
```

- **更新**時，先執行 `git pull --ff-only`，檢閱變更後再重新安裝並檢查核心。請另外檢查 QuantRoles，確認更新成功前保留原有安裝程式。QuantLab 直接讀取本機儲存庫的內容。
- **遇到衝突**時，安裝程式會停止。請先備份本機修改，將提示中的檔案與套件版本比對後再試。請在與 Codex 相同的環境中執行檢查。
- **移除 QuantRoles** 時，在目標專案根目錄執行 `python3 -I -B "$HOME/Developer/OutcomeAgent/QuantRoles/install.py" --remove`。
- **移除核心**時，在本機的 OutcomeAgent 儲存庫中執行 `/bin/bash install.sh --remove`。程式只會移除內容相符且由它管理的檔案與區段，專案歷程、工作樹與備份都會保留。

## 參考資料

[使用範例](outcome/examples.md) · [驗收案例](cases.md) · [協作模式](outcome/playbooks.md) · [詳細指南](GUIDE.zh-CN.md) · [設定與維護](CodexGlobal.md) · [量化研究流程](QuantLab/PIPELINE.md)

本工作流程的設計靈感來自 Lauren Tan 的 [pstack](https://github.com/cursor/plugins/blob/main/pstack/README.md)。OutcomeAgent 可獨立運作，無須安裝 pstack 或 Cursor。
