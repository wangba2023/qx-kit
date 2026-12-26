#!/usr/bin/env python3
"""qx-adblock.py —— Quantumult X 去广告规则：抓取合并 + 逐条归属注释 + 出表

单文件、只用 Python 标准库，拷走这一个 .py 就能跑。

用法：
    python qx-adblock.py all                     # 全流程：合并 -> 注释 -> 出表
    python qx-adblock.py merge                   # 只抓取合并（写 <outdir>/src）
    python qx-adblock.py annotate                # 只注释（读 <srcdir>，写 <outdir>）
    python qx-adblock.py table                   # 只出表（读 <srcdir>，写 <outdir>/tables）
    python qx-adblock.py strip IN.list OUT.list  # 注释版还原成纯净规则

参数：
    --urls urls.txt      规则源清单
    --outdir output      产物根目录
    --srcdir output/src  注释/出表的输入目录
"""
import argparse
import collections
import csv
import hashlib
import os
import re
import sys
import time
import urllib.request

# ======================= ① 品牌字典 =======================
# 域名 -> (归属网站-App-SDK, 具体作用)。想让它认得更多站，往 B.update({...}) 里加一行即可。
B = {
# ============ 字节跳动 ============
"byteimg.com": ("字节跳动·图片CDN", "抖音/今日头条图文与广告素材分发"),
"bytedance.com": ("字节跳动", "自有埋点统计与广告配置下发"),
"byteoversea.com": ("字节跳动·海外", "TikTok/Helo 海外埋点日志上报"),
"snssdk.com": ("字节跳动·客户端SDK", "抖音/头条客户端行为埋点与广告请求"),
"pglstatp-toutiao.com": ("字节跳动·穿山甲", "穿山甲联盟广告曝光/点击上报"),
"pangle.io": ("字节跳动·穿山甲(Pangle)", "穿山甲海外广告SDK请求与素材"),
"pangle-sg.com": ("字节跳动·穿山甲(Pangle)", "穿山甲海外广告SDK"),
"zjslog.com": ("字节跳动·穿山甲", "穿山甲广告SDK日志上报"),
"pangolin-sdk-toutiao.com": ("字节跳动·穿山甲", "穿山甲广告SDK服务端交互"),
"toutiao.com": ("今日头条", "信息流广告与埋点请求"),
"ixigua.com": ("西瓜视频", "视频贴片/信息流广告请求"),
"douyin.com": ("抖音", "抖音广告与埋点上报"),
"douyincdn.com": ("抖音·CDN", "抖音视频与广告素材分发"),
"amemv.com": ("抖音", "抖音素材/埋点域名"),
"bytedns.com": ("字节跳动·DNS", "字节系域名解析与调度"),
"bytegoofy.com": ("字节跳动·B端", "企业服务埋点"),
"volces.com": ("火山引擎", "云服务接口与数据上报"),
"fanqienovel.com": ("番茄小说", "番茄小说阅读页广告与埋点"),
"dongchedi.com": ("懂车帝", "汽车资讯广告与埋点"),
"doubao.com": ("豆包", "豆包产品埋点上报"),
# ============ 腾讯 ============
"gdt.qq.com": ("腾讯·广点通", "广点通信息流/激励视频广告请求"),
"e.qq.com": ("腾讯广告", "腾讯广告曝光点击统计"),
"ads.qq.com": ("腾讯广告", "广告投放接口"),
"l.qq.com": ("腾讯·灯塔", "腾讯灯塔数据上报"),
"beacon.qq.com": ("腾讯·灯塔", "App 行为埋点上报"),
"bugly.qq.com": ("腾讯·Bugly", "崩溃与异常上报"),
"gtimg.com": ("腾讯·图片CDN", "腾讯系图片/素材分发"),
"gtimg.cn": ("腾讯·图片CDN", "腾讯系静态资源分发"),
"qpic.cn": ("腾讯·图片CDN", "QQ/微信图片分发"),
"qq.com": ("腾讯", "腾讯系业务请求与埋点"),
"tencent.com": ("腾讯", "腾讯官网/业务接口"),
"weixin.qq.com": ("微信", "微信网页接口与埋点"),
"qlogo.cn": ("腾讯·QQ", "QQ 头像资源"),
"idqqimg.com": ("腾讯·QQ", "QQ 静态资源"),
"myapp.com": ("腾讯", "腾讯系业务域名"),
"tencentmusic.com": ("腾讯音乐", "QQ音乐/酷我接口与埋点"),
"tencent-cloud.net": ("腾讯云", "云服务接口"),
"tcb.qcloud.la": ("腾讯云开发", "云函数接口"),
# ============ 阿里 / 阿里妈妈 ============
"tanx.com": ("阿里妈妈·Tanx", "Tanx 广告交易平台竞价请求"),
"alimama.com": ("阿里妈妈", "淘宝客/联盟广告素材与点击统计"),
"simba.taobao.com": ("阿里妈妈", "淘宝客推广点击统计"),
"mmstat.com": ("阿里妈妈", "广告效果统计与电商行为埋点"),
"umeng.com": ("阿里·友盟+", "友盟 App 统计 SDK 上报"),
"umtrack.com": ("阿里·友盟+", "友盟归因与埋点统计"),
"cnzz.com": ("阿里·友盟 CNZZ", "网站流量统计脚本"),
"alibaba.com": ("阿里巴巴", "B2B 站点接口"),
"alicdn.com": ("阿里·CDN", "淘宝/天猫静态资源与广告素材"),
"aliyuncs.com": ("阿里云", "OSS/日志服务数据上报"),
"alipay.com": ("支付宝", "支付与埋点接口"),
"alipayobjects.com": ("支付宝", "小程序静态资源"),
"taobao.com": ("淘宝", "页面接口与推荐埋点"),
"tmall.com": ("天猫", "页面接口与广告位"),
"tbcdn.cn": ("淘宝·CDN", "静态资源分发"),
"mmstat.cn": ("阿里妈妈", "广告统计"),
# ============ 百度 ============
"pos.baidu.com": ("百度联盟", "百度联盟广告位请求"),
"mobads.baidu.com": ("百度·百青藤", "百青藤移动广告 SDK"),
"cpro.baidu.com": ("百度联盟", "百度联盟广告创意加载"),
"hm.baidu.com": ("百度统计", "网站访问统计脚本"),
"wangmeng.baidu.com": ("百度网盟", "网盟展示广告"),
"bdstatic.com": ("百度·CDN", "百度静态资源分发"),
"bdimg.com": ("百度·CDN", "百度图片资源"),
"bdurl.net": ("百度", "短链跳转统计"),
"baidubce.com": ("百度智能云", "云服务接口"),
"tieba.baidu.com": ("百度贴吧", "贴吧广告位与埋点"),
"baidu.com": ("百度", "搜索/信息流广告与埋点"),
# ============ 快手 ============
"kuaishou.com": ("快手", "快手广告与埋点上报"),
"gifshow.com": ("快手", "快手客户端接口与埋点"),
"kwai.com": ("快手·海外(Kwai)", "海外短视频广告与埋点"),
"yximgs.com": ("快手·图片CDN", "快手图片/广告素材分发"),
"kwimgs.com": ("快手·图片CDN", "快手静态素材"),
"kwaicdn.com": ("快手·CDN", "视频与广告素材分发"),
"kuaishouzt.com": ("快手·磁力引擎", "广告投放数据上报"),
"adkwai.com": ("快手·磁力引擎", "快手联盟广告请求"),
"kuaishouad.com": ("快手·磁力引擎", "快手广告接口"),
# ============ 手机厂商 ============
"miui.com": ("小米·MIUI", "系统广告位与行为追踪上报"),
"xiaomi.com": ("小米", "小米账号/云服务与广告接口"),
"mi.com": ("小米商城", "商城接口与推荐埋点"),
"miui.net": ("小米·MIUI", "系统服务与埋点"),
"sec.xiaomi.com": ("小米·广告", "小米效果广告投放统计"),
"oppomobile.com": ("OPPO/欢太", "ColorOS 系统广告与埋点上报"),
"heytapmobi.com": ("OPPO·欢太", "欢太广告 SDK 与统计"),
"allawntech.com": ("OPPO/欢太", "广告归因统计"),
"vivo.com.cn": ("vivo", "vivo 系统广告与埋点"),
"vivoglobal.com": ("vivo·海外", "海外机型广告与统计"),
"huawei.com": ("华为", "华为账号/云服务与广告接口"),
"hicloud.com": ("华为云", "云服务接口"),
"dbankcdn.com": ("华为·CDN", "华为云图片资源"),
"meizu.com": ("魅族", "Flyme 系统广告与埋点"),
"meizu.cn": ("魅族", "系统服务接口"),
"samsung.com": ("三星", "三星账号/服务与广告接口"),
"samsungapps.com": ("三星应用商店", "应用商店推荐与统计"),
"samsungads.com": ("三星广告", "三星广告平台请求"),
"transsion.com": ("传音", "传音海外机型系统广告与埋点"),
# ============ 内容 / 视频 / 阅读 ============
"weibo.com": ("微博", "微博信息流广告与埋点"),
"weibo.cn": ("微博", "微博移动端接口"),
"sina.com.cn": ("新浪", "门户广告位与统计"),
"sinaimg.cn": ("新浪·图片CDN", "微博图片/广告素材"),
"zhihu.com": ("知乎", "知乎信息流广告与埋点"),
"zhimg.com": ("知乎·图片CDN", "知乎图片与广告素材"),
"xiaohongshu.com": ("小红书", "信息流广告与埋点上报"),
"xhscdn.com": ("小红书·CDN", "笔记图片与广告素材"),
"bilibili.com": ("哔哩哔哩", "B站广告与播放埋点"),
"hdslb.com": ("B站·图片CDN", "封面/广告素材分发"),
"biliapi.net": ("B站·API", "客户端接口与埋点"),
"iqiyi.com": ("爱奇艺", "贴片广告与播放埋点"),
"qiyi.com": ("爱奇艺", "视频接口与广告请求"),
"71.am": ("爱奇艺·广告", "爱奇艺广告投放统计"),
"iqiyi.cn": ("爱奇艺", "客户端接口"),
"youku.com": ("优酷", "贴片广告与播放埋点"),
"ykimg.com": ("优酷·图片CDN", "封面与广告素材"),
"mgtv.com": ("芒果TV", "视频广告与埋点"),
"hitv.com": ("芒果TV", "视频接口"),
"sohu.com": ("搜狐", "门户/视频广告位与统计"),
"itc.cn": ("搜狐", "图片与静态资源"),
"163.com": ("网易", "网易新闻/邮箱广告位与埋点"),
"126.net": ("网易·CDN", "网易静态资源与水印"),
"127.net": ("网易·NOS", "对象存储与图片处理"),
"netease.com": ("网易", "业务接口与埋点"),
"youdao.com": ("网易有道", "词典业务与埋点"),
"music.163.com": ("网易云音乐", "音乐播放埋点"),
"kugou.com": ("酷狗音乐", "开屏/音频广告与埋点"),
"kugou.net": ("酷狗音乐", "接口与资源"),
"ximalaya.com": ("喜马拉雅", "音频广告与播放埋点"),
"xmcdn.com": ("喜马拉雅·CDN", "音频与广告素材"),
"qingting.fm": ("蜻蜓FM", "音频广告与埋点"),
"qidian.com": ("阅文·起点中文网", "阅读页广告与埋点"),
"yuewen.com": ("阅文集团", "阅读业务接口"),
"jjwxc.net": ("晋江文学城", "阅读页广告位"),
"zhangyue.com": ("掌阅", "阅读页广告与埋点"),
"ireader.com": ("掌阅", "阅读业务接口"),
"qimao.com": ("七猫免费小说", "阅读页广告与埋点"),
"ciyuanji.com": ("七猫·连尚", "阅读广告素材"),
"maoyan.com": ("猫眼电影", "购票页广告与埋点"),
"taopiaopiao.com": ("淘票票", "购票业务与埋点"),
"autohome.com.cn": ("汽车之家", "资讯广告位与线索埋点"),
"58.com": ("58同城", "分类信息广告与埋点"),
"58cdn.com.cn": ("58同城·CDN", "静态资源"),
"ke.com": ("贝壳找房", "房源广告与埋点"),
"lianjia.com": ("链家", "房源业务与埋点"),
"zhipin.com": ("BOSS直聘", "招聘广告与埋点"),
"liepin.com": ("猎聘", "招聘广告与埋点"),
"zhaopin.com": ("智联招聘", "招聘广告位"),
"51job.com": ("前程无忧", "招聘广告位"),
"dxy.cn": ("丁香园", "健康内容广告与埋点"),
"moji.com": ("墨迹天气", "天气页广告与定位埋点"),
"gotokeep.com": ("Keep", "运动 App 广告与埋点"),
"mihoyo.com": ("米哈游", "游戏内活动与埋点"),
"hoyoverse.com": ("米哈游·海外", "海外发行埋点"),
"game.163.com": ("网易游戏", "游戏活动页埋点"),
"37.com": ("三七互娱", "页游广告落地与统计"),
"wanmei.com": ("完美世界", "游戏广告与埋点"),
# ============ 电商 / 出行 / 生活 ============
"meituan.com": ("美团", "到店/外卖广告与埋点上报"),
"meituan.net": ("美团·CDN", "图片与广告素材"),
"lx.meituan.com": ("美团·统计", "客户端行为埋点"),
"dianping.com": ("大众点评", "商户广告与埋点"),
"ele.me": ("饿了么", "外卖广告与埋点"),
"elemecdn.com": ("饿了么·CDN", "静态资源"),
"jd.com": ("京东", "商品推荐与广告埋点"),
"360buyimg.com": ("京东·图片CDN", "商品与广告素材"),
"pinduoduo.com": ("拼多多", "推荐广告与埋点"),
"yangkeduo.com": ("拼多多", "客户端接口与埋点"),
"pddpic.com": ("拼多多·图片CDN", "商品素材"),
"vip.com": ("唯品会", "推荐广告与埋点"),
"suning.com": ("苏宁易购", "商品广告与埋点"),
"ctrip.com": ("携程", "酒店机票广告与埋点"),
"c-ctrip.com": ("携程·CDN", "静态资源"),
"trip.com": ("携程·海外", "海外站点埋点"),
"qunar.com": ("去哪儿", "旅游广告与埋点"),
"fliggy.com": ("飞猪", "旅游广告与埋点"),
"xiaojukeji.com": ("滴滴出行", "出行 App 接口与埋点"),
"didiglobal.com": ("滴滴·海外", "海外业务埋点"),
"diditaxi.com.cn": ("滴滴出行", "订单与埋点接口"),
"amap.com": ("高德地图", "地图广告与定位埋点"),
"autonavi.com": ("高德地图", "地图服务接口"),
"sf-express.com": ("顺丰速运", "物流查询与埋点"),
"pingan.com": ("中国平安", "金融广告与埋点"),
"cmbchina.com": ("招商银行", "银行 App 广告与埋点"),
"10086.cn": ("中国移动", "运营商业务与广告推送"),
"chinamobile.com": ("中国移动", "业务接口"),
"189.cn": ("中国电信", "运营商业务与广告推送"),
"chinatelecom.com.cn": ("中国电信", "业务接口"),
"10010.com": ("中国联通", "运营商业务与广告推送"),
"chinaunicom.com.cn": ("中国联通", "业务接口"),
"zuoyebang.com": ("作业帮", "教育广告与埋点"),
"yuanfudao.com": ("猿辅导", "教育广告与埋点"),
"xueersi.com": ("学而思", "教育广告与埋点"),
# ============ 中国统计/推送/广告 SDK ============
"getui.com": ("个推", "消息推送与设备标识上报"),
"igexin.com": ("个推", "推送 SDK 服务端"),
"jiguang.cn": ("极光推送(JPush)", "推送与统计上报"),
"jpush.cn": ("极光推送", "推送接口"),
"growingio.com": ("GrowingIO", "用户行为分析埋点"),
"sensorsdata.cn": ("神策数据", "用户行为分析埋点"),
"sensorsdata.com": ("神策数据·海外", "行为分析埋点"),
"thinkingdata.cn": ("数数科技", "游戏/App 数据分析埋点"),
"tdstats.com": ("TalkingData", "移动数据统计上报"),
"tendcloud.com": ("TalkingData", "统计 SDK 服务端"),
"mob.com": ("MobTech", "社会化分享/统计 SDK"),
"geetest.com": ("极验", "行为验证码资源"),
"yidun.com": ("网易易盾", "风控与设备指纹上报"),
"miaozhen.com": ("秒针系统", "广告效果监测打点"),
"admaster.com.cn": ("秒针/AdMaster", "广告监测打点"),
"gridsum.com": ("国双", "网站分析埋点"),
"sigmob.com": ("Sigmob", "移动广告 SDK 请求"),
"domob.cn": ("多盟", "移动广告 SDK"),
"madhouse.com": ("亿动广告传媒", "移动广告投放"),
"oneway.mobi": ("OneWay", "广告变现 SDK"),
"adview.cn": ("AdView", "广告聚合 SDK"),
"gdtimg.com": ("广点通·素材", "广告素材 CDN"),
"pinduoduo.net": ("拼多多", "接口与埋点"),
"qiniucdn.com": ("七牛云", "静态资源托管"),
"upyun.com": ("又拍云", "静态资源托管"),
# ============ 海外广告网络 / 交易所 ============
"doubleclick.net": ("Google·DoubleClick", "展示广告素材与点击追踪"),
"googlesyndication.com": ("Google·AdSense", "网页广告脚本与素材"),
"googleadservices.com": ("Google Ads", "广告点击与转化统计"),
"adservice.google.com": ("Google Ads", "广告请求接口"),
"2mdn.net": ("Google·DoubleClick", "广告素材分发"),
"admob.com": ("Google AdMob", "移动应用内广告 SDK"),
"app-measurement.com": ("Google·Firebase", "应用分析事件上报"),
"firebaseinstallations.googleapis.com": ("Firebase", "安装 ID 上报"),
"crashlytics.com": ("Google·Crashlytics", "崩溃上报"),
"googletagmanager.com": ("Google Tag Manager", "标签管理与转化追踪"),
"googletagservices.com": ("Google 广告管理器", "广告位配置加载"),
"google-analytics.com": ("Google Analytics", "网站/应用访问统计"),
"gstatic.com": ("Google·静态资源", "静态资源（含广告脚本依赖）"),
"facebook.net": ("Meta/Facebook", "Pixel 转化追踪与广告投放"),
"connect.facebook.net": ("Meta/Facebook", "Pixel/SDK 脚本加载"),
"graph.facebook.com": ("Meta/Facebook", "广告与登录接口"),
"facebook.com": ("Meta/Facebook", "广告与转化追踪"),
"applovin.com": ("AppLovin", "移动广告变现 SDK 请求"),
"applvn.com": ("AppLovin", "广告素材分发"),
"unity3d.com": ("Unity Ads", "游戏内广告 SDK"),
"unityads.unity3d.com": ("Unity Ads", "激励视频广告请求"),
"vungle.com": ("Vungle/Liftoff", "激励视频广告 SDK"),
"liftoff.io": ("Liftoff", "广告投放与归因"),
"ironsrc.com": ("ironSource", "广告聚合与变现 SDK"),
"supersonicads.com": ("ironSource", "激励视频广告请求"),
"mintegral.com": ("汇量·Mintegral", "程序化广告请求"),
"mobvista.com": ("汇量科技", "广告投放与归因"),
"adcolony.com": ("AdColony", "视频广告 SDK"),
"chartboost.com": ("ChartBoost", "游戏交叉推广广告"),
"inmobi.com": ("InMobi", "移动广告 SDK"),
"mopub.com": ("MoPub", "广告聚合"),
"tapjoy.com": ("Tapjoy", "激励广告与归因"),
"fyber.com": ("Fyber", "广告聚合"),
"smaato.com": ("Smaato", "程序化广告交易"),
"pubmatic.com": ("PubMatic", "广告交易平台竞价"),
"rubiconproject.com": ("Magnite/Rubicon", "广告竞价请求"),
"openx.net": ("OpenX", "广告交易平台竞价"),
"casalemedia.com": ("Index Exchange", "广告竞价"),
"33across.com": ("33Across", "受众广告竞价"),
"sharethrough.com": ("Sharethrough", "原生广告"),
"smartadserver.com": ("Equativ", "广告投放"),
"teads.tv": ("Teads", "视频原生广告"),
"spotxchange.com": ("SpotX/Magnite", "视频广告竞价"),
"yieldmo.com": ("Yieldmo", "移动广告"),
"adnxs.com": ("Xandr/AppNexus", "程序化广告竞价"),
"adsrvr.org": ("The Trade Desk", "广告竞价与转化"),
"bidswitch.net": ("BidSwitch", "广告竞价路由"),
"adform.net": ("Adform", "广告投放与追踪"),
"sizmek.com": ("Sizmek/Amazon", "广告素材与投放"),
"flashtalking.com": ("Flashtalking", "广告素材与点击统计"),
"criteo.com": ("Criteo", "重定向广告投放"),
"criteo.net": ("Criteo", "重定向广告素材"),
"taboola.com": ("Taboola", "内容推荐广告"),
"outbrain.com": ("Outbrain", "内容推荐广告"),
"mgid.com": ("MGID", "原生广告网络"),
"revcontent.com": ("RevContent", "内容推荐广告"),
"zergnet.com": ("ZergNet", "内容推荐"),
"adskeeper.com": ("Adskeeper", "原生广告网络"),
"dable.io": ("Dable", "内容推荐广告"),
"media.net": ("Media.net", "上下文广告"),
"amazon-adsystem.com": ("Amazon Ads", "亚马逊广告投放"),
"aax-eu.amazon.com": ("Amazon Ads·欧洲", "广告请求"),
"adobe.com": ("Adobe", "营销云与数据分析接口"),
"adobedtm.com": ("Adobe·DTM", "标签管理脚本"),
"omtrdc.net": ("Adobe Analytics", "访问统计打点"),
"demdex.net": ("Adobe Audience Manager", "受众画像同步"),
"2o7.net": ("Adobe Analytics", "统计打点"),
"everesttech.net": ("Adobe Advertising", "广告转化追踪"),
"krxd.net": ("Salesforce·Krux", "受众数据同步"),
"bluekai.com": ("Oracle BlueKai", "受众数据交易"),
"addthis.com": ("Oracle AddThis", "社交分享与受众追踪"),
"moatads.com": ("Oracle Moat", "广告可见度监测"),
"adsafeprotected.com": ("Integral Ad Science", "广告可见度/反作弊监测"),
"doubleverify.com": ("DoubleVerify", "广告验证与反作弊"),
"scorecardresearch.com": ("Comscore", "受众测量打点"),
"quantserve.com": ("Quantcast", "受众测量"),
"exelator.com": ("Nielsen", "受众测量同步"),
"agkn.com": ("Neustar", "身份标识同步"),
"rlcdn.com": ("LiveRamp", "身份图谱同步"),
"tapad.com": ("Tapad", "跨设备身份同步"),
"mathtag.com": ("MediaMath", "广告竞价"),
"adsymptotic.com": ("Simpli.fi", "程序化广告"),
"1rx.io": ("RhythmOne", "广告竞价"),
"indexww.com": ("Index Exchange", "广告竞价"),
"sovrn.com": ("Sovrn", "广告变现"),
"lijit.com": ("Sovrn/Lijit", "广告变现"),
"gumgum.com": ("GumGum", "上下文图片广告"),
"sonobi.com": ("Sonobi", "广告竞价"),
"triplelift.com": ("TripleLift", "原生广告竞价"),
"districtm.io": ("District M", "广告竞价"),
"360yield.com": ("Improve Digital", "广告竞价"),
"adotmob.com": ("Adot", "移动广告"),
"propellerads.com": ("PropellerAds", "弹窗/推送广告网络"),
"onclkds.com": ("PropellerAds", "广告点击跳转"),
"hilltopads.net": ("HilltopAds", "弹窗广告网络"),
"clickadu.com": ("Clickadu", "弹窗/插屏广告"),
"adsterra.com": ("Adsterra", "弹窗/横幅广告网络"),
"adcash.com": ("Adcash", "弹窗广告网络"),
"exoclick.com": ("ExoClick", "成人/弹窗广告网络"),
"juicyads.com": ("JuicyAds", "成人广告网络"),
"trafficjunky.net": ("TrafficJunky", "成人广告网络"),
"popads.net": ("PopAds", "弹窗广告"),
"popcash.net": ("PopCash", "弹窗广告"),
"adspyglass.com": ("AdSpyglass", "广告变现统计"),
"moloco.com": ("Moloco", "机器学习广告投放"),
"bigo.sg": ("BIGO", "广告变现与直播埋点"),
"startapp.com": ("Start.io", "移动广告 SDK"),
"pubnative.net": ("PubNative", "原生广告"),
"ogury.com": ("Ogury", "移动广告"),
"digitalturbine.com": ("Digital Turbine", "预装与广告投放"),
"kayzen.io": ("Kayzen", "广告投放"),
"algorix.co": ("AlgoriX", "程序化广告"),
"pubscale.com": ("PubScale", "广告变现"),
# ============ 海外统计/归因/推送 ============
"adjust.com": ("Adjust", "安装归因与事件上报"),
"appsflyer.com": ("AppsFlyer", "安装归因与事件上报"),
"appsflyersdk.com": ("AppsFlyer SDK", "归因数据上报"),
"kochava.com": ("Kochava", "安装归因"),
"branch.io": ("Branch", "深度链接与归因"),
"singular.net": ("Singular", "归因与营销分析"),
"tenjin.com": ("Tenjin", "归因分析"),
"airship.com": ("Airship", "推送与营销自动化"),
"onesignal.com": ("OneSignal", "消息推送"),
"pushwoosh.com": ("Pushwoosh", "消息推送"),
"leanplum.com": ("Leanplum", "营销自动化与推送"),
"braze.com": ("Braze", "营销自动化"),
"clevertap.com": ("CleverTap", "用户分析与推送"),
"moengage.com": ("MoEngage", "用户分析与推送"),
"mparticle.com": ("mParticle", "数据管道"),
"segment.com": ("Segment", "数据管道上报"),
"segment.io": ("Segment", "数据管道上报"),
"amplitude.com": ("Amplitude", "产品分析埋点"),
"mixpanel.com": ("Mixpanel", "产品分析埋点"),
"heap.io": ("Heap", "行为分析埋点"),
"hotjar.com": ("Hotjar", "录屏与热图分析"),
"mouseflow.com": ("Mouseflow", "录屏分析"),
"inspectlet.com": ("Inspectlet", "录屏分析"),
"fullstory.com": ("FullStory", "会话回放分析"),
"smartlook.com": ("Smartlook", "会话回放分析"),
"logrocket.com": ("LogRocket", "前端会话回放"),
"contentsquare.net": ("Contentsquare", "页面行为分析"),
"crazyegg.com": ("Crazy Egg", "点击热图"),
"luckyorange.com": ("Lucky Orange", "热图与录屏"),
"optimizely.com": ("Optimizely", "A/B 测试脚本"),
"vwo.com": ("VWO", "A/B 测试脚本"),
"newrelic.com": ("New Relic", "性能监控上报"),
"nr-data.net": ("New Relic", "性能数据上报"),
"bugsnag.com": ("Bugsnag", "崩溃上报"),
"sentry.io": ("Sentry", "错误上报"),
"instabug.com": ("Instabug", "崩溃与反馈上报"),
"clarity.ms": ("Microsoft Clarity", "页面行为分析"),
"bat.bing.com": ("Microsoft Ads", "Bing 广告转化追踪"),
"applicationinsights.io": ("Azure App Insights", "应用遥测上报"),
"browser-intake-datadoghq.com": ("Datadog", "前端性能上报"),
"matomo.cloud": ("Matomo", "访问统计"),
"piwik.pro": ("Piwik PRO", "访问统计"),
"mc.yandex.ru": ("Yandex Metrica", "访问统计打点"),
"an.yandex.ru": ("Yandex Ads", "广告投放与竞价"),
"yandex.net": ("Yandex", "广告与统计接口"),
"top-fwz1.mail.ru": ("Mail.ru", "广告位统计"),
"imgsmail.ru": ("Mail.ru", "图片与广告素材"),
"ad.mail.ru": ("Mail.ru Ads", "广告投放"),
"vk.com": ("VK", "社交广告与埋点"),
"userapi.com": ("VK·CDN", "图片资源"),
"mycdn.me": ("VK·CDN", "静态资源"),
"r10s.jp": ("乐天 Rakuten", "联盟广告与推荐"),
"rakuten.co.jp": ("乐天", "站点广告与埋点"),
"line.me": ("LINE", "LINE 广告与埋点"),
"line-scdn.net": ("LINE·CDN", "静态资源"),
"ads.line.me": ("LINE Ads", "广告投放"),
"naver.com": ("Naver", "门户广告与埋点"),
"pstatic.net": ("Naver·CDN", "静态资源"),
"kakao.com": ("Kakao", "广告与埋点"),
"kakaocdn.net": ("Kakao·CDN", "静态资源"),
"ad.kakao.com": ("Kakao Ads", "广告投放"),
"smartnews.com": ("SmartNews", "新闻广告与埋点"),
"eulerian.io": ("Eulerian", "营销归因打点"),
"stape.dev": ("Stape", "服务端 GTM 追踪"),
"np6.com": ("NP6", "营销邮件打点"),
# ============ 公共云 / CDN / 建站（广告素材托管常用） ============
"cloudfront.net": ("AWS CloudFront", "CDN 分发（常被用作广告素材源）"),
"amazonaws.com": ("AWS", "云服务/素材托管"),
"akamaihd.net": ("Akamai CDN", "CDN 分发"),
"akamai.net": ("Akamai CDN", "CDN 分发"),
"akamaized.net": ("Akamai CDN", "CDN 分发"),
"b-cdn.net": ("Bunny CDN", "CDN 分发"),
"fastly.net": ("Fastly CDN", "CDN 分发"),
"cloudflare.com": ("Cloudflare", "CDN/防护"),
"jsdelivr.net": ("jsDelivr", "前端库 CDN"),
"unpkg.com": ("unpkg", "前端库 CDN"),
"cdnjs.cloudflare.com": ("cdnjs", "前端库 CDN"),
"appspot.com": ("Google App Engine", "第三方应用托管"),
"firebaseapp.com": ("Firebase Hosting", "静态站点托管"),
"vercel.app": ("Vercel", "静态站点托管"),
"netlify.app": ("Netlify", "静态站点托管"),
"weebly.com": ("Weebly 建站", "免费建站（低质广告页常见）"),
"blogspot.com": ("Blogger", "博客托管"),
"wixsite.com": ("Wix 建站", "免费建站"),
"wordpress.com": ("WordPress.com", "博客托管"),
"azureedge.net": ("Azure CDN", "CDN 分发"),
"gstatic.cn": ("Google·静态资源(CN)", "静态资源"),
# ============ 关键词规则里常见的国内 App / 服务 ============
"51y5.net": ("连尚网络·WiFi万能钥匙", "推送/广告与行为埋点上报"),
"kuwo.cn": ("酷我音乐", "音频/开屏广告与播放埋点"),
"ucweb.com": ("UC浏览器（阿里）", "广告与行为埋点上报"),
"uc.cn": ("UC浏览器", "埋点与广告请求"),
"9game.cn": ("九游", "游戏分发广告与埋点"),
"sobot.com": ("智齿科技", "在线客服埋点"),
"pp.cn": ("PP助手", "应用分发广告与埋点"),
"wkanx.com": ("网宿科技 CDN", "静态资源加速（常承载广告素材）"),
"bcebos.com": ("百度智能云 BOS", "对象存储/静态资源"),
"byted.org": ("字节跳动·内部", "内部服务与数据接口"),
"pstatp.com": ("字节跳动·静态资源", "抖音/头条静态资源与埋点上报"),
"yy.com": ("YY直播", "直播埋点与广告"),
"moji.com": ("墨迹天气", "天气页广告与定位埋点"),
"autohome.com": ("汽车之家", "资讯广告位与线索埋点"),
"che168.com": ("二手车之家", "页面埋点上报"),
"ihuman.com": ("洪恩识字", "课程广告与埋点"),
"hsbc.com": ("汇丰银行 HSBC", "营销页面点击追踪"),
"3m.com": ("3M", "官网自有埋点/营销追踪"),
"opentable.com": ("OpenTable", "预订转化追踪"),
"footlocker.com": ("Foot Locker", "商城广告与埋点"),
"zooplus.com": ("Zooplus 宠物", "商城推荐与广告埋点"),
"zoohit.com": ("Zoohit（Zooplus 德国站）", "商城推荐与广告埋点"),
"daraz.pk": ("Daraz（阿里南亚电商）", "站点广告与埋点"),
"tiara.com": ("Tiara 酒店", "预订转化追踪"),
"housejoy.in": ("Housejoy", "站点广告与埋点"),
"3m.co.uk": ("3M 英国", "官网自有埋点"),
"voiceads.cn": ("VoiceAds（语音广告）", "语音互动广告请求"),
"reachmax.cn": ("ReachMax（悠易）", "程序化广告投放"),
"qmlog.cn": ("七麦数据", "App 数据统计上报"),
"rili.cn": ("万年历", "日历 App 广告与埋点"),
"moji.cn": ("墨迹天气", "天气 App 埋点"),
"suishenyun.cn": ("随身云", "DMP 数据上报"),
"suishenyun.net": ("随身云", "数据上报"),
"cocaa.com": ("创维·酷开", "电视端广告与埋点"),
"coocaatv.com": ("创维·酷开 TV", "电视端广告位"),
}

# 归属品牌关键词（用于 host-keyword 规则的类型判断）
KW_HINTS = [
    ("byteimg", ("字节跳动·图片CDN", "抖音/头条图片与广告素材")),
    ("yximgs", ("快手·图片CDN", "快手图片与广告素材")),
    ("ixigua", ("西瓜视频", "视频广告素材")),
    ("sm.cn", ("神马搜索", "移动搜索广告位")),
    ("wtzw", ("梧桐树/第三方广告", "移动广告素材")),
    ("pglstatp", ("字节跳动·穿山甲", "穿山甲广告上报")),
    ("appsflyersdk", ("AppsFlyer SDK", "归因数据上报")),
    ("nextmedia", ("Next Media", "新闻站广告与埋点")),
    ("kwai", ("快手", "快手广告与埋点")),
    ("meituan", ("美团", "到店/外卖埋点")),
    ("experian", ("Experian", "征信/营销数据接口")),
    ("vodafone", ("Vodafone", "运营商自营广告位")),
    ("adrevenue", ("广告变现统计", "广告收益回调上报")),
    ("analytics", ("统计分析", "行为统计上报")),
    ("adsystem", ("广告系统", "广告投放/竞价接口")),
    ("adnow", ("Adnow", "原生广告网络")),
    ("51y5", ("连尚网络·WiFi万能钥匙", "推送/广告与埋点上报")),
    ("kugou", ("酷狗音乐", "开屏/音频广告与埋点上报")),
    ("kuwo", ("酷我音乐", "音频与开屏广告")),
    ("ucweb", ("UC浏览器（阿里）", "广告与行为埋点")),
    ("snssdk", ("字节跳动·客户端SDK", "抖音/头条埋点与广告请求")),
    ("pstatp", ("字节跳动·静态资源", "抖音/头条静态资源与埋点")),
    ("zijieapi", ("字节跳动·API", "字节系接口与埋点")),
    ("pangolin", ("字节跳动·穿山甲", "穿山甲联盟广告请求与上报")),
    ("bytedance", ("字节跳动", "埋点与配置下发")),
    ("byteactivity", ("字节跳动·活动", "运营活动打点")),
    ("huichuan", ("神马搜索·汇川", "搜索广告投放系统")),
    ("atm.youku", ("优酷·广告", "贴片广告投放与计数")),
    ("youku", ("优酷", "贴片广告与播放埋点")),
    ("ykimg", ("优酷·图片CDN", "封面与广告素材")),
    ("moji", ("墨迹天气", "天气页广告与定位埋点")),
    ("ali.kugou", ("酷狗（阿里云资源）", "广告素材 CDN")),
    ("bcebos", ("百度智能云 BOS", "对象存储/静态资源")),
    ("baidu", ("百度", "搜索/联盟广告与埋点")),
    ("tmall", ("天猫", "页面接口与广告位")),
    ("taobao", ("淘宝", "页面接口与推荐埋点")),
    ("jd.com", ("京东", "推荐广告与埋点")),
    ("alipay", ("支付宝", "支付与埋点接口")),
    ("alimama", ("阿里妈妈", "联盟广告与点击统计")),
    ("mmstat", ("阿里妈妈", "广告效果统计")),
    ("autohome", ("汽车之家", "资讯广告与线索埋点")),
    ("che168", ("二手车之家", "页面埋点")),
    ("ihuman", ("洪恩识字", "课程广告与埋点")),
    ("getui", ("个推", "消息推送与设备标识上报")),
    ("umeng", ("阿里·友盟+", "App 统计 SDK 上报")),
    ("cnzz", ("阿里·友盟 CNZZ", "网站流量统计")),
    ("talkingdata", ("TalkingData", "移动数据统计上报")),
    ("adjust", ("Adjust", "安装归因与事件上报")),
    ("appsflyer", ("AppsFlyer", "安装归因与事件上报")),
    ("applovin", ("AppLovin", "移动广告变现 SDK")),
    ("inmobi", ("InMobi", "移动广告 SDK")),
    ("supersonicads", ("ironSource", "激励视频广告请求")),
    ("taboola", ("Taboola", "内容推荐广告")),
    ("openx", ("OpenX", "广告交易平台竞价")),
    ("mathtag", ("MediaMath", "广告竞价")),
    ("doubleclick", ("Google·DoubleClick", "展示广告与点击追踪")),
    ("googleads", ("Google Ads", "广告投放与转化统计")),
    ("adsense", ("Google AdSense", "网页广告脚本")),
    ("admob", ("Google AdMob", "应用内广告 SDK")),
    ("crashlytics", ("Google·Crashlytics", "崩溃上报")),
    ("omniture", ("Adobe Analytics", "访问统计打点")),
    ("adobeanalytics", ("Adobe Analytics", "访问统计打点")),
    ("adobemarketing", ("Adobe 营销云", "营销打点")),
    ("smetrics", ("本站站点自有", "统计打点（Adobe 风格子域）")),
    ("securemetrics", ("站点自有", "统计打点")),
    ("histats", ("Histats", "网站访问统计")),
    ("plausible", ("Plausible", "隐私友好型访问统计")),
    ("wixsite", ("Wix 建站", "免费建站（低质广告页常见）")),
    ("footlocker", ("Foot Locker", "商城广告与埋点")),
    ("zooplus", ("Zooplus 宠物", "商城推荐与广告埋点")),
    ("zoohit", ("Zoohit 德国", "商城推荐与广告埋点")),
    ("hsbc", ("汇丰银行 HSBC", "营销页面点击追踪")),
    ("daraz", ("Daraz（阿里南亚电商）", "站点广告与埋点")),
    ("opentable", ("OpenTable", "预订转化追踪")),
    ("nimiq", ("Nimiq 挖矿", "网页挖矿脚本/矿池域名")),
    ("pancakeswap", ("PancakeSwap", "加密站点跳转/诱导")),
    ("tlauncher", ("TLauncher", "第三方启动器广告")),
    ("vidoza", ("Vidoza", "视频站弹窗广告")),
    ("guanggao", ("广告（拼音关键词）", "含“guanggao”的广告域名")),
    ("lianmeng", ("联盟（拼音关键词）", "广告联盟域名")),
    ("fenxi", ("分析（拼音关键词）", "数据统计分析域名")),
    ("xxshuyuan", ("潇湘书院", "阅读页广告与埋点")),
    ("haowanyou", ("好网游", "页游推广与统计")),
    ("112wan", ("112玩（页游平台）", "页游推广与统计")),
    ("htbet", ("博彩推广站", "赌博类推广域名")),
    ("fzlm", ("反诈联盟/未知", "疑似广告联盟域名")),
    ("zjtoolbar", ("工具栏推广", "浏览器工具栏推广统计")),
    ("dnserror", ("运营商劫持", "DNS 错误劫持页面")),
    ("safebrowsing", ("Google Safe Browsing", "安全浏览检测接口")),
    ("push", ("推送服务", "消息推送通道")),
    ("suning", ("苏宁易购", "商品广告与埋点")),
    ("vivo", ("vivo", "系统广告与行为埋点")),
    ("coocaa", ("创维·酷开 TV", "电视端广告位与埋点")),
    ("msadcenter", ("Microsoft Ads", "广告投放与点击追踪")),
    ("helipay", ("连连支付 Helipay", "支付页面静态资源")),
    ("iflyad", ("科大讯飞·广告", "语音/信息流广告投放")),
    ("a8clk", ("A8 联盟", "广告点击追踪")),
    ("a8cv", ("A8 联盟", "广告转化追踪")),
    ("a8net", ("A8 联盟", "广告联盟接口")),
    ("a8track", ("A8 联盟", "广告行为追踪")),
    ("adsage", ("AdSage 艾德思奇", "广告投放与优化")),
    ("duomeng", ("多盟", "移动广告 SDK")),
    ("adsmogo", ("AdsMoGo", "移动广告 SDK")),
    ("allyes", ("好耶 Allyes", "广告投放与监测")),
    ("admaster", ("秒针/AdMaster", "广告效果监测打点")),
    ("admarvel", ("AdMarvel/Opera", "移动广告服务")),
    ("mobaders", ("移动广告平台", "广告请求接口")),
    ("fb-business-appeal", ("Meta 仿冒页面防护", "拦截伪装成 Facebook 商家申诉页的诈骗域名")),
    ("fb-restriction", ("Meta 仿冒页面防护", "拦截伪装成 Facebook 受限申诉页的诈骗域名")),
    ("fb-community-standards", ("Meta 仿冒页面防护", "拦截伪装成 Facebook 社区规范页的诈骗域名")),
    ("stenaline", ("Stena Line 渡轮", "官网广告与埋点")),
    ("dolce-gusto", ("Dolce Gusto 咖啡", "官网广告与埋点")),
    ("bitiba", ("Bitiba 宠物", "商城推荐与广告埋点")),
    ("umtrack", ("阿里·友盟+", "归因与埋点统计上报")),
    ("domob", ("多盟", "移动广告 SDK")),
    ("ksapisrv", ("快手·接口服务", "客户端接口与埋点日志")),
    ("bytecdn", ("字节跳动·CDN", "静态资源与广告素材分发")),
    ("autoimg", ("汽车之家·图片CDN", "车型图片与广告素材")),
    ("gravite", ("Gravite/RTB", "实时竞价广告请求")),
    ("sensic", ("Sensic（Adjust 旗下）", "服务端归因上报")),
    ("clevertap", ("CleverTap", "用户分析与推送")),
    ("ebay.com", ("eBay", "站点广告与埋点")),
    ("gentags", ("Gentags 标签平台", "广告点击与标签统计")),
    ("dtscout", ("DTS 广告技术", "受众数据同步")),
    ("highwebmedia", ("成人流量网络", "弹窗/跳转广告")),
    ("httpdns", ("HTTPDNS 服务", "绕过本地 DNS 的解析（常被广告调度使用）")),
    ("lianwifi", ("连尚网络·WiFi万能钥匙", "广告与行为埋点")),
    ("union-wifi", ("WiFi 联盟分发", "推广统计与广告下发")),
    ("pagespeed", ("Google PageSpeed", "页面优化模块（可能注入脚本）")),
    ("securepubads", ("Google Ad Manager", "广告位配置与投放")),
    ("officeapps", ("Microsoft Office", "客户端遥测上报")),
    ("utiq", ("Utiq 电信身份", "运营商级受众标识同步")),
    ("wxsns", ("微信朋友圈", "朋友圈素材与埋点")),
    ("tiara", ("Tiara 酒店", "预订转化追踪")),
    ("trkcmb", ("汇丰银行 HSBC", "营销页面点击追踪")),
    ("trkgbm", ("汇丰银行 HSBC", "营销页面点击追踪")),
    ("trkhinv", ("汇丰银行 HSBC", "营销页面点击追踪")),
    ("trksvg", ("汇丰银行 HSBC", "营销页面点击追踪")),
    ("adform", ("Adform", "广告投放与追踪")),
    ("a8trck", ("A8 联盟", "广告点击追踪")),
    ("a8aspconv", ("A8 联盟", "广告转化追踪")),
]

# ============ 补充：基础设施 / 平台型域名（避免误标为“站点自有子域”）============
B.update({
"edgekey.net": ("Akamai CDN", "边缘节点分发（常承载广告素材）"),
"akamaiedge.net": ("Akamai CDN", "边缘节点分发"),
"trafficmanager.net": ("Azure Traffic Manager", "Azure 流量调度子域"),
"windows.net": ("Microsoft Azure", "Azure 存储/服务子域"),
"cloudflare.net": ("Cloudflare", "Cloudflare 平台子域"),
"smi2.net": ("SMI2（俄语区广告技术）", "广告位数据交换"),
"clickability.com": ("Clickability（Upland）", "落地页托管与追踪"),
"aws-prd.net": ("Amazon 亚马逊", "亚马逊内部生产域名（埋点/广告上报）"),
"tiktokv.com": ("TikTok/字节跳动", "TikTok 客户端接口与埋点"),
"heytapmobile.com": ("OPPO/欢太", "欢太移动服务与广告埋点"),
"heytapdl.com": ("OPPO/欢太", "欢太下载/分发服务"),
"allawnos.com": ("OPPO/欢太", "ColorOS 系统服务与埋点"),
"hismarttv.com": ("海信电视 Hisense", "电视端广告与埋点"),
"vidaahub.com": ("海信·VIDAA 系统", "电视系统服务与埋点"),
"unbounce.com": ("Unbounce 落地页", "营销落地页搭建与转化追踪"),
"news-subscribe.com": ("邮件订阅服务", "订阅弹窗与邮件营销打点"),
"lovable.app": ("Lovable", "AI 建站托管"),
"msn.com": ("MSN 门户", "门户广告位与埋点"),
})


# ======================= ② 识别规则表 =======================
# 跟踪子域前缀、多段国别后缀、品牌词、随机域名判定


TRACKER_PREFIX = {
    "metrics": "统计打点", "metric": "统计打点", "smetrics": "统计打点",
    "stats": "统计打点", "stat": "统计打点", "sstat": "统计打点", "sstats": "统计打点",
    "analytics": "统计分析", "analytic": "统计分析", "ga": "访问统计",
    "gtm": "GTM 标签管理", "sgtm": "服务端 GTM 跟踪", "tag": "标签管理",
    "tags": "标签管理", "tagsrv": "标签管理", "matomo": "访问统计", "piwik": "访问统计",
    "track": "行为追踪", "tracking": "行为追踪", "tracker": "行为追踪",
    "webtracking": "网页行为追踪", "trk": "点击追踪", "rtrk": "点击追踪",
    "pixel": "转化像素", "px": "转化像素", "pxl": "转化像素",
    "beacon": "埋点上报", "collect": "数据采集", "log": "日志上报",
    "logs": "日志上报", "logging": "日志上报", "data": "数据上报",
    "telemetry": "遥测上报", "monitor": "监控上报", "report": "数据上报",
    "repdata": "数据上报", "ping": "心跳上报", "event": "事件上报",
    "events": "事件上报", "hit": "打点上报", "hits": "打点上报",
    "session": "会话追踪", "visitor": "访客追踪", "cmp": "Cookie 同意管理",
    "ads": "广告位", "ad": "广告位", "adsrv": "广告服务", "adserver": "广告服务",
    "banner": "广告位", "promo": "推广位", "sst": "自建统计", "otr": "自建追踪",
    "abmail": "邮件营销打点", "e": "邮件营销打点", "mp": "埋点上报",
    "sns": "社交互动统计", "idsync": "身份同步", "sync": "身份同步",
    "api": "数据接口", "load": "资源加载", "player-analytics": "播放统计",
    "player": "播放统计", "video-analytics": "播放统计", "app": "应用接口",
    "link": "跳转追踪", "go": "跳转追踪", "r": "跳转追踪", "t": "跳转追踪",
    "m": "移动端接口", "w": "移动端接口", "web": "网页端接口",
    "www2": "站点", "mkt": "营销打点", "marketing": "营销打点",
    "campaign": "营销活动打点", "email": "邮件营销打点", "news": "邮件/资讯推送",
    "img": "图片资源", "image": "图片资源", "static": "静态资源",
    "cdn": "CDN 资源", "asset": "静态资源", "assets": "静态资源",
    "tagging": "标签埋点", "swebmetrics": "统计打点", "webtrends": "统计打点",
    "omkt": "营销打点", "mmt": "统计打点", "metrix": "统计打点",
    "cnt": "计数统计", "an": "统计分析", "adserv": "广告服务",
    "adtech": "广告服务", "preroll": "贴片广告", "abmail1": "邮件营销打点",
    "abmail2": "邮件营销打点",
}

MULTI_SUFFIX = {
    "com.br", "co.uk", "com.au", "co.jp", "co.kr", "com.cn", "co.nz", "co.il",
    "com.tw", "com.hk", "com.sg", "com.mx", "com.tr", "com.ar", "com.ua", "co.za",
    "co.in", "co.id", "com.my", "com.ph", "com.vn", "com.pe", "co.th", "com.bd",
    "com.gh", "org.uk", "net.br", "org.br", "adv.br", "bet.br", "ne.jp", "or.jp",
    "ac.uk", "gov.uk", "edu.au", "com.sa", "com.eg", "com.ng", "com.pk", "co.ke",
    "com.co", "com.ec", "com.uy", "com.ve", "com.py", "com.bo", "com.do",
    "com.gt", "com.sv", "com.hn", "com.ni", "com.pa", "com.cu", "com.np",
    "com.lk", "com.kh", "com.mm", "com.la", "com.bn", "co.tz", "co.ug",
    "com.mt", "com.cy", "com.gr", "com.pl", "com.ro", "com.ru", "com.by",
    "com.kz", "com.uz", "com.ge", "com.az", "com.am", "co.at", "or.at",
}

BRAND_WORDS = {
    "ikea": "宜家 IKEA", "dyson": "戴森 Dyson", "philips": "飞利浦 Philips",
    "sony": "索尼 Sony", "intel": "英特尔 Intel", "microsoft": "微软",
    "msn": "MSN 门户", "yahoo": "Yahoo", "disney": "迪士尼",
    "mazda": "马自达", "nissan": "日产", "seat": "西雅特 SEAT",
    "adobe": "Adobe", "adobevlab": "Adobe 实验室", "adobesandbox": "Adobe 沙箱",
    "cjmadobe": "Adobe 客户旅程", "experian": "Experian 征信",
    "easyjet": "易捷航空", "airfrance": "法航", "americanexpress": "美国运通",
    "deutsche-bank": "德意志银行", "nordea": "北欧银行 Nordea",
    "standardbank": "标准银行", "hdfc": "HDFC 银行", "pwc": "普华永道 PWC",
    "jll": "仲量联行 JLL", "ricoh": "理光 Ricoh", "kone": "通力电梯 KONE",
    "schindler": "迅达电梯", "bayer": "拜耳 Bayer", "boehringer-ingelheim": "勃林格殷格翰",
    "thermofisher": "赛默飞", "viega": "德房家 Viega", "antalis": "Antalis 纸业",
    "nespresso": "奈斯派索 Nespresso", "moethennessy": "酩悦轩尼诗",
    "calvinklein": "Calvin Klein", "footlocker": "Foot Locker",
    "zooplus": "Zooplus 宠物", "douglas": "道格拉斯美妆", "bitiba": "Bitiba 宠物",
    "laredoute": "La Redoute", "autoscout24": "AutoScout24 二手车",
    "destinia": "Destinia 旅行", "eccocar": "Eccocar 租车", "altezzatravel": "Altezza 旅行",
    "msccruises": "MSC 邮轮", "elvia": "Elvia", "concur": "SAP Concur 差旅",
    "intuit": "Intuit", "adp": "ADP 人力资源", "vwfs": "大众金融 VWFS",
    "metro": "麦德龙 Metro", "skatepro": "SkatePro", "parfumdreams": "Parfumdreams",
    "celebratevitamins": "Celebrate 营养", "trailerplus": "TrailerPlus",
    "rottne": "Rottne 机械", "onofficeom": "onOffice 地产", "velpa": "Velpa",
    "bravenet": "Bravenet 建站", "aaa": "AAA 汽车协会", "gov": "政府站点",
    "edu": "教育机构站点", "kaspersky": "卡巴斯基", "hungryjacks": "Hungry Jack's",
    "deltafarmpress": "Delta Farm Press", "moneylaundering": "MoneyLaundering 媒体",
    "barcelona": "巴塞罗那俱乐部", "hackersjob": "HackersJob", "lura": "Lura 直播",
    "napster": "Napster 音乐", "instawares": "Instawares", "macosicons": "macOS Icons",
    "tillys": "Tillys 服饰", "sahkohinnat": "Sähköhinnat 比价",
    "moneybird": "Moneybird 财务", "starterix": "Starterix", "yyhifi": "YY Hifi",
    "bordochstolar": "Bordochstolar", "waldkraft": "Waldkraft",
    "rpnutricaoesportiva": "RP 运动营养", "naishair": "Naish 航空",
    "mprezagency": "Mprez 代理", "streetbond": "StreetBond",
    "somosalme": "SomosAlme", "geenstijl": "GeenStijl", "voxeet": "Voxeet 会议",
    "ex": "Ex.co 视频", "co": "Ex.co 视频", "crowdershop": "CrowderShop",
    "blendcollectionhotels": "Bless Collection", "elvia.ch": "Elvia",
    "standardbank": "标准银行", "rasayanam": "Rasayanam 阿育吠陀",
    "cbussuper": "CBUS Super 养老", "playnext": "PlayNext 广告",
    "wingocard": "Wingo", "lucaoliveira": "Luca Oliveira",
    "momcare": "MomCare", "elvia2": "Elvia", "tree": "Tree.com",
    "ipog": "IPOG 教育", "cmno-img": "CNMO 手机中国", "cnmo": "CNMO 手机中国",
    "iask": "爱问知识人", "topvintage": "Top Vintage", "lutelederwaren": "Lute 皮具",
    "electrifyexpo": "Electrify Expo", "scarletandgame": "Scarlet & Game",
    "revivemore": "ReviveMore", "paidys": "Paidy 支付", "brontoz": "Brontoz",
    "maskmet": "MaskMet", "lura2": "Lura", "ex.co": "Ex.co 视频",
}

VOWELS = set("aeiou")


def registrable(d):
    """取可注册主域名（考虑 com.br / co.uk 这类多段后缀）"""
    lab = d.split(".")
    if len(lab) < 2:
        return d
    two = ".".join(lab[-2:])
    if len(lab) >= 3 and two in MULTI_SUFFIX:
        return ".".join(lab[-3:])
    return two


def looks_random(label):
    """判断单个域名标签是否像随机串"""
    s = label.replace("-", "")
    if len(s) < 9:
        return False
    if s.isdigit():
        return False
    v = sum(1 for c in s if c in VOWELS)
    cons_run = 0
    max_run = 0
    for c in s:
        if c.isalpha() and c not in VOWELS:
            cons_run += 1
            max_run = max(max_run, cons_run)
        else:
            cons_run = 0
    digits = sum(1 for c in s if c.isdigit())
    if max_run >= 6:
        return True
    if v == 0 and len(s) >= 8:
        return True
    if len(s) >= 12 and v <= 2:
        return True
    if digits >= 4 and len(s) >= 9 and v <= 2:
        return True
    return False


# ======================= ③ 归属识别核心 =======================
# 六层识别：品牌字典 -> 跟踪子域拆站 -> 托管平台 -> 子域归属还原
#           -> 随机域名 -> 品牌词 -> 国别+功能推断
DICT = {k.strip().lower(): v for k, v in B.items()}

AD_KW = ("adserv", "adsrv", "adunit", "adx", "adclick", "adimg", "adcdn", "adzone",
         "adslot", "advert", "banner", "promo", "sponsor", "campaign", "creative",
         "impression", "interstitial", "popunder", "prebid", "vast", "preroll",
         "midroll", "dsp", "ssp", "rtb", "adnet", "adpush", "adtech", "adplus")
STAT_KW = ("analytics", "analytic", "statistic", "stats", "stat", "track", "tracking",
           "collect", "beacon", "telemetry", "metrics", "monitor", "logs", "logging",
           "report", "pixel", "pxl", "event")
PUSH_KW = ("push", "notify", "jpush", "getui", "gcm", "fcm", "apns")
CRASH_KW = ("crash", "bugly", "bugsnag", "tombstone")

CC_HINT = {
    "br": "巴西", "de": "德国", "fr": "法国", "nl": "荷兰", "uk": "英国", "it": "意大利",
    "es": "西班牙", "pl": "波兰", "dk": "丹麦", "se": "瑞典", "no": "挪威", "fi": "芬兰",
    "ru": "俄罗斯", "jp": "日本", "kr": "韩国", "in": "印度", "id": "印尼", "th": "泰国",
    "vn": "越南", "tr": "土耳其", "mx": "墨西哥", "ar": "阿根廷", "pe": "秘鲁",
    "co": "哥伦比亚", "za": "南非", "il": "以色列", "sg": "新加坡", "my": "马来西亚",
    "ph": "菲律宾", "hk": "香港", "tw": "台湾", "ua": "乌克兰", "cz": "捷克",
    "pt": "葡萄牙", "gr": "希腊", "ro": "罗马尼亚", "hu": "匈牙利", "ae": "阿联酋",
    "sa": "沙特", "ng": "尼日利亚", "ke": "肯尼亚", "pk": "巴基斯坦", "bd": "孟加拉",
    "au": "澳大利亚", "ca": "加拿大", "cn": "中国", "ch": "瑞士", "at": "奥地利",
    "be": "比利时", "ie": "爱尔兰", "nz": "新西兰",
}

# 首段是站点名而非子域的托管平台
PLATFORM = {"pages.dev", "workers.dev", "run.app", "web.app", "github.io",
            "gitlab.io", "herokuapp.com", "azurewebsites.net", "glitch.me",
            "repl.co", "deno.dev", "fly.dev", "onrender.com", "surge.sh"}

IP6_HINT = [("2402:4e00", "腾讯云"), ("2400:3200", "阿里云"),
            ("240e", "中国电信 IPv6"), ("2408", "中国联通 IPv6"),
            ("2409", "中国移动 IPv6"), ("2405:1480", "中国移动 IPv6")]

STAT_KINDS = ("统计打点", "统计分析", "访问统计", "行为追踪", "埋点上报", "数据采集",
              "数据上报", "转化像素", "自建统计", "自建追踪", "标签埋点", "标签管理",
              "计数统计", "营销打点", "邮件营销打点")
AD_KINDS = ("广告位", "广告服务", "推广位")
RES_KINDS = ("静态资源", "图片资源", "CDN 资源", "资源加载")


def brand_of(d):
    """已知品牌域名：自身或任一父域命中字典"""
    if d in DICT:
        return DICT[d]
    lab = d.split(".")
    for i in range(1, len(lab) - 1):
        p = ".".join(lab[i:])
        if p in DICT:
            return DICT[p]
    return None


def kw_brand(kw):
    """关键词规则：取最长命中的品牌词"""
    k = kw.lower()
    best = None
    for token, val in KW_HINTS:
        if token in k and (best is None or len(token) > best[0]):
            best = (len(token), val)
    return best[1] if best else None


def infer_func(d):
    """按词素推断这条域名在做广告投放 / 埋点 / 推送 / 崩溃上报"""
    s = d.lower()
    if any(k in s for k in CRASH_KW):
        return "崩溃/异常上报"
    if any(k in s for k in PUSH_KW):
        return "消息推送服务"
    if any(k in s for k in AD_KW):
        return "广告投放/素材加载"
    if any(k in s for k in STAT_KW):
        return "埋点统计/行为追踪"
    return ""


def geo(d):
    return CC_HINT.get(d.rsplit(".", 1)[-1].lower())


def note_domain(d):
    hit = brand_of(d)
    if hit:
        return hit[0], hit[1], "① 品牌字典"

    lab = d.split(".")
    if len(lab) >= 3:
        i, kinds = 0, []
        while len(lab) - i > 2:
            cur = lab[i]
            base = cur.split("-")[0]
            if cur in TRACKER_PREFIX:
                kinds.append(TRACKER_PREFIX[cur])
            elif base in TRACKER_PREFIX and len(cur) > len(base):
                kinds.append(TRACKER_PREFIX[base])
            else:
                break
            i += 1
        if kinds and len(lab) - i >= 2:
            site = ".".join(lab[i:])
            kind = kinds[-1]
            if kind in STAT_KINDS:
                phrase = (f"该站点的{kind}打点" if kind.startswith("自建")
                          else f"该站点自建的{kind}")
                return (f"{site} 站点自有子域",
                        f"{phrase}（阻断后只影响其数据统计）", "② 跟踪子域拆站")
            if kind in AD_KINDS:
                return (f"{site} 站点自有子域", f"该站点的{kind}请求", "② 跟踪子域拆站")
            if kind in RES_KINDS:
                return (f"{site} 站点自有子域", "资源加载子域，被规则源判定为广告素材",
                        "② 跟踪子域拆站")
            return f"{site} 站点自有子域", kind, "② 跟踪子域拆站"

    reg_p = registrable(d)
    if reg_p in PLATFORM:
        f0 = infer_func(d)
        return (f"「{lab[0]}」（{reg_p} 托管站点）",
                f"第三方搭建的站点{('，此处为广告/素材子域' if f0 == '广告投放/素材加载' else '')}，"
                "被规则源判定为广告/追踪", "②a 托管平台")

    if len(lab) >= 3:
        reg0 = registrable(d)
        site_lab = reg0.split(".")[0]
        if (not looks_random(site_lab) and len(site_lab) >= 3
                and any(c in "aeiou" for c in site_lab)):
            f2 = infer_func(d)
            pre = d[: -len(reg0) - 1].rstrip(".")
            if f2 == "广告投放/素材加载":
                what = "广告/素材"
            elif f2 == "埋点统计/行为追踪":
                what = "统计/追踪"
            else:
                what = "广告/追踪"
            return (f"{reg0} 站点自有子域",
                    f"站点子域「{pre}」；该前缀被规则源判定为{what}（阻断仅影响这个子域）",
                    "②b 子域归属还原")

    reg = registrable(d)
    sld = reg.split(".")[0]
    if looks_random(sld) or any(looks_random(x) for x in lab[:-1] if len(x) > 9):
        return ("归属不明·随机字符域名", "一次性跳转/广告与挂马高发域名，建议拦截",
                "③ 随机域名")

    bw = BRAND_WORDS.get(sld.lower())
    if bw:
        return f"{bw}（官方/自有域名）", infer_func(d) or "自有跟踪打点", "④ 品牌词"

    f = infer_func(d)
    g = geo(d)
    if f and g:
        return f"未收录({g}站点)", f, "⑤ 国别/功能推断"
    if f:
        return "未收录归属", f, "⑤ 国别/功能推断"
    if g:
        return f"未收录({g}站点)", "该站点广告位或第三方广告脚本", "⑤ 国别/功能推断"
    return "未收录归属", "长尾广告/追踪域名", "⑤ 国别/功能推断"


def note(kind, value):
    """单条规则 -> (归属, 作用, 层次)"""
    if kind in ("ip-cidr", "ip-cidr6"):
        for pre, who in IP6_HINT:
            if value.startswith(pre):
                return who, "广告/追踪服务器 IP，直接丢弃请求", "IP 段"
        if ":" in value:
            return "归属不明", "广告/追踪服务器 IPv6，直接丢弃请求", "IP 段"
        return "归属不明", "广告/追踪服务器 IPv4 段，直接丢弃请求", "IP 段"

    if kind == "host-keyword":
        v = value.lower().lstrip("-")
        lab = v.split(".")
        for i in range(len(lab)):
            cand = ".".join(lab[i:])
            if "." in cand:
                hit = brand_of(cand)
                if hit:
                    return hit[0], hit[1] + "（关键词规则）", "① 品牌字典"
        hit = kw_brand(v)
        if hit:
            return hit[0], hit[1] + "（关键词规则）", "① 品牌字典"
        if v.startswith("xn--"):
            return "中文域名（Punycode）", "疑似推广/跳转域名", "关键词兜底"
        if looks_random(v.replace(".", "")):
            return "随机字符关键词", "批量生成的广告跳转域名", "关键词兜底"
        f = infer_func(v)
        if "." not in v:
            if f:
                return f"通用「{f}」关键词", f"拦截所有含「{v}」的域名（跨站点生效）", "关键词兜底"
            return (f"通用关键词「{v}」", "拦截所有含该字样的域名（跨站点，误杀风险中等）",
                    "关键词兜底")
        return "未收录归属", f"关键词「{v}」，{f or '广告/追踪'}", "关键词兜底"

    return note_domain(value)


# ======================= ④ 逐条注释 =======================
# 每条规则追加 ` # 归属｜作用`，同时输出字节级一致的纯净版
#!/usr/bin/env python3
"""给 .list 里每一条规则追加归属注释，同时输出去注释的纯净版。

用法：
    python3 annotate_lists.py [--srcdir output/src] [--outdir output/annotated]

输出：
    outdir/annotated/adblock-*.list   行尾注释版：`host, a.com, reject # 归属｜作用`
    outdir/clean/adblock-*.list       原始无注释版（MD5 与 srcdir 一致，可直接导入 QX）
"""


RE_LINE = re.compile(r"^(host|host-suffix|host-keyword|ip-cidr|ip-cidr6|ip6-cidr)\s*,\s*([^,]+)\s*,")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def process(src, dst_ann, dst_clean, layer, owner_cnt):
    ann_lines, raw_lines, total, unknown = [], [], 0, 0
    with open(src, encoding="utf-8") as f:
        for line in f:
            t = line.rstrip("\n")
            raw_lines.append(t)         # 纯净版逐行照抄，保证字节级一致
            m = RE_LINE.match(t.strip())
            if not m:
                ann_lines.append(t)     # 头部注释、空行原样保留
                continue
            kind, value = m.group(1), m.group(2).strip()
            owner, purpose, lay = note(kind, value)
            layer[lay] += 1
            total += 1
            if owner.startswith("未收录") or owner.startswith("归属不明"):
                unknown += 1
            else:
                owner_cnt[owner] += 1
            ann_lines.append(f"{t} # {owner}｜{purpose}")
            if total % 100000 == 0:
                print(f"    ... {total}", flush=True)
    with open(dst_ann, "w", encoding="utf-8") as f:
        f.write("\n".join(ann_lines) + "\n")
    with open(dst_clean, "w", encoding="utf-8") as f:
        f.write("\n".join(raw_lines) + "\n")
    return total, unknown


def annotate_main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--srcdir", default="output/src")
    ap.add_argument("--outdir", default="output")
    args = ap.parse_args()

    ann_dir = os.path.join(args.outdir, "annotated")
    clean_dir = os.path.join(args.outdir, "clean")
    os.makedirs(ann_dir, exist_ok=True)
    os.makedirs(clean_dir, exist_ok=True)

    layer, owner_cnt = collections.Counter(), collections.Counter()
    summary = []
    for name in ("adblock-keywords.list", "adblock-mini.list",
                 "adblock-standard.list", "adblock-full.list"):
        src = os.path.join(args.srcdir, name)
        if not os.path.exists(src):
            print(f"跳过（不存在）：{src}", file=sys.stderr)
            continue
        base = name.replace(".list", "")
        ann = os.path.join(ann_dir, f"{base}-annotated.list")
        cln = os.path.join(clean_dir, name)
        print(f"处理 {name} ...", flush=True)
        total, unknown = process(src, ann, cln, layer, owner_cnt)
        ok_same = md5(src) == md5(cln)
        print(f"  {name}: {total} 条，已识别 {total - unknown}"
              f"（{100 * (total - unknown) / max(total, 1):.1f}%），"
              f"纯净版 MD5 一致={ok_same}")
        summary.append((name, total, total - unknown, ok_same))

    print("\n识别层次：", dict(layer))
    print("\n汇总：")
    for n, t, k, same in summary:
        print(f"  {n}: {t} 条 / 已识别 {k} / 纯净版校验 {same}")


# ======================= ⑤ 出表 =======================
# 一条规则一行的全量注释表、关键词表、归属排行、统计摘要
VER_ORDER = {"极简版": 0, "标准版": 1, "完整版": 2, "关键词规则": 3}
FILES = (("adblock-mini.list", "极简版"), ("adblock-standard.list", "标准版"),
         ("adblock-full.list", "完整版"), ("adblock-keywords.list", "关键词规则"))


def load(path, ver):
    d = collections.OrderedDict()
    if not os.path.exists(path):
        print(f"跳过（不存在）：{path}")
        return d
    with open(path, encoding="utf-8") as f:
        for line in f:
            t = line.strip()
            if not t or t.startswith("#"):
                continue
            m = RE_LINE.match(t)
            if m:
                d[(m.group(1), m.group(2).strip())] = None
    print(f"{ver}: {len(d)} 条")
    return d


def table_main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--srcdir", default="output/src")
    ap.add_argument("--outdir", default="output/tables")
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    p = lambda n: os.path.join(args.outdir, n)  # noqa: E731

    sets = {ver: load(os.path.join(args.srcdir, fn), ver) for fn, ver in FILES}
    full, kw, mini, std = (sets["完整版"], sets["关键词规则"],
                           sets["极简版"], sets["标准版"])
    if not full:
        raise SystemExit("完整版 .list 缺失，先运行 merge_rules.py")

    layer, owner_cnt = collections.Counter(), collections.Counter()
    by_type = collections.Counter()
    known_by_type = collections.Counter()
    kw_rows = []
    idx = known = 0

    with open(p("去广告规则完整注释表.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "规则类型", "域名/关键词", "策略",
                    "归属网站/App/SDK", "具体作用", "出现在哪些规则集"])
        for (kind, value) in list(full.keys()) + list(kw.keys()):
            owner, purpose, lay = note(kind, value)
            layer[lay] += 1
            by_type[kind] += 1
            found = not (owner.startswith("未收录") or owner.startswith("归属不明"))
            if found:
                known += 1
                known_by_type[kind] += 1
                owner_cnt[owner] += 1
            vers = []
            if (kind, value) in mini:
                vers.append("极简版")
            if (kind, value) in std:
                vers.append("标准版")
            if (kind, value) in full:
                vers.append("完整版")
            if (kind, value) in kw:
                vers.append("关键词规则")
            vers.sort(key=lambda x: VER_ORDER[x])
            idx += 1
            w.writerow([idx, kind, value, "reject", owner, purpose, "、".join(vers)])
            if kind == "host-keyword":
                kw_rows.append((value, owner, purpose.replace("（关键词规则）", "")))
            if idx % 100000 == 0:
                print(f"  ... {idx} 行", flush=True)

    print(f"\n完整注释表：{idx} 行 / {os.path.getsize(p('去广告规则完整注释表.csv')) / 1048576:.1f} MB")
    print(f"已识别归属 {known}（{100 * known / max(idx, 1):.1f}%）")

    with open(p("关键词规则注释表.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["关键词", "策略", "归属网站/App/SDK", "具体作用"])
        for v, o, u in kw_rows:
            w.writerow([v, "reject", o, u])

    with open(p("归属排行.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["排名", "归属网站/App/SDK", "命中规则数"])
        for i, (k2, c) in enumerate(owner_cnt.most_common(200), 1):
            w.writerow([i, k2, c])

    # 统计摘要
    lines = ["# 注释结果统计", "",
             f"- 规则总数：{idx}",
             f"- 已定位归属：{known}（{100 * known / max(idx, 1):.1f}%）",
             f"- 不同归属主体：{len(owner_cnt)}", "",
             "## 按规则类型", "",
             "| 类型 | 条数 | 已识别 | 占比 |", "|---|---|---|---|"]
    for t, c in by_type.most_common():
        lines.append(f"| {t} | {c} | {known_by_type[t]} | "
                     f"{100 * known_by_type[t] / c:.1f}% |")
    lines += ["", "## 识别层次", "", "| 层次 | 命中 |", "|---|---|"]
    for lay, c in layer.most_common():
        lines.append(f"| {lay} | {c} |")
    lines += ["", "## 归属 TOP20", "", "| 排名 | 归属 | 命中 |", "|---|---|---|"]
    for i, (k2, c) in enumerate(owner_cnt.most_common(20), 1):
        lines.append(f"| {i} | {k2} | {c} |")
    lines.append("")
    with open(p("统计摘要.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("表格与统计已输出到", args.outdir)


# ======================= ⑥ 抓取合并 =======================
# 读规则源清单，去重、父子域裁剪，按多源命中数分三档输出
UA = "Mozilla/5.0 (compatible; adblock-merge/1.0)"
DOMAIN_RE = re.compile(r"^[a-z0-9_]([a-z0-9_\-]{0,62}\.)*[a-z0-9\-]{1,63}$")
IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(/\d{1,2})?$")
JUNK = {"this_rule_set_is_made_by_sukkaw", "data", "null", "undefined",
        "xiaoqiang", "go-mpulse", "bllzgqbyp"}
SKIP_HEADS = ("USER-AGENT", "URL-REGEX", "GEOIP", "PROCESS-NAME", "SRC-IP",
              "DEST-PORT", "RULE-SET", "AND", "OR", "NOT")
TYPES = ("host", "host-suffix", "host-keyword", "ip-cidr", "ip-cidr6")

rules = {t: {} for t in TYPES}
stats, skipped = {}, {}


def fetch(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise last


def clean(v):
    v = v.strip().strip("'\"").strip()
    v = re.sub(r"^(\+\.|\*\.|\.)+", "", v)
    return v.strip(".").lower()


def add(t, v, idx):
    v = v.strip().strip("'\"")
    if IPV4_RE.match(v):
        rules["ip-cidr"].setdefault(v, set()).add(idx)
        return True
    if t in ("host", "host-suffix"):
        d = clean(v)
        if not DOMAIN_RE.match(d) or d in JUNK:
            return False
        rules[t].setdefault(d, set()).add(idx)
        return True
    if t == "host-keyword":
        d = clean(v)
        if d and d not in JUNK:
            rules[t].setdefault(d, set()).add(idx)
            return True
    if t in ("ip6-cidr", "ip-cidr6") and ":" in v:
        rules[t].setdefault(v, set()).add(idx)
        return True
    return False


def parse(txt, idx):
    ok = unk = 0
    for raw in txt.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") or line.endswith(":") or line.startswith("payload"):
            continue
        if line.startswith("- "):
            line = line[2:].strip()
        line = line.strip("'\"")
        parts = [p.strip().strip("'\"") for p in line.split(",")]
        head = parts[0].upper()
        if head in ("DOMAIN", "HOST") and len(parts) > 1:
            hit = add("host", parts[1], idx)
        elif head in ("DOMAIN-SUFFIX", "HOST-SUFFIX") and len(parts) > 1:
            hit = add("host-suffix", parts[1], idx)
        elif head in ("DOMAIN-KEYWORD", "HOST-KEYWORD") and len(parts) > 1:
            hit = add("host-keyword", parts[1], idx)
        elif head == "IP-CIDR" and len(parts) > 1:
            hit = add("ip-cidr", parts[1], idx)
        elif head in ("IP6-CIDR", "IP-CIDR6") and len(parts) > 1:
            hit = add("ip-cidr6", parts[1], idx)
        elif head in SKIP_HEADS:
            skipped[head] = skipped.get(head, 0) + 1
            hit = True
        elif "," not in line and line.split() and DOMAIN_RE.match(clean(line.split()[0])):
            hit = add("host-suffix", clean(line.split()[0]), idx)
        else:
            hit = False
        ok += 1 if hit else 0
        unk += 0 if hit else 1
    return ok, unk


def merge_main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", default="urls.txt")
    ap.add_argument("--outdir", default="output/src")
    args = ap.parse_args()
    os.makedirs(args.outdir, exist_ok=True)

    urls = [l.strip() for l in open(args.urls, encoding="utf-8")
            if l.strip() and not l.strip().startswith("#")]
    print(f"共 {len(urls)} 个规则源")

    for idx, url in enumerate(urls, 1):
        name = url.rstrip("/").split("/")[-1]
        try:
            txt = fetch(url)
        except Exception as e:  # noqa: BLE001
            stats[idx] = (name, 0, f"抓取失败 {type(e).__name__}")
            print(f"[{idx}] FAIL {name}: {e}", file=sys.stderr)
            continue
        if "<html" in txt[:300].lower():
            stats[idx] = (name, 0, "已失效（返回 HTML）")
            print(f"[{idx}] DEAD {name}", file=sys.stderr)
            continue
        ok, unk = parse(txt, idx)
        stats[idx] = (name, ok, f"ok（未识别 {unk}）" if unk else "ok")
        print(f"[{idx}] {name}: {ok} 条", flush=True)

    alive = [i for i, s in stats.items() if s[2].startswith("ok")]
    if len(alive) < len(urls) * 0.6:
        sys.exit(f"有效源只剩 {len(alive)}/{len(urls)}，疑似大面积失效，中止以免覆盖产物")

    suf = rules["host-suffix"]

    def parent_covered(d):
        lab = d.split(".")
        return any(".".join(lab[i:]) in suf for i in range(1, len(lab) - 1))

    rules["host"] = {h: v for h, v in rules["host"].items()
                     if h not in suf and not parent_covered(h)}
    rules["host-suffix"] = {d: v for d, v in rules["host-suffix"].items()
                            if not parent_covered(d)}

    small = {i for i, v in stats.items() if v[2].startswith("ok") and v[1] < 5000}

    def keep(s, floor):
        return len(s) >= floor or bool(s & small)

    def dump(fname, title, floor=1, keywords=False, ips=True, domains=True):
        n = 0
        body = [
            f"# {title}",
            f"# 合并去重自 {len(alive)} 个规则源，共 @N@ 条",
            "# Quantumult X 原生 filter 语法",
            f"# 自动更新：{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}",
            "",
        ]
        if domains:
            for d in sorted(v for v, s in rules["host"].items() if keep(s, floor)):
                body.append(f"host, {d}, reject")
                n += 1
            for d in sorted(v for v, s in rules["host-suffix"].items() if keep(s, floor)):
                body.append(f"host-suffix, {d}, reject")
                n += 1
        if keywords:
            for d in sorted(rules["host-keyword"]):
                body.append(f"host-keyword, {d}, reject")
                n += 1
        if ips:
            def _mask(kind, v):
                # QuanX 的 IP 规则必须是 CIDR，裸 IP 会整份报 Invalid Line
                v = v.strip()
                if "/" in v:
                    return v
                return v + ("/128" if kind == "ip-cidr6" else "/32")
            for d in sorted(rules["ip-cidr"]):
                body.append(f"ip-cidr, {_mask('ip-cidr', d)}, reject, no-resolve")
                n += 1
            # QuanX 的引用资源不认 ip-cidr6（会整份 Invalid Line），直接不输出
        body.append("")
        path = os.path.join(args.outdir, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(body).replace("@N@", str(n)))
        print(f"{path}: {n} 条 / {os.path.getsize(path) / 1048576:.2f} MB", flush=True)
        return n

    std = dump("adblock-standard.list", "去广告合集 · 标准版", 3)
    mini = dump("adblock-mini.list", "去广告合集 · 极简版", 5)
    full = dump("adblock-full.list", "去广告合集 · 完整版", 1)
    kw = dump("adblock-keywords.list", "可选：关键词规则（需在 QX 中手动启用）", 99,
              keywords=True, ips=False, domains=False)

    # 合并报告
    lines = ["# 合并报告", "",
             f"生成时间：{time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}", "",
             "| # | 规则源文件 | 解析条数 | 状态 |", "|---|---|---|---|"]
    for i in sorted(stats):
        name, cnt, st = stats[i]
        lines.append(f"| {i} | `{name}` | {cnt} | {st} |")
    lines += ["", "## 统计", "",
              f"- 有效源：{len(alive)} / {len(urls)}",
              f"- host：{len(rules['host'])}",
              f"- host-suffix：{len(rules['host-suffix'])}",
              f"- ip-cidr：{len(rules['ip-cidr'])}",
              f"- ip-cidr6：{len(rules['ip-cidr6'])}",
              f"- host-keyword：{len(rules['host-keyword'])}",
              "",
              f"- 标准版：{std} 条",
              f"- 极简版：{mini} 条",
              f"- 完整版：{full} 条",
              f"- 关键词版：{kw} 条",
              "",
              f"- 丢弃的规则类型：{dict(skipped)}", ""]
    with open(os.path.join(args.outdir, "合并报告.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("HOST", len(rules["host"]), "SUF", len(rules["host-suffix"]),
          "IP", len(rules["ip-cidr"]), "IP6", len(rules["ip-cidr6"]),
          "KW", len(rules["host-keyword"]))
    print("STD", std, "MINI", mini, "FULL", full, "KWset", kw)
    print("SKIP", skipped)


# ======================= ⑦ 命令行入口 =======================

def _run(fn, argv):
    old = sys.argv
    sys.argv = ["qx-adblock.py"] + argv
    try:
        fn()
    finally:
        sys.argv = old


def cmd_strip(src, dst):
    n = 0
    with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8") as o:
        for line in f:
            t = line.rstrip("\n")
            if " # " in t and not t.lstrip().startswith("#"):
                t = t.split(" # ", 1)[0]
            o.write(t + "\n")
            n += 1
    print(f"{dst}: {n} 行")


def main():
    ap = argparse.ArgumentParser(
        prog="qx-adblock.py",
        description="Quantumult X 去广告规则：抓取合并 + 逐条归属注释 + 出表")
    ap.add_argument("action", nargs="?", default="all",
                    choices=["all", "merge", "annotate", "table", "strip"],
                    help="要执行的步骤，默认 all")
    ap.add_argument("args", nargs="*", help="strip 模式下的 输入.list 输出.list")
    ap.add_argument("--urls", default="urls.txt", help="规则源清单")
    ap.add_argument("--outdir", default="output", help="产物根目录")
    ap.add_argument("--srcdir", default=None, help="注释/出表的输入目录")
    a = ap.parse_args()

    if a.action == "strip":
        if len(a.args) != 2:
            ap.error("strip 需要两个参数：输入 .list 与输出 .list")
        return cmd_strip(a.args[0], a.args[1])

    srcdir = a.srcdir or os.path.join(a.outdir, "src")
    t0 = time.time()
    if a.action in ("all", "merge"):
        _run(merge_main, ["--urls", a.urls, "--outdir", os.path.join(a.outdir, "src")])
    if a.action in ("all", "annotate"):
        _run(annotate_main, ["--srcdir", srcdir, "--outdir", a.outdir])
    if a.action in ("all", "table"):
        _run(table_main, ["--srcdir", srcdir, "--outdir", os.path.join(a.outdir, "tables")])
    print(f"\n完成，用时 {time.time() - t0:.0f}s，产物目录 {os.path.abspath(a.outdir)}")


if __name__ == "__main__":
    main()
