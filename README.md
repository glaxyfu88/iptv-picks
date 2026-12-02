# iptv-picks

自用 IPTV 精选列表生成器：从 [iptv-org](https://github.com/iptv-org/iptv) 的公开免费频道（FTA）列表里，按一份定版白名单筛出香港、台湾、美国、澳洲共 70 个频道，生成一份可直接订阅的播放列表。

## 订阅（电视端只需加这一次）

```
https://raw.githubusercontent.com/glaxyfu88/iptv-picks/main/playlist.m3u
```

在播放器（TiviMate、Kodi 等）里添加上面这条订阅，并给它设一个定时更新（每天或每周），之后列表内容自动保持最新，不用再换链接。

## 它怎么工作

- GitHub Actions 每周一自动跑一次 `generate.py --probe`（也可以在 Actions 页手动 Run workflow）。
- 生成器按 `channels.json` 的匹配规则，从 iptv-org 四地列表（hk/tw/us/au）各挑每个频道的一条流，写出 `playlist.m3u`；每次生成的结果和状态记在 `status.md`。
- 同频道有多条流时留备源：主源探活明确死亡（HTTP 404/410）时自动换备源。403、超时多半是地区限制或临时故障，不据此删台。
- 本轮找不到或确认失效的台进 `status.md` 的「待恢复」区，下一轮自动重试，恢复了自动回到列表。

## 说明

- 本仓库只做筛选和整理，不托管任何直播流；频道能否播放取决于源站状态和观看端的网络地区，个别台可能有地区限制。
- 白名单（`channels.json`）是 2026-12-02 定版的 70 个频道：香港 15、台湾 18、美国 26、澳洲 11，以新闻、财经、体育、电影、娱乐和各地主力综合台为主。
