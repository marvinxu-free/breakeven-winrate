#!/usr/bin/env python3
"""每日更新「门槛尺 · 期货保本胜率仪表盘」。

抓取九期网六所主力合约手续费/价格快照 → 计算 k=2..5 保本胜率门槛 A*(k)
→ 注入 template.html 生成 index.html + data.json → git commit + push（GitHub Pages 自动发布）。

口径：A*(k) = ((k+1)·g + F) / (2·k·g)；g 每跳毛利（元/手），F 开+平今双边手续费（元/手），
n = g − F 每跳净利；门槛 > 100% 即不可达。来源：qt_py/docs/主力合约保本胜率_20261229.md（sage_qt）。

用法：
    python3 update.py            # 抓取 + 生成 + 提交推送
    python3 update.py --no-push  # 抓取 + 生成，不 git push
    python3 update.py --no-git   # 只生成本地文件
"""
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent
EXCHANGES = ["SHFE", "DCE", "CZCE", "INE", "GFEX", "CFFEX"]
EXN = {"SHFE": "上期所", "DCE": "大商所", "CZCE": "郑商所", "INE": "能源中心",
       "GFEX": "广期所", "CFFEX": "中金所"}
URL = "https://www.9qihuo.com/qihuoshouxufei?shichang={ex}&zhuli=true"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
KS = (2, 3, 4, 5)

# 代码前缀 → 品种中文名（跨月稳定；来源 2026-12-29 主力快照，公开信息）
PREFIX_NAME = {
    "ag": "白银", "au": "黄金", "sn": "沪锡", "cu": "沪铜", "ni": "沪镍", "al": "沪铝",
    "pb": "沪铅", "zn": "沪锌", "ao": "氧化铝", "wr": "线材", "ss": "不锈钢", "ad": "铸造铝",
    "rb": "螺纹钢", "hc": "热卷", "bu": "沥青", "fu": "燃油", "br": "合成橡胶", "ru": "橡胶",
    "sp": "纸浆", "op": "胶版纸", "cm": "瓦楞原纸",
    "y": "豆油", "p": "棕榈油", "a": "豆一", "b": "豆二", "m": "豆粕", "c": "玉米",
    "cs": "玉米淀粉", "rr": "粳米", "lh": "生猪", "jd": "鸡蛋", "i": "铁矿石", "j": "焦炭",
    "jm": "焦煤", "pg": "液化石油气", "pp": "聚丙烯", "l": "塑料", "v": "PVC", "eg": "乙二醇",
    "eb": "苯乙烯", "bz": "纯苯", "fb": "纤维板", "lg": "原木", "bb": "胶板",
    "RS": "油菜籽", "OI": "菜籽油", "RM": "菜籽粕", "PK": "花生", "SR": "白糖", "CF": "棉花",
    "CJ": "红枣", "AP": "苹果", "CY": "棉纱", "SM": "锰硅", "SF": "硅铁", "PL": "丙烯",
    "PX": "对二甲苯", "TA": "PTA", "PF": "短纤", "PR": "瓶片", "MA": "甲醇", "UR": "尿素",
    "SH": "烧碱", "SA": "纯碱", "FG": "玻璃", "SO": "葵花籽油",
    "sc": "原油", "lu": "低硫燃料油", "nr": "20号胶", "ec": "集运指数", "bc": "国际铜",
    "lc": "碳酸锂", "ps": "多晶硅", "si": "工业硅", "li": "氢氧化锂", "pd": "钯", "pt": "铂",
    "TS": "2年期国债", "TF": "5年期国债", "T": "10年国债", "TL": "30年期国债",
    "IF": "沪深300指数", "IC": "中证500股指", "IH": "上证50指数", "IM": "中证1000股指",
}
CODE_RE = re.compile(r"^([A-Za-z]{1,2})(\d{3,4})(F?)$")  # 合约代码 = 字母前缀+月分+F(月均价)


def astar(k, g, F):
    """保本胜率 A*(k) = ((k+1)·g + F) / (2·k·g)。"""
    return ((k + 1) * g + F) / (2.0 * k * g)


def fetch(ex):
    req = urllib.request.Request(URL.format(ex=ex), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def parse_ex(html, ex):
    """解析一个交易所页面：返回 (rows, fee_ts, price_ts)。

    数据表 id=heyuetbl；有效数据行 13 格且末格含「主力合约」；
    格 [0]=品种名(代码)、[1]=现价、[9]=g、[10]=F、[11]=n。
    """
    rows, fee_ts, price_ts = [], None, None
    m = re.search(r"手续费更新时间[：:]\s*([\d\-]+ [\d:]+)", html)
    if m:
        fee_ts = m.group(1).strip()
    m = re.search(r"价格更新时间[：:]\s*([\d\-]+ [\d:]+)", html)
    if m:
        price_ts = m.group(1).strip()
    tbl = re.search(r'<table[^>]*id="heyuetbl"[^>]*>(.*?)</table>', html, re.S)
    body = tbl.group(1) if tbl else html
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        cells = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        cells = [re.sub(r"\s+", " ", c).strip() for c in cells]
        if len(cells) != 13 or "主力合约" not in cells[-1]:
            continue
        cm = re.search(r"\(([A-Za-z]{1,2}\d{3,4}F?)\)", cells[0])
        if not cm:
            continue
        code = cm.group(1)
        pm = CODE_RE.match(code)
        if not pm:
            continue
        pre = pm.group(1)
        raw_name = re.split(r"[（(]", cells[0])[0].strip()
        name = PREFIX_NAME.get(pre) or re.sub(r"\d+$", "", raw_name).strip() or pre
        if not name:  # 前缀未收录且页面无名 → 用代码前缀兜底
            name = pre
        if pm.group(3):  # 月均价合约（如 pp2702F）
            name += "月均价"
        try:
            price = float(re.sub(r"[^0-9.]", "", cells[1]))
            g = float(re.sub(r"[^0-9.]", "", cells[9]))
            F = float(re.sub(r"[^0-9.]", "", cells[10]))
            n = float(re.sub(r"[^0-9.]", "", cells[11]))
        except ValueError:
            continue
        if price <= 0 or g <= 0:
            continue
        row = dict(ex=ex, name=name, code=code, price=price, g=g, F=F, n=n)
        for k in KS:
            row["k%d" % k] = round(astar(k, g, F), 4)
        rows.append(row)
    return rows, fee_ts, price_ts


def main():
    no_push = "--no-push" in sys.argv
    no_git = "--no-git" in sys.argv
    all_rows, fee_tss, price_tss = [], [], []
    for ex in EXCHANGES:
        rows, fee_ts, price_ts = parse_ex(fetch(ex), ex)
        print(f"{ex}({EXN[ex]}): {len(rows)} 个主力 · 费 {fee_ts} · 价 {price_ts}")
        if not rows:
            print(f"  !! {ex} 解析为 0 行，中止（页面结构可能变化）", file=sys.stderr)
            sys.exit(1)
        all_rows += rows
        if fee_ts:
            fee_tss.append(fee_ts)
        if price_ts:
            price_tss.append(price_ts)
    print(f"合计 {len(all_rows)} 个主力合约")
    if len(all_rows) < 80:
        print("  !! 主力合约数异常（<80），中止", file=sys.stderr)
        sys.exit(1)

    data = dict(
        fee_ts=max(fee_tss) if fee_tss else datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        price_ts=max(price_tss) if price_tss else datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        generated=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        rows=all_rows,
    )

    tpl = (REPO / "template.html").read_text(encoding="utf-8")
    marker = "const DATA = "
    idx = tpl.find(marker)
    if idx < 0:
        print("!! template.html 缺少 DATA 注入点", file=sys.stderr)
        sys.exit(1)
    end = tpl.find(";\n", idx)
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    out = tpl[:idx] + marker + js + tpl[end:]
    (REPO / "index.html").write_text(out, encoding="utf-8")
    (REPO / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("已生成 index.html + data.json")

    if no_git:
        return
    subprocess.run(["git", "add", "index.html", "data.json"], cwd=REPO, check=True)
    diff = subprocess.run(["git", "diff", "--cached", "--stat"], cwd=REPO,
                          capture_output=True, text=True)
    if "changed" not in diff.stdout and not diff.stdout.strip():
        print("数据无变化，跳过提交")
        return
    msg = f"每日更新 {data['price_ts'][:10]} · 88 主力 · 费口径 {data['fee_ts']}"
    subprocess.run(["git", "commit", "-m", msg], cwd=REPO, check=True)
    if not no_push:
        subprocess.run(["git", "push", "origin", "main"], cwd=REPO, check=True)
        print("已推送 origin main → Pages 自动发布")
    else:
        print("已提交（--no-push，未推送）")


if __name__ == "__main__":
    main()
