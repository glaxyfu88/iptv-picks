#!/usr/bin/env python3
"""IPTV 精选列表生成器。

从 iptv-org 的四地公开列表（hk/tw/us/au）里，按 channels.json 的白名单
（符先生定版的 70 个频道）挑出每个台的一条流，生成 playlist.m3u。
- 同频道有多条流时，按 patterns 的优先顺序选一条，其余计为备源；
  主源探活明确死亡（HTTP 404/410）时自动换备源。
- 探活只把 404/410 当死亡；403/超时多半是地区限制或临时故障，保留原流。
- 找不到或确认死亡的台不进 playlist，写进 status.md 的「待恢复」区，
  下一轮自动重试，活过来自动回归。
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", default=None,
                    help="Read hk.m3u/tw.m3u/us.m3u/au.m3u from this local dir instead of fetching (testing).")
    ap.add_argument("--probe", action="store_true", help="Probe picked streams and swap/drop dead ones.")
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    cfg = json.loads((root / "channels.json").read_text(encoding="utf-8"))
    channels = cfg["channels"]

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
        chosen, state = cands[0], "ok"
        if args.probe:
            state = "dead"
            for cand in cands:
                if probe_status(cand["url"]) != "dead":
                    chosen = cand
                    state = "ok" if cand is cands[0] else "swapped"
                    break
        if state == "dead":
            pending.append((ch, "主流和备源都确认失效（404/410）", len(cands) - 1))
            continue
        chosen["used"] = True
        picked.append((ch, chosen, state, len(cands) - 1))

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = Path(args.out_dir)
    lines = ["#EXTM3U"]
    for ch, e, state, backups in picked:
        tvg = f' tvg-id="{e["tvg_id"]}"' if e["tvg_id"] else ""
        lines.append(f'#EXTINF:-1{tvg} group-title="{ch["group"]}",{ch["group"]}·{ch["name"]}')
        lines.append(e["url"])
    (out / "playlist.m3u").write_text("\n".join(lines) + "\n", encoding="utf-8")

    md = [f"# 生成状态", "", f"- 生成时间：{now}", f"- 进列表：**{len(picked)}** 个；待恢复：**{len(pending)}** 个", "",
          "## 已收录", "", "| 编号 | 频道 | 状态 | 备源数 |", "|---|---|---|---|"]
    for ch, e, state, backups in picked:
        st = "正常" if state == "ok" else "已自动换备源"
        md.append(f'| {ch["code"]} | {ch["name"]} | {st} | {backups} |')
    md += ["", "## 待恢复（本轮没进列表，下轮自动重试）", ""]
    if pending:
        md += ["| 编号 | 频道 | 原因 | 备源数 |", "|---|---|---|---|"]
        for ch, reason, backups in pending:
            md.append(f'| {ch["code"]} | {ch["name"]} | {reason} | {backups} |')
    else:
        md.append("（无）")
    (out / "status.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"picked={len(picked)} pending={len(pending)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
