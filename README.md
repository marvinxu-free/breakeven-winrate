# 门槛尺 · 期货保本胜率仪表盘

88 个中国期货主力合约的「保本胜率门槛 A*(k)」每日仪表盘，GitHub Pages 发布。

**在线**：<https://marvinxu-free.github.io/breakeven-winrate/>

## 公式口径

- 保本胜率门槛：`A*(k) = ((k+1)·g + F) / (2·k·g)`
  - `g` 每跳毛利（元/手），`F` 开仓+平今双边手续费（元/手），`n = g − F` 每跳净利
  - `TP_NET = (k−1)·g − F`，`SL_NET = −(k+1)·g − F`（k 止盈 : 1 止损的对冲路径）
  - 门槛 > 100% 即「不可达」：手续费吃掉盈利空间（列表中标红、空心态）
- 数据源：九期网六所主力合约手续费/价格快照（`update.py` 抓取）
- 生成逻辑：`update.py` 抓取 → 计算各 k 档 A* → 注入 `template.html` 生成 `index.html` + `data.json` → commit → Pages 自动发布

## 每日更新

```bash
python3 update.py            # 抓取 + 生成 + 提交推送
python3 update.py --no-push  # 只提交不推送
python3 update.py --no-git   # 只生成本地文件
```

由 sage_qt 会话的定时任务在每个交易日 15:30（Asia/Shanghai）自动执行。

## 文件

- `index.html` — 发布页（数据内嵌，纯静态）
- `data.json` — 同步数据副本
- `template.html` — 页面模板（`const DATA = __DATA_JSON__;` 为注入点）
- `update.py` — 抓取/生成/发布脚本
