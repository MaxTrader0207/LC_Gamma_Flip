# LC（碳酸鋰）Gamma Flip 交易台

廣州期貨交易所碳酸鋰（LC）期權的造市商 Gamma 曝險與 Gamma Flip 每日自動計算，提供電腦版與手機版兩種頁面。架構、規則與版面沿用 PTA_Gamma_Flip。

## 合約規格（廣期所）

- 交易單位 1 噸／手；報價單位 元／噸；期權最小變動價位 10 元／噸
- 美式期權；到期日＝最後交易日＝標的期貨合約交割月份前一個月的第 5 個交易日
- 履約價間距：10 萬以下 1,000；10 萬～30 萬 2,000；30 萬以上 5,000（元／噸）
- 賣方保證金：權利金＋max（期貨保證金 − 虛值額／2，期貨保證金／2）

## 資料與計算

- 來源：廣期所官網日行情介面 `POST /u/interfacesWebTiDayQuotes/loadList`（trade_type 0＝期貨、1＝期權），只取碳酸鋰
- 第一次取得資料時會存 `data/_sample_fut.json`、`data/_sample_opt.json`，用來核對欄位；抓不到時原因寫在 `data/_debug.txt`
- 每個期權月份以同月份期貨為標的；以持倉量最大的主力期貨為基準價，履約價換算成主力等價後合併計算
- GEX 單位萬元；ATR 為主力期貨近 5 日真實波幅平均
- 大陸休市日列在 `data/holidays.json`，長假前要更新

## 檔案

- `scripts/lc_gex.py`：每日下載與計算；`scripts/lc_live.py`：燈號、均線、波動指標、模擬帳本
- `scripts/lc_bt.py`、`scripts/lc_analyze.py`：自 2023-07-24 期權上市起的長期回測（結果在 `backtest/`）
- `.github/workflows/update.yml`：交易日 16:37／17:13／18:07 自動更新；`backtest.yml`：每月 5 日重跑回測
- `src/desktop.html`、`src/mobile.src.html` → `python scripts/build_pages.py` 產生 `index.html`、`mobile.html`、`build/`
- `scripts/build_offline.py LC`：產生 `offline/` 離線版

僅供判讀參考，不構成投資建議。
