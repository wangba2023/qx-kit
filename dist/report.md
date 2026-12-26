# 合并报告

生成时间：2026-12-26 19:51 (UTC+8)

- 重写规则 **2454** 条
- 主机名 **2759** 个（其中自动推导 2 个）
- 过滤规则 **2769** 条
- 丢弃/跳过 **20** 条
- 同 pattern 多类型冲突 **109** 组（QuanX 按命中顺序生效，一般无需处理）
- 本地手工补充 **0** 条

## 各源状态

| # | 来源 | 状态 | 重写 | 过滤 | 主机名 | 重复 | 说明 |
|---|---|---|---|---|---|---|---|
| 1 | Soul.snippet | ✅ 成功 | 18 | 0 | 18 | 0 | 3455 B |
| 2 | Didichuxing.snippet | ✅ 成功 | 24 | 16 | 19 | 0 | 6147 B |
| 3 | cmcc-ad-clean.snippet | ✅ 成功 | 4 | 0 | 2 | 0 | 1100 B |
| 4 | JDPure.qx.conf | ✅ 成功 | 16 | 0 | 49 | 0 | 5622 B |
| 5 | revenuecat.vip.js | ✅ 成功 | 2 | 0 | 2 | 0 | 16475 B |
| 6 | buyitunes.vip.js | ✅ 成功 | 1 | 0 | 1 | 0 | 11438 B |
| 7 | rewrite.snippet | ✅ 成功 | 1615 | 2685 | 950 | 97 | 366135 B |
| 8 | Maoyan.snippet | ✅ 成功 | 9 | 0 | 6 | 0 | 2420 B |
| 9 | Tieba.Lite.qxrewrite | ✅ 成功 | 14 | 0 | 2 | 0 | 4373 B |
| 10 | XiaoMaoXiaoHongShu.js | ✅ 成功 | 23 | 0 | 2 | 0 | 5332 B |
| 11 | WxPureDominion.snippet | ✅ 成功 | 29 | 0 | 6 | 5 | 3144 B |
| 12 | MT.snippet | ✅ 成功 | 10 | 42 | 6 | 0 | 3442 B |
| 13 | Pinduoduo.snippet | ✅ 成功 | 3 | 18 | 0 | 0 | 1295 B |
| 14 | Youtube.snippet | ✅ 成功 | 13 | 0 | 4 | 0 | 2234 B |
| 15 | YouTube.HomeFeedAdBlock.sgmodule | ✅ 成功 | 1 | 0 | 0 | 0 | 846 B |
| 16 | YoutubeAds.conf | ✅ 成功 | 3 | 0 | 0 | 3 | 1899 B |
| 17 | Soul.snippet | ✅ 成功 | 0 | 0 | 0 | 18 | 3455 B |
| 18 | Adblock4limbo.conf | ✅ 成功 | 129 | 0 | 456 | 0 | 40398 B |
| 19 | bdpan.unlock.js | ✅ 成功 | 2 | 0 | 0 | 0 | 48752 B |
| 20 | XiaoHongShuAds.conf | ✅ 成功 | 25 | 0 | 0 | 0 | 3980 B |
| 21 | XiaoHongShuBlockVideo.conf | ✅ 成功 | 1 | 0 | 0 | 0 | 919 B |
| 22 | BiliBiliAds.conf | ✅ 成功 | 27 | 0 | 7 | 0 | 14805 B |
| 23 | bili_view_ad_rewrite.snippet | ✅ 成功 | 10 | 0 | 2 | 0 | 1995 B |
| 24 | iRingo.WeatherKit.snippet | ✅ 成功 | 5 | 3 | 1 | 0 | 1988 B |
| 25 | XiaoMaoScanningAlmighty.js | ✅ 成功 | 1 | 0 | 1 | 0 | 1193 B |
| 26 | XiaoMaoWenZhenBaZi.js | ✅ 成功 | 1 | 0 | 1 | 0 | 877 B |
| 27 | XiaoMaoXiaoShuiMian.js | ✅ 成功 | 4 | 0 | 0 | 0 | 1371 B |
| 28 | XiaoMaoHuanXiu.js | ✅ 成功 | 2 | 0 | 1 | 0 | 1064 B |
| 29 | UnblockURLinWeChat.conf | ✅ 成功 | 1 | 0 | 0 | 0 | 677 B |
| 30 | adultramax.conf | ❌ 失败 | 0 | 0 | 0 | 0 | HTTPError: HTTP Error 429: Too Many Requests |
| 31 | StartUpAds.conf | ✅ 成功 | 461 | 5 | 198 | 38 | 61746 B |

## 抓取失败（已回退缓存或跳过）

- `adultramax.conf`：HTTPError: HTTP Error 429: Too Many Requests
  https://yfamilys.com/rewrite/adultramax.conf

## 未合并的构造（QuanX 无等价写法）

- **revenuecat.vip.js**：无法识别行 × 1
- **buyitunes.vip.js**：无法识别行 × 1
- **rewrite.snippet**：无法识别行 × 46
- **XiaoMaoXiaoHongShu.js**：无法识别行 × 1
- **bdpan.unlock.js**：无法识别行 × 1
- **XiaoMaoScanningAlmighty.js**：无法识别行 × 1
- **XiaoMaoWenZhenBaZi.js**：无法识别行 × 1
- **XiaoMaoXiaoShuiMian.js**：无法识别行 × 1
- **XiaoMaoHuanXiu.js**：无法识别行 × 1

## 冲突（同 pattern 多种类型，前 20 组）

- `^https?://ssp\.dzh\.com\.cn/v2api/adgroupjson` → reject / reject-200
- `^https?:\/\/(app\.bilibili\.com|grpc\.biliapi\.net)\/bilibili\.app\.interface\.v1\.Search\/Default` → reject / reject-200
- `^https?:\/\/(mobile|shop)\.laichon\.com\/api\/(v1\/goods\/goodsList|exposureAdvStatistics|getWebAdvList)` → reject / reject-200
- `^https?:\/\/(s3plus|flowplus)\.meituan\.net\/v\d\/\w+\/linglong\/\w+\.(gif|jpg|mp4)` → reject-200 / reject-img
- `^https?:\/\/.*\/yyting\/advertclient\/ClientAdvertList.action` → reject / reject-200
- `^https?:\/\/.*mangaapi\.manhuaren\.\w{2,4}\/v\d\/ad` → reject / reject-200
- `^https?:\/\/.*mangaapi\.manhuaren\.\w{2,4}\/v\d\/public\/(getStartUpMessage|getStartPageAds|getShelfActivity)` → reject / reject-200
- `^https?:\/\/103\.91\.210\.141\:2515\/xgapp\.php\/v2\/top_notice` → reject / reject-200
- `^https?:\/\/[\w-]+\.googlevideo\.com\/initplayback(?:\?.*)?$` → script-request-body / script-response-body
- `^https?:\/\/\w+\.kakamobi\.cn\/api\/open\/v\d\/advert-sdk\/` → reject / reject-200
- `^https?:\/\/a\.qiumibao\.com\/ios\/config\/\?version_code=` → reject / reject-200
- `^https?:\/\/acs\.m\.taobao\.com\/gw\/mtop\.alimama\.etao\.config\.query\/.+?etao_advertise` → reject / reject-dict
- `^https?:\/\/acs\.m\.taobao\.com\/gw\/mtop\.etao\.noah\.query\/.+tao_splash` → reject / reject-dict
- `^https?:\/\/adapi\.izuiyou\.com\/` → reject / reject-200
- `^https?:\/\/adpai\.thepaper\.cn\/.+&ad=` → reject / reject-200
- `^https?:\/\/adx-cn\.anythinktech\.com\/bid` → reject-200 / reject-dict
- `^https?:\/\/afd\.baidu\.com\/afd\/entry` → reject / reject-img
- `^https?:\/\/api-new\.app\.acfun\.cn\/rest\/app\/flash\/screen\/` → reject / reject-200
- `^https?:\/\/api3\.cls\.cn\/v1\/boot\/ad` → reject / reject-200
- `^https?:\/\/api4\.bybutter\.com\/v\d\/app\/placements\/\d\/advertisements` → reject / reject-200

## 丢弃明细（前 40 条）

- `revenuecat.vip.js` — 无法识别的规则行（样本）
  `***********************************/`
- `buyitunes.vip.js` — 无法识别的规则行（样本）
  `***********************************/`
- `rewrite.snippet` — 无法识别的规则行（样本）
  `^http:\/\/.+\/amdc\/mobileDispatch %E8%8F%9C%E9%B8%9F%E8%A3%B9%E8%A3%B9* url-and-header reject`
- `rewrite.snippet` — 无法识别的规则行（样本）
  `^https?:\/\/api\.weibo\.cn\/\d\/(cardlist\?v_f=\d|ad\/weibointl\?) WeiboOverseas url-and-header echo-response text/html echo-response https://raw.githubusercont`
- `rewrite.snippet` — 无法识别的规则行（样本）
  `^https?:\/\/weibointl\.api\.weibo\.cn\/portal\.php\?a=hot_search_users WeiboOverseas url-and-header echo-response text/html echo-response https://raw.githubuser`
- `rewrite.snippet` — 主机名格式非法，已丢弃
  `hostname: -i.vip.iqiyi.com`
- `XiaoMaoXiaoHongShu.js` — 无法识别的规则行（样本）
  `********************************/`
- `YouTube.HomeFeedAdBlock.sgmodule` — 规则类型 AND 无 QuanX 等价写法
  `AND,((DOMAIN,youtubei.googleapis.com),(PROTOCOL,UDP)),REJECT`
- `YoutubeAds.conf` — 主机名格式非法，已丢弃
  `hostname: -redirector*.googlevideo.com`
- `Adblock4limbo.conf` — 主机名格式非法，已丢弃
  `hostname: -www.colamanga.com`
- `Adblock4limbo.conf` — 主机名格式非法，已丢弃
  `hostname: -colamanga.com`
- `bdpan.unlock.js` — 无法识别的规则行（样本）
  `****************/`
- `BiliBiliAds.conf` — 主机名格式非法，已丢弃
  `hostname: -broadcast.chat.bilibili.com`
- `BiliBiliAds.conf` — 主机名格式非法，已丢弃
  `hostname: -cm.bilibili.com`
- `BiliBiliAds.conf` — 主机名格式非法，已丢弃
  `hostname: -*cdn*.biliapi.net`
- `BiliBiliAds.conf` — 主机名格式非法，已丢弃
  `hostname: -*tracker*.biliapi.net`
- `XiaoMaoScanningAlmighty.js` — 无法识别的规则行（样本）
  `***************/`
- `XiaoMaoWenZhenBaZi.js` — 无法识别的规则行（样本）
  `***************/`
- `XiaoMaoXiaoShuiMian.js` — 无法识别的规则行（样本）
  `********************************/`
- `XiaoMaoHuanXiu.js` — 无法识别的规则行（样本）
  `********************************/`
