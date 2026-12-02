#!/usr/bin/env python3
"""地区分类器：把每个台按“从哪个地区的出口能播”分成五组。

探测点（vantage）：
- US：Actions 运行环境直连（美国出口）。
- HK / TW / AU：从公开节点源（freenode.biz 按国家接口、856668 按国家
  文件，与 NativeNods-DIY 同一批公开源）临时取节点，用 sing-box 起本地
  socks 入口，探测流量经节点出去。节点只用来探测，不做任何中转播放。

每个台在每个探测点探两轮（首轮失败/被拒才复探确认），结果三态：
  ok   = HTTP 200 且拿到内容
  deny = HTTP 401/403/451（对方明确拒绝这个出口）
  fail = 超时/断连/其他（无结论）
非 http(s) 流（如 rtmp）记 skip，不参与判定。

分类规则（证据优先，存疑不乱搬）：
  四地都 ok                       → 不分地区
  US ok（但非四地全 ok）          → 美区
  US 非 ok、只有某一区 ok 且其余有 deny 对照 → 该区节点（香港/台湾/澳洲节点）
  证据不足（多为 fail）           → 保留原分类；无原分类时按来源地暂定并标 tentative
香港台宽容（符先生经验：港台多为不分地区）：HK 来源的台要判「香港节点」，
  须 HK ok 且至少两个其他探测点 deny；否则证据不足按上面规则保留/暂定。

结果写 classify_state.json：{code: {category, url, evidence, checked, tentative}}
分类只在“硬证据”下变更：新分类与存档不同且本轮证据里至少有一个 deny
对照（或四地全 ok），才落盘新分类；否则保留存档并记录 pending_evidence。
"""
import argparse
import base64
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

NODE_SOURCES = {
    "HK": ["https://freenode.biz/api/subscribe?country=HK&format=text"],
    "TW": ["https://freenode.biz/api/subscribe?country=TW&format=text",
           "https://raw.githubusercontent.com/856668/free-vpn-subscriptions/main/output/country/TW/v2ray-base64-0001.txt"],
    "AU": ["https://freenode.biz/api/subscribe?country=AU&format=text",
           "https://raw.githubusercontent.com/856668/free-vpn-subscriptions/main/output/country/AU/v2ray-base64-0001.txt"],
}
# 符先生的严选最终订阅（公开仓产出，Clash 格式）：台湾有 3 个筛过的直连
# 节点，比公开池稳，作 TW 探测首选；该订阅没有 HK/AU 节点，那两区仍用公开源。
CLASH_SOURCES = {
    "TW": [("https://raw.githubusercontent.com/jack197889/NativeNods-DIY/main/output/purpose/strict_all-clash.yaml",
            ["台湾", "Taiwan", "TW"])],
}
REGION_OF_COUNTRY = {"hk": "HK", "tw": "TW", "us": "US", "au": "AU"}
CATEGORY_OF_REGION = {"US": "美区", "HK": "香港节点", "TW": "台湾节点", "AU": "澳洲节点"}
MAX_CANDIDATES = 12          # 每区最多试这么多节点
PORT_BASE = {"HK": 12101, "TW": 12201, "AU": 12301}
UA = "VLC/3.0.20 LibVLC/3.0.20"


# ---------- 节点订阅解析 ----------
def fetch_text(url, timeout=30):
    last = None
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            last = e
    raise last


def maybe_b64_decode(text):
    t = text.strip()
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines and all("://" not in l for l in lines) and len(lines) <= 3:
        try:
            joined = "".join(lines)
            return base64.b64decode(joined + "=" * (-len(joined) % 4)).decode("utf-8", errors="replace")
        except Exception:
            return text
    return text


def parse_ss(uri):
    # ss://base64(method:password)@host:port#name  或 ss://base64(method:password@host:port)
    body = uri[5:].split("#", 1)[0]
    if "@" in body:
        userinfo, hostport = body.rsplit("@", 1)
        try:
            userinfo = base64.b64decode(userinfo + "=" * (-len(userinfo) % 4)).decode()
        except Exception:
            userinfo = urllib.parse.unquote(userinfo)
    else:
        decoded = base64.b64decode(body + "=" * (-len(body) % 4)).decode()
        userinfo, hostport = decoded.rsplit("@", 1)
    method, password = userinfo.split(":", 1)
    host, port = hostport.rsplit(":", 1)
    return {"type": "shadowsocks", "server": host, "server_port": int(port),
            "method": method, "password": password}


def parse_vless(uri):
    u = urllib.parse.urlparse(uri)
    q = urllib.parse.parse_qs(u.query)
    ob = {"type": "vless", "server": u.hostname, "server_port": u.port or 443,
          "uuid": urllib.parse.unquote(u.username or "")}
    flow = q.get("flow", [""])[0]
    if flow:
        ob["flow"] = flow
    security = q.get("security", ["none"])[0]
    if security in ("tls", "reality"):
        tls = {"enabled": True, "server_name": q.get("sni", [""])[0] or u.hostname}
        if q.get("fp", [""])[0]:
            tls["utls"] = {"enabled": True, "fingerprint": q["fp"][0]}
        if security == "reality":
            tls["reality"] = {"enabled": True, "public_key": q.get("pbk", [""])[0],
                              "short_id": q.get("sid", [""])[0]}
        ob["tls"] = tls
    net = q.get("type", ["tcp"])[0]
    if net == "ws":
        ob["transport"] = {"type": "ws", "path": q.get("path", ["/"])[0],
                           "headers": {"Host": q.get("host", [""])[0]}}
    elif net == "grpc":
        ob["transport"] = {"type": "grpc", "service_name": q.get("serviceName", [""])[0]}
    return ob


def parse_trojan(uri):
    u = urllib.parse.urlparse(uri)
    q = urllib.parse.parse_qs(u.query)
    ob = {"type": "trojan", "server": u.hostname, "server_port": u.port or 443,
          "password": urllib.parse.unquote(u.username or ""),
          "tls": {"enabled": True, "server_name": q.get("sni", [""])[0] or u.hostname}}
    net = q.get("type", ["tcp"])[0]
    if net == "ws":
        ob["transport"] = {"type": "ws", "path": q.get("path", ["/"])[0],
                           "headers": {"Host": q.get("host", [""])[0]}}
    return ob


def parse_vmess(uri):
    data = json.loads(base64.b64decode(uri[8:] + "=" * (-len(uri[8:]) % 4)).decode("utf-8", errors="replace"))
    ob = {"type": "vmess", "server": data["add"], "server_port": int(data["port"]),
          "uuid": data["id"], "security": data.get("scy", "auto"),
          "alter_id": int(data.get("aid", 0) or 0)}
    if data.get("tls") == "tls":
        ob["tls"] = {"enabled": True, "server_name": data.get("sni", "") or data.get("host", "")}
    if data.get("net") == "ws":
        ob["transport"] = {"type": "ws", "path": data.get("path", "/"),
                           "headers": {"Host": data.get("host", "")}}
    elif data.get("net") == "grpc":
        ob["transport"] = {"type": "grpc", "service_name": data.get("path", "")}
    return ob


def parse_hysteria2(uri):
    u = urllib.parse.urlparse(uri)
    q = urllib.parse.parse_qs(u.query)
    return {"type": "hysteria2", "server": u.hostname, "server_port": u.port or 443,
            "password": urllib.parse.unquote(u.username or ""),
            "tls": {"enabled": True, "server_name": q.get("sni", [""])[0] or u.hostname,
                    "insecure": q.get("insecure", ["0"])[0] == "1"}}


PARSERS = {"ss://": parse_ss, "vless://": parse_vless, "trojan://": parse_trojan,
           "vmess://": parse_vmess, "hysteria2://": parse_hysteria2, "hy2://": parse_hysteria2}


def parse_nodes(text):
    out = []
    for line in maybe_b64_decode(text).splitlines():
        line = line.strip()
        for prefix, fn in PARSERS.items():
            if line.startswith(prefix):
                try:
                    ob = fn(line)
                    if ob.get("server") and ob.get("server_port"):
                        out.append(ob)
                except Exception:
                    pass
                break
    return out


def clash_to_singbox(px):
    """Clash proxy dict → sing-box outbound（只处理常见类型/传输）。"""
    typ = px.get("type")
    ob = {"server": px.get("server"), "server_port": int(px.get("port", 443))}
    if typ == "ss":
        ob.update({"type": "shadowsocks", "method": px.get("cipher"),
                   "password": str(px.get("password", ""))})
        if px.get("plugin"):
            return None  # 带插件的先跳过
    elif typ == "vless":
        ob.update({"type": "vless", "uuid": px.get("uuid")})
        if px.get("flow"):
            ob["flow"] = px["flow"]
        if px.get("tls"):
            tls = {"enabled": True, "server_name": px.get("servername") or px.get("server"),
                   "insecure": bool(px.get("skip-cert-verify"))}
            ro = px.get("reality-opts") or {}
            if ro:
                tls["reality"] = {"enabled": True,
                                  "public_key": ro.get("public-key", ""),
                                  "short_id": str(ro.get("short-id", ""))}
            if px.get("client-fingerprint"):
                tls["utls"] = {"enabled": True, "fingerprint": px["client-fingerprint"]}
            ob["tls"] = tls
    elif typ == "vmess":
        ob.update({"type": "vmess", "uuid": px.get("uuid"),
                   "security": px.get("cipher", "auto"),
                   "alter_id": int(px.get("alterId", 0) or 0)})
        if px.get("tls"):
            ob["tls"] = {"enabled": True,
                         "server_name": px.get("servername") or px.get("server")}
    elif typ == "trojan":
        ob.update({"type": "trojan", "password": str(px.get("password", "")),
                   "tls": {"enabled": True,
                           "server_name": px.get("sni") or px.get("servername") or px.get("server"),
                           "insecure": bool(px.get("skip-cert-verify"))}})
    elif typ == "hysteria2":
        ob.update({"type": "hysteria2", "password": str(px.get("password", "")),
                   "tls": {"enabled": True,
                           "server_name": px.get("sni") or px.get("servername") or px.get("server"),
                           "insecure": bool(px.get("skip-cert-verify"))}})
        if px.get("obfs"):
            ob["obfs"] = {"type": px["obfs"], "password": str(px.get("obfs-password", ""))}
    else:
        return None
    net = px.get("network", "tcp")
    if net == "ws":
        wo = px.get("ws-opts") or {}
        headers = {}
        if (wo.get("headers") or {}).get("Host"):
            headers["Host"] = wo["headers"]["Host"]
        ob["transport"] = {"type": "ws", "path": wo.get("path", "/"), "headers": headers}
    elif net == "grpc":
        go = px.get("grpc-opts") or {}
        ob["transport"] = {"type": "grpc", "service_name": go.get("grpc-service-name", "")}
    elif net not in ("tcp", None):
        return None
    return ob


def parse_clash_nodes(text, keywords):
    try:
        import yaml
    except ImportError:
        print("pyyaml missing, clash source skipped")
        return []
    try:
        doc = yaml.safe_load(text)
    except Exception as e:
        print(f"clash yaml parse failed: {e}")
        return []
    out = []
    for px in (doc or {}).get("proxies", []) or []:
        name = str(px.get("name", ""))
        if keywords and not any(k in name for k in keywords):
            continue
        try:
            ob = clash_to_singbox(px)
            if ob and ob.get("server"):
                out.append(ob)
        except Exception:
            pass
    return out


# ---------- sing-box ----------
def build_singbox_config(region_nodes):
    """region_nodes: {region: [outbound,...]} → (config, {region: [socks_port,...]})"""
    inbounds, outbounds, rules, ports = [], [], [], {}
    for region, nodes in region_nodes.items():
        ports[region] = []
        for i, ob in enumerate(nodes):
            tag = f"{region}-{i}"
            ob = dict(ob, tag=tag)
            outbounds.append(ob)
            port = PORT_BASE[region] + i
            inbounds.append({"type": "socks", "tag": f"in-{tag}",
                             "listen": "127.0.0.1", "listen_port": port})
            rules.append({"inbound": [f"in-{tag}"], "outbound": tag})
            ports[region].append(port)
    outbounds.append({"type": "direct", "tag": "direct"})
    cfg = {"log": {"level": "error"},
           "inbounds": inbounds, "outbounds": outbounds,
           "route": {"rules": rules, "final": "direct"}}
    return cfg, ports


def filter_valid_outbounds(sing_box, region_nodes):
    """逐个用 sing-box check 验单节点配置，剔除会让整个进程起不来的坏节点。"""
    kept = {}
    for region, nodes in region_nodes.items():
        good = []
        for n in nodes:
            mini = {"log": {"level": "error"}, "outbounds": [n]}
            tmp = Path("sb_check_tmp.json")
            tmp.write_text(json.dumps(mini), encoding="utf-8")
            try:
                r = subprocess.run([sing_box, "check", "-c", str(tmp)],
                                   capture_output=True, text=True, timeout=20)
                if r.returncode == 0:
                    good.append(n)
            except Exception:
                pass
        kept[region] = good
        print(f"{region}: valid outbounds {len(good)}/{len(nodes)}")
    return kept


def curl_probe(url, socks_port=None, timeout=12):
    """Return (kind, http_code): kind in ok/deny/fail."""
    cmd = ["curl", "-s", "-L", "--max-time", str(timeout), "-A", UA,
           "-w", "\n%{http_code}", url]
    if socks_port:
        cmd[1:1] = ["--socks5-hostname", f"127.0.0.1:{socks_port}"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 5)
        out = r.stdout
        body, _, code = out.rpartition("\n")
        code = int(code) if code.isdigit() else 0
        if code == 200 and body.strip():
            return "ok", code
        if code in (401, 403, 451):
            return "deny", code
        return "fail", code
    except Exception:
        return "fail", 0


def curl_trace_loc(socks_port, timeout=8):
    for url, pat in (("https://www.cloudflare.com/cdn-cgi/trace", r"^loc=([A-Z]{2})"),
                     ("https://ipinfo.io/country", r"^([A-Z]{2})\s*$")):
        cmd = ["curl", "-s", "--max-time", str(timeout),
               "--socks5-hostname", f"127.0.0.1:{socks_port}", url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 3)
            m = re.search(pat, r.stdout, re.M)
            if m:
                return m.group(1)
        except Exception:
            pass
    return None


# ---------- 分类判定（纯函数，可单测） ----------
def classify_channel(country, ev, prev_category):
    """ev: {US/HK/TW/AU: ok/deny/fail/skip/None} → (category, tentative, strong)"""
    tested = {r: v for r, v in ev.items() if v in ("ok", "deny", "fail")}
    oks = [r for r, v in tested.items() if v == "ok"]
    denys = [r for r, v in tested.items() if v == "deny"]
    home = REGION_OF_COUNTRY[country]
    if len(tested) >= 3 and len(oks) == len(tested):
        return "不分地区", False, True
    if ev.get("US") == "ok":
        return "美区", False, bool(denys) or len(oks) >= 2
    non_us_ok = [r for r in oks if r != "US"]
    if len(non_us_ok) == 1 and denys:
        region = non_us_ok[0]
        if country == "hk" and region == "HK":
            # 港台宽容：须至少两个其他探测点明确拒绝才判锁港区
            if len(denys) >= 2:
                return "香港节点", False, True
            return prev_category or "不分地区", True, False
        return CATEGORY_OF_REGION[region], False, True
    if len(non_us_ok) >= 2:
        # 多区可播但美国不行：归来源地（若来源地在可播区内），证据中等
        if home in non_us_ok:
            return CATEGORY_OF_REGION[home], True, False
        return CATEGORY_OF_REGION[non_us_ok[0]], True, False
    # 无 ok 或证据全是 fail：保留原分类；无原分类按来源地暂定
    if prev_category:
        return prev_category, True, False
    return CATEGORY_OF_REGION[home], True, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--streams", default="streams.json")
    ap.add_argument("--state", default="classify_state.json")
    ap.add_argument("--codes", default=None, help="逗号分隔的编号；缺省 = pending_classify.json 或全部")
    ap.add_argument("--sing-box", default="sing-box")
    ap.add_argument("--workdir", default=".")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent
    workdir = Path(args.workdir)
    streams = json.loads((workdir / args.streams).read_text(encoding="utf-8"))
    state_path = root / args.state
    state = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}

    if args.codes:
        wanted = set(args.codes.split(","))
    elif (workdir / "pending_classify.json").exists():
        pend = json.loads((workdir / "pending_classify.json").read_text(encoding="utf-8"))
        wanted = set(pend) if pend else None  # 空清单 = 无待补测 → 全量（手动/季度复检）
    else:
        wanted = None
    targets = [s for s in streams if wanted is None or s["code"] in wanted]
    print(f"targets={len(targets)}")
    if not targets:
        (root / "classify_debug.md").write_text(
            f"# 分类调试报告\n\n- 时间：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}\n- 无目标频道，未探测。\n",
            encoding="utf-8")
        print("nothing to classify")
        return 0

    # 取节点并起 sing-box
    region_nodes, ports = {}, {}
    sb_proc = None
    need_regions = [r for r in ("HK", "TW", "AU")]
    for region in need_regions:
        nodes = []
        for url, kws in CLASH_SOURCES.get(region, []):
            try:
                got = parse_clash_nodes(fetch_text(url), kws)
                print(f"{region}: clash source {url.split('/')[-1]} -> {len(got)} nodes")
                nodes += got
            except Exception as e:
                print(f"clash source failed {region}: {e}")
        for src in NODE_SOURCES[region]:
            try:
                nodes += parse_nodes(fetch_text(src))
            except Exception as e:
                print(f"node source failed {region} {src}: {e}")
            if len(nodes) >= MAX_CANDIDATES:
                break
        # 去重
        seen, uniq = set(), []
        for n in nodes:
            k = (n["type"], n["server"], n["server_port"])
            if k not in seen:
                seen.add(k); uniq.append(n)
        region_nodes[region] = uniq[:MAX_CANDIDATES]
        print(f"{region}: {len(region_nodes[region])} candidate nodes")
    region_nodes = filter_valid_outbounds(args.sing_box, region_nodes)
    cfg, ports = build_singbox_config(region_nodes)
    cfg_path = workdir / "singbox_classify.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    sb_log = open(workdir / "singbox.log", "w")
    try:
        sb_proc = subprocess.Popen([args.sing_box, "run", "-c", str(cfg_path)],
                                   stdout=sb_log, stderr=sb_log)
        time.sleep(3)
        if sb_proc.poll() is not None:
            sb_log.flush()
            tail = (workdir / "singbox.log").read_text(errors="replace")[-1500:]
            print(f"sing-box exited early rc={sb_proc.returncode}:\n{tail}")
            sb_proc = None
    except Exception as e:
        print(f"sing-box start failed: {e}")

    # 每区选出验证过出口国家的节点（最多 2 个）
    debug = [f"# 分类调试报告", "", f"- 时间：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
             f"- sing-box 存活：{sb_proc is not None}"]
    for region in need_regions:
        debug.append(f"- {region}：候选 {len(region_nodes.get(region, []))} 个，端口 {ports.get(region, [])}")
    vantage = {"US": [None]}
    for region in need_regions:
        good = []
        for p in ports.get(region, []):
            loc = curl_trace_loc(p, timeout=15)
            debug.append(f"  - {region} 端口 {p}：loc={loc}")
            if loc == region:
                good.append(p)
            if len(good) >= 2:
                break
        vantage[region] = good
        debug.append(f"- {region}：验证通过 {len(good)} 个")
        print(f"{region}: verified vantages={len(good)}")

    def probe(url, region):
        if not url.startswith(("http://", "https://")):
            return "skip"
        plist = vantage.get(region) or []
        if region != "US" and not plist:
            return None  # 该区无可用探测点 → 无数据
        kind, _ = curl_probe(url, plist[0] if plist else None)
        if kind != "ok":  # 复探确认（换第二个节点再试）
            alt = plist[1] if len(plist) > 1 else (plist[0] if plist else None)
            kind2, _ = curl_probe(url, alt)
            if kind2 == "ok":
                return "ok"
            if kind == "deny" and kind2 == "deny":
                return "deny"
            return kind if kind == "deny" or kind2 == "fail" else kind2
        return kind

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    changed = 0
    for s in targets:
        ev = {}
        for region in ("US", "HK", "TW", "AU"):
            if region == REGION_OF_COUNTRY[s["country"]] or region == "US" or vantage.get(region):
                ev[region] = probe(s["url"], region)
            else:
                ev[region] = None
        prev = state.get(s["code"], {}).get("category")
        category, tentative, strong = classify_channel(s["country"], ev, prev)
        if prev and category != prev and not strong:
            category, tentative = prev, True  # 证据不硬，不搬家
        state[s["code"]] = {"category": category, "url": s["url"],
                            "evidence": ev, "checked": today, "tentative": tentative}
        changed += 1
        print(f'{s["code"]} {s["name"]}: {ev} -> {category}{" (tentative)" if tentative else ""}')

    if sb_proc:
        sb_proc.terminate()
    try:
        sb_tail = (workdir / "singbox.log").read_text(errors="replace")[-2000:]
        debug += ["", "## sing-box 日志尾部", "", "```", sb_tail, "```"]
    except Exception:
        pass
    (root / "classify_debug.md").write_text("\n".join(debug) + "\n", encoding="utf-8")
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    pend = workdir / "pending_classify.json"
    if pend.exists() and not args.codes:
        pend.unlink()
    print(f"classified={changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
