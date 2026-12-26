# 合并报告

生成时间：2026-12-27 05:01 (UTC+8)

- 重写规则 **6191** 条
- 主机名 **2768** 个（其中自动推导 3 个）
- 过滤规则 **2959** 条
- 丢弃/跳过 **34** 条
- 同 pattern 多类型冲突 **141** 组（QuanX 按命中顺序生效，一般无需处理）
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
| 7 | rewrite.snippet | ✅ 成功 | 1610 | 2685 | 950 | 97 | 366135 B |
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
| 28 | XiaoMaoHuanXiu.js | 🟡 缓存 | 2 | 0 | 1 | 0 | 抓取失败，用缓存：HTTPError: HTTP Error 503: Backend.max_conn reached |
| 29 | UnblockURLinWeChat.conf | ✅ 成功 | 1 | 0 | 0 | 0 | 677 B |
| 30 | adultramax.conf | ✅ 成功 | 4195 | 195 | 700 | 4343 | 800435 B |
| 31 | StartUpAds.conf | ✅ 成功 | 1 | 0 | 0 | 503 | 61746 B |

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
- **adultramax.conf**：无法识别行 × 34

## 冲突（同 pattern 多种类型，前 20 组）

- `(?i)^https:\/\/api\.weibo\.cn\/2\/comments\/build_comments\?` → jsonjq-response-body / script-response-body
- `^http?:\/\/(discardrp|startup)\.umetrip\.com\/gateway\/api\/umetrip\/native` → reject / reject-200
- `^http?:\/\/wallpaper.soutushenqi.com\/v\d\/config` → request-body / script-response-body
- `^https:\/\/a\.line\.me\/cs\/v\d\/oa$` → reject / reject-200
- `^https:\/\/a\.line\.me\/er\/l.*\/v\d\/event\/image` → reject-200 / reject-img
- `^https:\/\/a\.line\.me\/er\/lads\/v\d\/ei\?` → reject-200 / reject-img
- `^https:\/\/a\.line\.me\/lass\/api\/v\d\/ads$` → reject / reject-200
- `^https:\/\/a\.line\.me\/oa\/v\d\/e$` → reject / reject-200
- `^https:\/\/crs-event\.line\.me\/v\d\/imp` → reject / reject-200
- `^https:\/\/d\.line-scdn\.net\/lcp-prod-photo\/20.+\.(jpg|jpeg|png)` → reject-200 / reject-img
- `^https:\/\/obs\.line-scdn\.net\/0h.+\/(o|m)\d+x\d+$` → reject / reject-200
- `^https:\/\/obs\.line-scdn\.net\/0h.+\/\d+p\.mp4$` → reject / reject-200
- `^https:\/\/obs\.line-scdn\.net\/0hGH\d` → reject / reject-200
- `^https:\/\/obs\.line-scdn\.net\/r\/linecrs\/.+\/m180x180$` → reject-200 / reject-img
- `^https:\/\/scdn\.line-apps\.com\/lan\/document\/pageEvent\/line\/ios\/` → reject / reject-200
- `^https:\/\/scdn\.line-apps\.com\/lan\/image\/line\/bannerImageEvent\/` → reject / reject-200
- `^https:\/\/sch\.line\.me\/api\/v\d\/ads$` → reject / reject-200
- `^https:\/\/uts-front\.line-apps\.com\/event$` → reject / reject-200
- `^https:\/\/uts-front\.line-apps\.com\/settings$` → reject / reject-200
- `^https:\/\/w\.line\.me\/adp\/api\/ad\/v\d\/` → reject / reject-200

## 丢弃明细（前 40 条）

- `revenuecat.vip.js` — 无法识别的规则行（样本）
  `***********************************/`
- `buyitunes.vip.js` — 无法识别的规则行（样本）
  `***********************************/`
- `rewrite.snippet` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/capi\.lkcoffee\.com\/resource\/m\/sys\/app\/adposNew`
- `rewrite.snippet` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/(ec|c)api\.lkcoffee\.com\/resource\/m\/eorder\/product\/popAppTagProductList`
- `rewrite.snippet` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/m\.lkcoffee\.com\/ecapi\/resource\/m\/member\/exchange\/page`
- `rewrite.snippet` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/m\.lkcoffee\.com\/capi\/resource\/m\/growUp\/main`
- `rewrite.snippet` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/img0[1-9]{1}\.luckincoffeecdn\.com\/group\d/M00/[A-Z0-9]{2}/[A-Z0-9]{2}/[a-zA-Z0-9]{29}\.(jpg|jpeg)_\.webp`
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
- `adultramax.conf` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/m\.lkcoffee\.com\/ecapi\/resource\/m\/member\/exchange\/page`
- `adultramax.conf` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/m\.lkcoffee\.com\/capi\/resource\/m\/growUp\/main`
- `adultramax.conf` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/img0[1-9]{1}\.luckincoffeecdn\.com\/group\d/M00/[A-Z0-9]{2}/[A-Z0-9]{2}/[a-zA-Z0-9]{29}\.(jpg|jpeg)_\.webp`
- `adultramax.conf` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/capi\.lkcoffee\.com\/resource\/m\/sys\/app\/adposNew`
- `adultramax.conf` — 命中排除规则（local/exclude.txt 或专项独占），已排除
  `^https?:\/\/(ec|c)api\.lkcoffee\.com\/resource\/m\/eorder\/product\/popAppTagProductList`
- `adultramax.conf` — 无法识别的规则行（样本）
  `^https?:\/\/weibointl\.api\.weibo\.cn\/portal\.php\?a=trends& WeiboOverseas url-and-header jsonjq-response-body 'del(.data.banner)'`
- `adultramax.conf` — 无法识别的规则行（样本）
  `^https?:\/\/weibointl\.api\.weibo\.cn\/portal\.php\?a=get_searching_info WeiboOverseas url-and-header reject-dict`
- `adultramax.conf` — 无法识别的规则行（样本）
  `^https?:\/\/weibointl\.api\.weibo\.cn\/portal\.php\?(ct=(feed&a=trends|user&a=get_searching_info)|a=(get_coopen_ads|user_center|search_topic|open_app&auth|icon_`
- `adultramax.conf` — 主机名格式非法，已丢弃
  `hostname: -i.vip.iqiyi.com`
