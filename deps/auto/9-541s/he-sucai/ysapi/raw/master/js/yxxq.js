/**
 * 映像星球（yxxq65.cc 等六线路）TVBox / 影视仓 JS 源
 * ------------------------------------------------------------------
 * 站点：https://www.yxxq65.cc/   备用 10 / 50 / 1 / 2 / 40 线路（同一套片库）
 * 类型：苹果CMS V10 + mxpro 主题（站内 HTML 用 /html/vd<hash>.html 伪静态）
 *
 * 本源走站点**自带采集接口**（与站内 HTML 片库同源，实测同页 16/20 重合）：
 *   {host}/api.php/provide/vod/?ac=list|detail&t={分类}&pg={页码}&wd={关键词}&ids={id}
 *   ├ ac=list    轻量列表（封面/名称/备注）
 *   ├ ac=detail  详情（含 vod_play_from / vod_play_url，苹果CMS 标准 $$$ 分线路、# 分集）
 *   └ 过滤：year 年份 / area 地区 / class 剧情 / by=time|hits|score + order / h=小时
 * 实测：6 个域名返回完全一致；分页 pagecount 真实；直链 m3u8 免 Referer 可直接播
 *       （如 https://fengbao12.com/.../index.m3u8 → 64KB 播放列表 / 单分段 500KB+ 正常下载）。
 *
 * 播放：解析接口给出的线路分两类——
 *   · 直链（.m3u8 / .mp4）：parse:0 直接交给播放器；
 *   · 第三方站页面（youku/qq/iqiyi/bilibili/mgtv…）：parse:1 交给 App 走解析/嗅探。
 *   两条线都保留，直链线路排在前，页面线路名后加「·解析」提示。
 *
 * 契约（本 App 的 JS 桥要求）：
 *   所有方法返回 JSON **字符串**（返回对象会被 Async.call 当 Promise 等 then → 界面空白）；
 *   play() 只回 url，header 只带 User-Agent；只导出 export default；
 *   type_id 不带斜杠；home() 不做网络请求（分类内置秒出，列表交给 homeVod）。
 * 防屏蔽：六域名轮询 + 腾讯/阿里/360 DoH 解析后 IP 直连（带 Host 头）。
 */
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';

const HOSTS = [
    'https://www.yxxq65.cc',
    'https://www.yxxq10.cc',
    'https://www.yxxq50.cc',
    'https://www.yxxq1.cc',
    'https://www.yxxq2.cc',
    'https://www.yxxq40.cc'
];
const DOH = [
    'https://doh.pub/dns-query?name={h}&type=A',
    'https://dns.alidns.com/resolve?name={h}&type=A',
    'https://doh.360.cn/resolve?name={h}&type=A'
];
const TIMEOUT = 20000;
const PROBE_TIMEOUT = 9000;
const API = '/api.php/provide/vod/';
const SITE = '映像星球';

// t=6(少儿) / t=55(片单推荐) 接口返回 0 条，不列出来
const CLASSES = [
    { type_id: '1', type_name: '电影' },
    { type_id: '2', type_name: '电视剧' },
    { type_id: '3', type_name: '综艺' },
    { type_id: '4', type_name: '动漫' },
    { type_id: '7', type_name: '纪录片' },
    { type_id: '39', type_name: '短剧' },
    { type_id: '53', type_name: '体育' }
];

const OPTS = {
    year: ['2026', '2025', '2024', '2023', '2022', '2021', '2020'],
    area: ['大陆', '香港', '台湾', '美国', '韩国', '日本', '泰国', '英国', '法国', '印度', '其它'],
    cls: ['喜剧', '爱情', '动作', '科幻', '恐怖', '剧情', '战争', '动画', '悬疑', '犯罪', '冒险', '奇幻', '武侠', '古装', '家庭', '历史', '纪录'],
    by: [{ n: '最新更新', v: 'time' }, { n: '最多播放', v: 'hits' }, { n: '评分最高', v: 'score' }],
    h: [{ n: '全部', v: '' }, { n: '一天内', v: '24' }, { n: '一周内', v: '168' }, { n: '一月内', v: '720' }]
};
function optList(arr) {
    const out = [{ n: '全部', v: '' }];
    for (let i = 0; i < arr.length; i++) {
        if (typeof arr[i] === 'string') out.push({ n: arr[i], v: arr[i] });
        else out.push(arr[i]);
    }
    return out;
}
function filters() {
    const f = {};
    for (let i = 0; i < CLASSES.length; i++) {
        f[CLASSES[i].type_id] = [
            { key: 'by', name: '排序', value: optList(OPTS.by) },
            { key: 'h', name: '时效', value: optList(OPTS.h) },
            { key: 'year', name: '年份', value: optList(OPTS.year) },
            { key: 'area', name: '地区', value: optList(OPTS.area) },
            { key: 'class', name: '剧情', value: optList(OPTS.cls) }
        ];
    }
    return f;
}

let _base = '', _ipHost = '';

/* ---------------- 网络 ---------------- */
function get_(url, referer, extra, timeout) {
    try {
        const headers = { 'User-Agent': UA, 'Accept-Language': 'zh-CN,zh;q=0.9' };
        if (referer) headers['Referer'] = referer;
        // DoH 后走 IP 直连时必须补 Host（站点按 Host 路由）
        if (_ipHost && /^https?:\/\/\d+\.\d+\.\d+\.\d+/.test(url)) headers['Host'] = _ipHost;
        if (extra) for (const k in extra) headers[k] = extra[k];
        const res = req(url, { headers: headers, timeout: timeout || TIMEOUT });
        return (res && res.content) ? res.content : '';
    } catch (e) {
        return '';
    }
}
function dohResolveAll(host) {
    for (let i = 0; i < DOH.length; i++) {
        const body = get_(DOH[i].replace('{h}', host), '', { 'Accept': 'application/dns-json' }, PROBE_TIMEOUT);
        if (!body) continue;
        try {
            const ans = (JSON.parse(body) || {}).Answer || [];
            const ips = [];
            for (let k = 0; k < ans.length; k++) {
                const a = ans[k];
                if (a && (a.type === 1 || a.type === '1') && a.data && ips.indexOf(String(a.data)) < 0) ips.push(String(a.data));
            }
            if (ips.length) return ips;
        } catch (e) { }
    }
    return [];
}
function hostOk(prefix) {
    const h = get_(prefix + API + '?ac=list&t=1&pg=1', '', null, PROBE_TIMEOUT);
    return h.indexOf('"vod_id"') >= 0;
}
function base() {
    if (_base) return _base;
    for (let i = 0; i < HOSTS.length; i++) {
        if (hostOk(HOSTS[i])) { _base = HOSTS[i]; return _base; }
    }
    // 六域名全不通：DoH 解析 → IP 直连 + Host 头（每域名试前 3 个 IP）
    for (let i = 0; i < HOSTS.length; i++) {
        const host = HOSTS[i].replace(/^https?:\/\//, '');
        const ips = dohResolveAll(host);
        for (let k = 0; k < Math.min(ips.length, 3); k++) {
            _ipHost = host;
            if (hostOk('https://' + ips[k])) { _base = 'https://' + ips[k]; return _base; }
            _ipHost = '';
        }
    }
    _base = HOSTS[0];
    return _base;
}

/**
 * 调采集接口。ac=detail 取详情/播放地址。
 * 注意：ac=list 不返回 vod_pic（封面会全空），所以列表也统一用 ac=detail（20 条约 48KB，可接受）。
 * params: { pg, t, ids, wd, year, area, class, by, order, h }
 */
function api(ac, params) {
    let qs = '';
    for (const k in params) {
        const v = params[k];
        if (v === '' || v == null) continue;
        qs += '&' + k + '=' + encodeURIComponent(v);
    }
    const body = get_(base() + API + '?ac=' + ac + qs);
    if (!body) return null;
    try { return JSON.parse(body); } catch (e) { return null; }
}

/* ---------------- 工具 ---------------- */
function txt(s) {
    return String(s == null ? '' : s)
        .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>')
        .replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
}
function json(o) { return JSON.stringify(o); }
function isDirect(u) {
    const s = String(u == null ? '' : u);
    return /\.(m3u8|mp4|flv|mkv|avi|m4a|ts)(\?|$)/i.test(s)
        || /\/index\.m3u8/i.test(s) || /\.m3u8\?/i.test(s);
}
function pic(u) {
    let p = String(u == null ? '' : u).trim();
    if (!p) return '';
    if (p.indexOf('//') === 0) p = 'https:' + p;
    return p.replace(/&amp;/g, '&');
}
// 列表项（首页/分类/搜索共用）
function listOf(list) {
    const out = [];
    for (let i = 0; i < (list || []).length; i++) {
        const v = list[i];
        if (!v || !v.vod_id) continue;
        out.push({
            vod_id: String(v.vod_id),
            vod_name: String(v.vod_name == null ? '' : v.vod_name),
            vod_pic: pic(v.vod_pic),
            vod_remarks: String(v.vod_remarks == null ? '' : v.vod_remarks)
        });
    }
    return out;
}
// 播放线路：直链优先，页面链接标注「·解析」
function playLines(v) {
    const froms = String(v.vod_play_from == null ? '' : v.vod_play_from).split('$$$');
    const urls = String(v.vod_play_url == null ? '' : v.vod_play_url).split('$$$');
    const direct = [], pages = [];
    for (let i = 0; i < urls.length; i++) {
        const eps = String(urls[i] || '').trim();
        if (!eps) continue;
        const name = (i < froms.length && froms[i]) ? froms[i] : ('线路' + (i + 1));
        const first = eps.split('#')[0];
        const u = first.indexOf('$') >= 0 ? first.split('$')[1] : first;
        if (!/^https?:\/\//i.test(u)) continue;
        const item = { name: name, eps: eps };
        if (isDirect(u)) direct.push(item); else pages.push(item);
    }
    const all = direct.concat(pages);
    if (!all.length) return null;
    const names = [], lists = [];
    for (let i = 0; i < all.length; i++) {
        names.push(all[i].name);
        lists.push(all[i].eps);
    }
    return { from: names.join('$$$'), url: lists.join('$$$') };
}

/* ---------------- 首页 / 分类 / 搜索 ---------------- */
// home() 不发网络请求：分类与筛选是内置的，先让界面秒出分类栏
function home() {
    return json({ class: CLASSES, filters: filters() });
}
function homeVod() {
    const r = api('detail', { pg: 1 });
    return json({ list: r ? listOf(r.list) : [] });
}
function category(tid, pg, filter, extend) {
    const t = String(tid == null ? '' : tid).replace(/[^0-9]/g, '') || '1';
    const p = parseInt(pg, 10) || 1;
    const ext = extend || {};
    const r = api('detail', {
        t: t,
        pg: p,
        by: ext.by || 'time',
        order: 'desc',
        h: ext.h || '',
        year: ext.year || '',
        area: ext.area || '',
        'class': ext['class'] || ''
    });
    const list = r ? listOf(r.list) : [];
    const pc = r && r.pagecount ? parseInt(r.pagecount, 10) : 0;
    return json({
        list: list,
        page: p,
        pagecount: pc > 0 ? pc : (list.length ? p + 1 : p),
        limit: r && r.limit ? parseInt(r.limit, 10) : list.length,
        total: r && r.total ? parseInt(r.total, 10) : 0
    });
}
function search(wd, quick, pg) {
    const kw = String(wd == null ? '' : wd).trim();
    if (!kw) return json({ list: [] });
    const p = parseInt(pg, 10) || 1;
    const r = api('detail', { wd: kw, pg: p });
    const list = r ? listOf(r.list) : [];
    const pc = r && r.pagecount ? parseInt(r.pagecount, 10) : 0;
    return json({
        list: list,
        page: p,
        pagecount: pc > 0 ? pc : (list.length >= 20 ? p + 1 : p),
        limit: r && r.limit ? parseInt(r.limit, 10) : list.length,
        total: r && r.total ? parseInt(r.total, 10) : 0
    });
}

/* ---------------- 详情 ---------------- */
function detailContent(id) {
    const vid = String(id == null ? '' : id).replace(/[^0-9]/g, '');
    if (!vid) return json({ list: [] });
    const r = api('detail', { ids: vid });
    const v = r && r.list && r.list[0];
    if (!v) return json({ list: [] });
    const lines = playLines(v);
    const vod = {
        vod_id: String(v.vod_id),
        vod_name: String(v.vod_name == null ? '' : v.vod_name),
        vod_pic: pic(v.vod_pic),
        vod_year: String(v.vod_year == null ? '' : v.vod_year),
        vod_area: String(v.vod_area == null ? '' : v.vod_area),
        vod_remarks: String(v.vod_remarks == null ? '' : v.vod_remarks),
        vod_actor: txt(v.vod_actor),
        vod_director: txt(v.vod_director),
        vod_content: txt(v.vod_content) || (txt(v.vod_class) + (v.vod_year ? ' · ' + v.vod_year : '')),
        type_name: String(v.type_name == null ? '' : v.type_name),
        vod_play_from: lines ? lines.from : SITE,
        vod_play_url: lines ? lines.url : ''
    };
    if (!lines) {
        // 没有任何可播线路时给个占位，避免 App 认为详情无效
        vod.vod_play_url = '暂无播放地址$' + vid;
    }
    return json({ list: [vod] });
}

/* ---------------- 播放 ---------------- */
function play(flag, id, flags) {
    let url = String(id == null ? '' : id).trim();
    // 兼容「名称$地址」或直接传地址
    if (url.indexOf('$') >= 0 && url.indexOf('://') > 0) url = url.split('$').slice(1).join('$');
    if (!/^https?:\/\//i.test(url)) {
        return json({ parse: 0, jx: 0, url: '', msg: '未解析到播放地址', header: '' });
    }
    const header = json ? JSON.stringify({ 'User-Agent': UA }) : '';
    if (isDirect(url)) {
        // 直链（m3u8/mp4）：直接播，实测免 Referer
        return json({ parse: 0, jx: 0, url: url, msg: '', header: header });
    }
    // 第三方站页面：交给 App 的解析/嗅探
    return json({ parse: 1, jx: 0, url: url, msg: '', header: header });
}

/* ---------------- 嗅探判定 ---------------- */
// 本源基本走直链，不需要自动嗅探，但必须导出（App 会调用，缺了会抛错）
function sniffer() { return false; }
function isVideo(url) {
    return isDirect(String(url == null ? '' : url));
}

export default {
    init: function () { },
    home: home,
    homeVod: homeVod,
    category: category,
    detail: detailContent,
    play: play,
    search: search,
    sniffer: sniffer,
    isVideo: isVideo
};
