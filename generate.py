#!/usr/bin/env python3
"""IPTV 精选列表生成器。

从 iptv-org 的四地公开列表（hk/tw/us/au）里，按 channels.json 的白名单
（符先生定版的 70 个频道）挑出每个台的一条流，生成 playlist.m3u。
- 同频道有多条流时，按 patterns 的优先顺序选一条，其余计为备源；
  主源探活明确死亡（HTTP 404/410）时自动换备源。
- 探活只把 404/410 当死亡；403/超时多半是地区限制或临时故障，保留原流。
- 找不到或确认死亡的台不进 playlist，写进 status.md 的「待恢复」区，
  下一轮自动重试，活过来自动回归。
- 分组：若 classify_state.json 里有该台的地区分类（由 classify.py 四地
  探测得出），playlist 的 group-title 用分类组（不分地区/美区/香港节点/
  台湾节点/澳洲节点）；未分类的台用来源地组（香港/台湾/美国/澳洲）。
- 换源补测：台的入选 URL 与分类存档里的 URL 不一致（或从未分类）时，
  把编号写进 pending_classify.json，供分类工作流补测。
来源均为公开免费频道（FTA），本脚本只做筛选整理，不托管任何流。
"""
import argparse
import json
import re
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

SOURCES = {
    "hk": "https://iptv-org.github.io/iptv/countries/hk.m3u",
    "tw": "https://iptv-org.github.io/iptv/countries/tw.m3u",
    "us": "https://iptv-org.github.io/iptv/countries/us.m3u",
    "au": "https://iptv-org.github.io/iptv/countries/au.m3u",
}
UA = {"User-Agent": "Mozilla/5.0 (iptv-picks generator)"}
CATEGORIES = ["不分地区", "美区", "香港节点", "台湾节点", "澳洲节点"]


def fetch_text(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_m3u(text):
    """Return list of dicts: name, tvg_id, group, url, raw_extinf."""
    entries = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("#EXTINF:"):
            m = re.search(r'tvg-id="([^"]*)"', line)
            g = re.search(r'group-title="([^"]*)"', line)
            name = line.rsplit(",", 1)[-1].strip()
            url = ""
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if nxt and not nxt.startswith("#"):
                    url = nxt
                    break
                j += 1
            entries.append({
                "name": name,
                "tvg_id": m.group(1) if m else "",
                "group": g.group(1) if g else "",
                "url": url,
                "used": False,
            })
            i = j
        i += 1
    return entries


def find_candidates(entries, patterns):
    """Try patterns in order; return ordered candidate list (best first)."""
    ordered = []
    seen = set()
    for pat in patterns:
        rx = re.compile(pat, re.IGNORECASE)
        for e in entries:
            if id(e) in seen:
                continue
            if rx.search(e["name"]):
                ordered.append(e)
                seen.add(id(e))
    return ordered


def probe_status(url, timeout=8):
    """Return 'dead' only on HTTP 404/410; everything else counts as keep."""
    try:
        req = urllib.request.Request(url, headers=UA, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(256)
            return "ok"
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            return "dead"
        return "keep"  # 403 geo-block etc.
    except Exception:
        return "keep"  # timeout/network: do not kill on a single probe


def probe_speed(url, max_bytes=512 * 1024, timeout=6):
    """采样下载速度（KB/s）：拉最多 512KB 计时。拉不动/出错返回 0。
    这是从 GitHub 美国机房测的相对速度，只用来在同台的多个候选源之间
    排序（大 CDN vs 小水管中转），不代表用户家里的实际速度。"""
    import time as _time
    try:
        req = urllib.request.Request(url, headers=UA, method="GET")
        start = _time.time()
        got = 0
        with urllib.request.urlopen(req, timeout=timeout) as r:
            while got < max_bytes:
                chunk = r.read(min(65536, max_bytes - got))
                if not chunk:
                    break
                got += len(chunk)
        dt = _time.time() - start
        if got < 16384 or dt <= 0:
            return 0.0
        return got / 1024.0 / dt
    except Exception:
        return 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", default=None,
                    help="Read hk.m3u/tw.m3u/us.m3u/au.m3u from this local dir instead of fetching (testing).")
    ap.add_argument("--probe", action="store_true", help="Probe picked streams and swap/drop dead ones.")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--dump-streams", default=None,
                    help="Also write the picked streams (code/name/country/url) to this JSON file.")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    cfg = json.loads((root / "channels.json").read_text(encoding="utf-8"))
    channels = cfg["channels"]

    state_path = root / "classify_state.json"
    classify_state = {}
    if state_path.exists():
        try:
            classify_state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            classify_state = {}

    pools = {}
    for cc, url in SOURCES.items():
        if args.source_dir:
            text = (Path(args.source_dir) / f"{cc}.m3u").read_text(encoding="utf-8", errors="replace")
        else:
            text = fetch_text(url)
        pools[cc] = parse_m3u(text)

    picked, pending = [], []
    for ch in channels:
        cands = [c for c in find_candidates(pools[ch["country"]], ch["patterns"]) if not c["used"]]
        if not cands:
            pending.append((ch, "源里没找到", 0))
            continue
        chosen, state, chosen_speed = cands[0], "ok", 0.0
        if args.probe:
            alive = []
            for cand in cands:
                if probe_status(cand["url"]) != "dead":
                    alive.append(cand)
            if not alive:
                pending.append((ch, "主流和备源都确认失效（404/410）", len(cands) - 1))
                continue
            best, best_speed = alive[0], 0.0
            for cand in alive[:4]:
                sp = probe_speed(cand["url"])
                if sp > best_speed:
                    best, best_speed = cand, sp
            chosen, chosen_speed = best, best_speed
            state = "ok" if chosen is cands[0] else "swapped"
        chosen["used"] = True
        picked.append((ch, chosen, state, len(cands) - 1, chosen_speed))

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = Path(args.out_dir)

    def group_of(ch, url):
        st = classify_state.get(ch["code"])
        if st and st.get("category") in CATEGORIES:
            return st["category"]
        return ch["group"]

    lines = ["#EXTM3U"]
    for ch, e, state, backups, spd in picked:
        tvg = f' tvg-id="{e["tvg_id"]}"' if e["tvg_id"] else ""
        lines.append(f'#EXTINF:-1{tvg} group-title="{group_of(ch, e["url"])}",{ch["group"]}·{ch["name"]}')
        lines.append(e["url"])
    (out / "playlist.m3u").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.dump_streams:
        dump = [{"code": ch["code"], "name": ch["name"], "country": ch["country"],
                 "group": ch["group"], "url": e["url"]} for ch, e, s, b, sp in picked]
        Path(args.dump_streams).write_text(json.dumps(dump, ensure_ascii=False, indent=1), encoding="utf-8")

    # 换源补测清单：未分类、或入选 URL 与存档 URL 不一致的台
    need_classify = []
    for ch, e, state, backups, spd in picked:
        st = classify_state.get(ch["code"])
        if not st or st.get("url") != e["url"]:
            need_classify.append(ch["code"])
    (out / "pending_classify.json").write_text(
        json.dumps(need_classify, ensure_ascii=False), encoding="utf-8")

    md = [f"# 生成状态", "", f"- 生成时间：{now}", f"- 进列表：**{len(picked)}** 个；待恢复：**{len(pending)}** 个", "",
          "## 已收录", "", "| 编号 | 频道 | 状态 | 分类 | 备源数 |", "|---|---|---|---|---|"]
    for ch, e, state, backups, spd in picked:
        st = "正常" if state == "ok" else "已自动换备源"
        md.append(f'| {ch["code"]} | {ch["name"]} | {st} | {group_of(ch, e["url"])} | {backups} |')
    if classify_state:
        md += ["", "## 地区分类对照（四地探测：美/港/台/澳，✓可播 ✗明确拒绝 ·无结论）", "",
               "| 编号 | 频道 | 分类 | 美 | 港 | 台 | 澳 | 探测日期 |", "|---|---|---|---|---|---|---|---|"]
        marks = {"ok": "✓", "deny": "✗", "fail": "·", "skip": "—", None: "—"}
        for ch, e, state, backups, spd in picked:
            st = classify_state.get(ch["code"])
            if not st:
                md.append(f'| {ch["code"]} | {ch["name"]} | 未分类 | — | — | — | — | — |')
                continue
            ev = st.get("evidence", {})
            md.append(f'| {ch["code"]} | {ch["name"]} | {st.get("category", "未分类")} | '
                      f'{marks.get(ev.get("US"))} | {marks.get(ev.get("HK"))} | {marks.get(ev.get("TW"))} | '
                      f'{marks.get(ev.get("AU"))} | {st.get("checked", "—")} |')
    md += ["", "## 待恢复（本轮没进列表，下轮自动重试）", ""]
    if pending:
        md += ["| 编号 | 频道 | 原因 | 备源数 |", "|---|---|---|---|"]
        for ch, reason, backups in pending:
            md.append(f'| {ch["code"]} | {ch["name"]} | {reason} | {backups} |')
    else:
        md.append("（无）")
    (out / "status.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"picked={len(picked)} pending={len(pending)} need_classify={len(need_classify)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
