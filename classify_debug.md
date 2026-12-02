# 分类调试报告

- 时间：2026-12-02 07:44 UTC
- sing-box 存活：True
- HK：候选 12 个，端口 [12101, 12102, 12103, 12104, 12105, 12106, 12107, 12108, 12109, 12110, 12111, 12112]
- TW：候选 12 个，端口 [12201, 12202, 12203, 12204, 12205, 12206, 12207, 12208, 12209, 12210, 12211, 12212]
- AU：候选 12 个，端口 [12301, 12302, 12303, 12304, 12305, 12306, 12307, 12308, 12309, 12310, 12311, 12312]
  - HK 端口 12101：loc=None
  - HK 端口 12102：loc=None
  - HK 端口 12103：loc=None
  - HK 端口 12104：loc=None
  - HK 端口 12105：loc=None
  - HK 端口 12106：loc=None
  - HK 端口 12107：loc=None
  - HK 端口 12108：loc=None
  - HK 端口 12109：loc=HK
  - HK 端口 12110：loc=None
  - HK 端口 12111：loc=None
  - HK 端口 12112：loc=None
- HK：验证通过 1 个
  - TW 端口 12201：loc=None
  - TW 端口 12202：loc=TW
  - TW 端口 12203：loc=TW
- TW：验证通过 2 个
  - AU 端口 12301：loc=None
  - AU 端口 12302：loc=None
  - AU 端口 12303：loc=None
  - AU 端口 12304：loc=None
  - AU 端口 12305：loc=None
  - AU 端口 12306：loc=None
  - AU 端口 12307：loc=None
  - AU 端口 12308：loc=None
  - AU 端口 12309：loc=None
  - AU 端口 12310：loc=None
  - AU 端口 12311：loc=None
  - AU 端口 12312：loc=None
- AU：验证通过 0 个

## sing-box 日志尾部

```
n[AU-4]: unexpected HTTP response status: 403
[31mERROR[0m[0127] [[38;5;134m3504717942[0m 5.0s] connection: open connection to www.cloudflare.com:443 using outbound/vless[AU-5]: dial tcp 13.211.155.89:443: i/o timeout
[31mERROR[0m[0132] [[38;5;193m2268873393[0m 5.0s] connection: open connection to ipinfo.io:443 using outbound/vless[AU-5]: dial tcp 13.211.155.89:443: i/o timeout
[31mERROR[0m[0133] [[38;5;75m140652347[0m 644ms] connection: open connection to www.cloudflare.com:443 using outbound/vless[AU-6]: reality verification failed
[31mERROR[0m[0133] [[38;5;77m422655037[0m 597ms] connection: open connection to ipinfo.io:443 using outbound/vless[AU-6]: reality verification failed
[31mERROR[0m[0133] [[38;5;224m1269850375[0m 295ms] connection: open connection to www.cloudflare.com:443 using outbound/trojan[AU-7]: dial tcp 87.121.33.93:443: connect: connection refused
[31mERROR[0m[0134] [[38;5;207m2391103423[0m 150ms] connection: open connection to ipinfo.io:443 using outbound/trojan[AU-7]: dial tcp 87.121.33.93:443: connect: connection refused
[31mERROR[0m[0139] [[38;5;103m2219607[0m 5.4s] connection: open connection to www.cloudflare.com:443 using outbound/trojan[AU-8]: dial tcp 87.121.33.158:443: i/o timeout
[31mERROR[0m[0144] [[38;5;226m2931007698[0m 5.0s] connection: open connection to ipinfo.io:443 using outbound/trojan[AU-8]: dial tcp 87.121.33.158:443: i/o timeout
[31mERROR[0m[0144] [[38;5;115m2450747747[0m 147ms] connection: open connection to www.cloudflare.com:443 using outbound/shadowsocks[AU-9]: dial tcp 82.117.225.66:20003: connect: connection refused
[31mERROR[0m[0144] [[38;5;223m2737112271[0m 148ms] connection: open connection to ipinfo.io:443 using outbound/shadowsocks[AU-9]: dial tcp 82.117.225.66:20003: connect: connection refused
[31mERROR[0m[0257] [[38;5;193m1502704637[0m 15.16s] connection: open connection to 9now-livestreams-fhd-t.akamaized.net:443 using outbound/vmess[HK-8]: context deadline exceeded

```
