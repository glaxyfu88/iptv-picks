# 分类调试报告

- 时间：2026-12-02 08:13 UTC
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
25.227.210.55:1004: i/o timeout
[31mERROR[0m[1304] [[38;5;74m2721566266[0m 10.18s] connection: connection download closed: remote error: dial tcp4 125.227.210.55:1004: i/o timeout
[31mERROR[0m[1394] [[38;5;43m2260172315[0m 10.59s] connection: connection download closed: remote error: dial tcp4 45.140.223.193:80: i/o timeout
[31mERROR[0m[1404] [[38;5;104m1106181976[0m 10.35s] connection: connection download closed: remote error: dial tcp4 45.140.223.193:80: i/o timeout
[31mERROR[0m[1486] [[38;5;143m1714692735[0m 10.41s] connection: connection download closed: remote error: dial tcp4 43.250.83.235:443: i/o timeout
[31mERROR[0m[1496] [[38;5;192m1253512487[0m 10.22s] connection: connection download closed: remote error: dial tcp4 43.250.83.235:443: i/o timeout
[31mERROR[0m[1527] [[38;5;229m2466779138[0m 15.19s] connection: open connection to 85.237.89.160:9590 using outbound/vmess[HK-8]: context deadline exceeded
[31mERROR[0m[1637] [[38;5;116m4151732580[0m 10.29s] connection: connection download closed: remote error: dial tcp4 43.250.83.235:443: i/o timeout
[31mERROR[0m[1647] [[38;5;99m3409053267[0m 10.20s] connection: connection download closed: remote error: dial tcp4 43.250.83.235:443: i/o timeout
[31mERROR[0m[1685] [[38;5;116m487018596[0m 15.20s] connection: open connection to abc-iview-mediapackagestreams-1.akamaized.net:443 using outbound/vmess[HK-8]: context deadline exceeded
[31mERROR[0m[1712] [[38;5;213m3595955653[0m 798ms] connection: connection upload closed: stream 288 canceled by remote with error code 0
[31mERROR[0m[1713] [[38;5;33m552871697[0m 574ms] connection: connection upload closed: stream 140 canceled by remote with error code 0
[31mERROR[0m[1716] [[38;5;188m1577569323[0m 648ms] connection: connection upload closed: stream 292 canceled by remote with error code 0
[31mERROR[0m[1716] [[38;5;114m2638056034[0m 394ms] connection: connection upload closed: stream 144 canceled by remote with error code 0

```
