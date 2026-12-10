/**
 * 樱之空动漫基地（skr.skr1.cc:666）TVBox / 影视仓 JS 源
 * ------------------------------------------------------------------
 * 站点：https://skr.skr1.cc:666/   （站点标题标注备用域名 skr.cc / dmjd.com）
 * 类型：苹果CMS V10（伪静态用「目录 + 斜杠」，没有 .html 后缀）
 * 注意：本站**无任何安全验证/人机验证**，搜索也不需要验证码（已实测），符合交付要求。
 *
 * 实测结构：
 *   首页        /
 *   分类列表    /vodshow/{tid}-{area}-{order}-{cls}------{page}---/     （12 字段，f2=排序、f3=类型、f8=页码、f11=年份）
 *   分类        tid：1=桜漫 32=桜剧 46=日漫 47=国漫 85=美漫 84=电影 91=综艺 92=短剧 81=大陆剧 82=港台剧 83=海外剧
 *   排序        f2 = time（按最新）/ hits（按最热）/ score（按评分）
 *   详情        /voddetail/{id}/     卡片 <li class="vodlist_item">（封面在 data-original）
 *   播放        /vodplay/{id}-{sid}-{nid}/   页内 var player_data={...}
 *   搜索        /vodsearch/{关键词}-------------/  分页 /vodsearch/{关键词}----------{page}---/   实测无验证码
 *
 * 播放（本站全为直链，无需嗅探）：
 *   播放页 player_data.url 是 **base64 + %XX 双重编码** 的地址（encrypt=2）：
 *     https://vodcnd17.ajupf.com/…/index.m3u8
 *   本源在 JS 里做 base64 解码 + %XX 还原，直接返回 parse:0 给播放器（实测免 Referer，
 *   主列表 → 变体列表（绝对路径 /…/2736kb/hls/index.m3u8）→ 分段 1.7MB 均正常）。
 *
 * 契约（本 App 的 JS 桥要求）：
 *   所有方法返回 JSON **字符串**；play() 只回 url，header 只带 User-Agent；
 *   只导出 export default；type_id 不带斜杠；home() 不做网络请求。
 */
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';

// 站点标题标注「skr.cc 或 dmjd.com」，实测四个域名与用户给的 :666 端口站完全同源（首页字节数一致）
const HOSTS = [
    'https://skr.skr1.cc:666',
    'https://www.skr.cc',
    'https://skr.cc',
    'https://www.dmjd.com',
    'https://dmjd.com'
];
const DOH = [
    'https://doh.pub/dns-query?name={h}&type=A',
    'https://dns.alidns.com/resolve?name={h}&type=A',
    'https://doh.360.cn/resolve?name={h}&type=A'
];
const TIMEOUT = 20000;
const PROBE_TIMEOUT = 9000;
const SITE = '樱之空';

// t=3(桜歌) / 74(日语学习) 内容为空，不列出
const CLASSES = [
    { type_id: '1', type_name: '桜漫' },
    { type_id: '46', type_name: '日漫' },
    { type_id: '47', type_name: '国漫' },
    { type_id: '85', type_name: '美漫' },
    { type_id: '32', type_name: '桜剧' },
    { type_id: '81', type_name: '大陆剧' },
    { type_id: '82', type_name: '港台剧' },
    { type_id: '83', type_name: '海外剧' },
    { type_id: '84', type_name: '电影' },
    { type_id: '91', type_name: '综艺' },
    { type_id: '92', type_name: '短剧' }
];

const OPTS = {
    order: [{ n: '按最新', v: 'time' }, { n: '按最热', v: 'hits' }, { n: '按评分', v: 'score' }],
    year: ['2026', '2025', '2024', '2023', '2022', '2021', '2020', '2019', '2018'],
    cls: ['神作', '校园', '后宫', '穿越', '异世', '福利', '打斗', '智斗', '恋爱', '运动', '百合', '萌系', '音乐', '偶像', '搞笑', '热血', '治愈', '悬疑']
};
function optList(arr) {
    const out = [{ n: '全部', v: '' }];
    for (let i = 0; i < arr.length; i++) out.push(typeof arr[i] === 'string' ? { n: arr[i], v: arr[i] } : arr[i]);
    return out;
}
function filters() {
    const f = {};
    for (let i = 0; i < CLASSES.length; i++) {
        f[CLASSES[i].type_id] = [
            { key: 'order', name: '排序', value: OPTS.order },
            { key: 'cls', name: '类型', value: optList(OPTS.cls) },
            { key: 'year', name: '年份', value: optList(OPTS.year) }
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
    const h = get_(prefix + '/vodshow/1-----------/', '', null, PROBE_TIMEOUT);
    return h.indexOf('/voddetail/') >= 0;
}
function base() {
    if (_base) return _base;
    for (let i = 0; i < HOSTS.length; i++) {
        if (hostOk(HOSTS[i])) { _base = HOSTS[i]; return _base; }
    }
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

/* ---------------- 工具 ---------------- */
function txt(s) {
    return String(s == null ? '' : s)
        .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&quot;/g, '"')
        .replace(/&#39;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>')
        .replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim();
}
function json(o) { return JSON.stringify(o); }
function pick(re, s, idx) {
    const m = re.exec(String(s == null ? '' : s));
    if (!m) return '';
    const i = idx == null ? 1 : idx;
    return m[i] == null ? '' : String(m[i]);
}
// 纯 JS base64 解码（QuickJS 没有 atob，app 也不保证提供）
const B64C = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
function b64decode(str) {
    const s = String(str == null ? '' : str).replace(/[^A-Za-z0-9+/=]/g, '');
    let out = '', i = 0;
    while (i < s.length) {
        const e1 = B64C.indexOf(s.charAt(i++));
        const e2 = B64C.indexOf(s.charAt(i++));
        const c3 = s.charAt(i++);
        const e4 = B64C.indexOf(s.charAt(i++));
        const e3 = c3 === '=' ? -1 : B64C.indexOf(c3);
        if (e1 < 0 || e2 < 0) break;
        out += String.fromCharCode((e1 << 2) | ((e2 & 0x30) >> 4));
        if (e3 >= 0) out += String.fromCharCode(((e2 & 0x0f) << 4) | ((e3 & 0x3c) >> 2));
        if (e4 >= 0) out += String.fromCharCode(((e3 & 0x03) << 6) | e4);
    }
    return out;
}
function unesc(s) {
    return String(s == null ? '' : s).replace(/%([0-9A-Fa-f]{2})/g, function (m, h) { return String.fromCharCode(parseInt(h, 16)); });
}
function fixPic(u) {
    let p = String(u == null ? '' : u).trim().replace(/&amp;/g, '&');
    if (!p) return '';
    if (p.indexOf('//') === 0) p = 'https:' + p;
    return p;
}
function isDirect(u) {
    const s = String(u == null ? '' : u);
    return /^https?:\/\//i.test(s) && /\.(m3u8|mp4|flv|mkv|avi|ts)(\?|$)/i.test(s);
}
// 12 字段列表地址：f0=tid f1=地区 f2=排序 f3=类型 f8=页码 f11=年份（末段是斜杠，没有 .html）
function catUrl(tid, ext, pg) {
    const e = ext || {};
    const f = [
        String(tid == null ? '1' : tid).replace(/[^0-9]/g, '') || '1',
        e.area || '',
        e.order || 'time',
        e.cls || '',
        '', '', '', '',
        pg > 1 ? String(pg) : '',
        '', '',
        e.year || ''
    ];
    return base() + '/vodshow/' + f.join('-') + '/';
}
// 卡片：<li class="vodlist_item"> / <li class="searchlist_item"> 两种排版
function parseCards(html) {
    const out = [];
    if (!html) return out;
    let parts = String(html).split('class="searchlist_item"');
    if (parts.length < 2) parts = String(html).split('class="vodlist_item');
    for (let i = 1; i < parts.length; i++) {
        const blk = parts[i].slice(0, 1400);
        const href = pick(/href="(\/voddetail\/\d+\/?)"/, blk) || pick(/href="(\/voddetail\/\d+)"/, blk);
        const id = pick(/\/voddetail\/(\d+)/, href);
        if (!id) continue;
        const name = txt(pick(/vodlist_title["'][^>]*>[\s\S]{0,200}?<a[^>]*>([\s\S]{0,120}?)<\/a>/, blk))
            || txt(pick(/vodlist_title["'][^>]*>([\s\S]{0,120}?)<\/p>/, blk))
            || txt(pick(/alt="([^"]{1,80})"/, blk));
        let pic = fixPic(pick(/data-original="([^"]+)"/, blk));
        if (!pic) pic = fixPic(pick(/<img[^>]+src="([^"]+)"/, blk));
        let remarks = txt(pick(/class="pic_text[^"]*"[^>]*>([\s\S]{0,60}?)<\/span>/, blk));
        if (!remarks) remarks = txt(pick(/class="vodlist_sub"[^>]*>([\s\S]{0,40}?)<\/p>/, blk));
        if (!name) continue;
        out.push({ vod_id: id, vod_name: name, vod_pic: pic, vod_remarks: remarks });
    }
    const seen = {}, uniq = [];
    for (let i = 0; i < out.length; i++) {
        if (seen[out[i].vod_id]) continue;
        seen[out[i].vod_id] = 1;
        uniq.push(out[i]);
    }
    return uniq;
}
function maxPage(html) {
    let max = 1;
    const re = /\/vodshow\/\d+--------(\d+)---\//g;
    let m;
    while ((m = re.exec(String(html || '')))) {
        const n = parseInt(m[1], 10);
        if (n > max) max = n;
    }
    return max;
}

/* ---------------- 首页 / 分类 / 搜索 ---------------- */
function home() {
    return json({ class: CLASSES, filters: filters() });
}
function homeVod() {
    const b = base();
    let list = parseCards(get_(b + '/'));
    if (list.length < 10) list = parseCards(get_(b + '/vodshow/1-----------/'));
    return json({ list: list.slice(0, 60) });
}
function category(tid, pg, filter, extend) {
    const p = parseInt(pg, 10) || 1;
    const html = get_(catUrl(tid, extend, p));
    const list = parseCards(html);
    const pc = maxPage(html);
    return json({
        list: list,
        page: p,
        pagecount: pc > 1 ? pc : (list.length ? p + 1 : p),
        limit: 24,
        total: pc * 24
    });
}
function search(wd, quick, pg) {
    const kw = String(wd == null ? '' : wd).trim();
    if (!kw) return json({ list: [] });
    const p = parseInt(pg, 10) || 1;
    const b = base();
    const url = b + '/vodsearch/' + encodeURIComponent(kw) + (p > 1 ? '----------' + p + '---/' : '-------------/');
    const html = get_(url, b + '/');
    const list = parseCards(html);
    // 本站搜索只出第 1 页结果（第 2 页为站点侧空页），按单页返回，避免界面翻出空白页
    return json({ list: list, page: 1, pagecount: 1, limit: list.length, total: list.length });
}

/* ---------------- 详情 ---------------- */
function detailContent(id) {
    const vid = String(id == null ? '' : id).replace(/[^0-9]/g, '');
    if (!vid) return json({ list: [] });
    const b = base();
    const url = b + '/voddetail/' + vid + '/';
    const html = get_(url);
    if (!html || html.length < 1500) return json({ list: [] });

    let name = txt(pick(/<h1[^>]*>([\s\S]{0,140}?)<\/h1>/, html));
    if (!name) name = txt(pick(/property="og:title"\s+content="([^"]+)"/, html));
    const yearInName = pick(/\((\d{4})\)\s*$/, name);
    name = name.replace(/\s*\(\d{4}\)\s*$/, '').trim();
    const title = txt(pick(/<title>([\s\S]{0,120}?)<\/title>/, html));
    const year = yearInName || pick(/(19|20)\d{2}/, title) || '';
    const typeName = txt(pick(/(日漫|国漫|美漫|大陆剧|港台剧|海外剧|电影|综艺|短剧|动画|电视剧)/, title));
    // 封面：详情页 content_thumb 里的 lazyload data-original
    let pic = fixPic(pick(/class="content_thumb[\s\S]{0,600}?data-original="([^"]+)"/, html));
    if (!pic) pic = fixPic(pick(/property="og:image"\s+content="([^"]+)"/, html));
    if (!pic) pic = fixPic(pick(/class="vodlist_thumb[^"]*"[\s\S]{0,300}?data-original="([^"]+)"/, html));
    // 简介
    let content = txt(pick(/property="og:description"\s+content="([^"]{0,600})"/, html));
    if (!content) content = txt(pick(/name="description"\s+content="([^"]{0,600})"/, html));
    const descBlk = pick(/class="[^"]*(?:detail_content|content_desc|vod_content)[^"]*"[^>]*>([\s\S]{0,800}?)<\/(?:div|p)>/, html);
    if (descBlk) content = txt(descBlk) || content;
    const actor = txt(pick(/主演[：:]\s*([\s\S]{0,200}?)<\/(?:p|div|li)>/, html));
    const director = txt(pick(/导演[：:]\s*([\s\S]{0,120}?)<\/(?:p|div|li)>/, html));

    // 线路：tab 名在 alt 属性（<a ... alt="新二"><div>60</div></a>），列表块在其后依次出现
    const names = [];
    const tabRe = /class="play_source_tab[^"]*"[^>]*>([\s\S]{0,4000}?)<\/div>\s*<\/div>/;
    const tabBlk = pick(tabRe, html);
    const altRe = /alt="([^"]{1,20})"/g;
    let m;
    while ((m = altRe.exec(tabBlk))) names.push(m[1]);
    // 每个 content_playlist 是一个线路
    const lists = String(html).split('class="content_playlist');
    const lines = [];
    for (let i = 1; i < lists.length; i++) {
        const blk = lists[i].slice(0, 20000);
        const eps = [];
        const epRe = /<a[^>]+href="(\/vodplay\/\d+-\d+-\d+\/?)"[^>]*>([\s\S]{0,30}?)<\/a>/g;
        let e;
        while ((e = epRe.exec(blk))) eps.push(txt(e[2]) + '$' + e[1]);
        if (!eps.length) continue;
        const sid = pick(/-(\d+)-\d+\/?$/, eps[0]);
        lines.push({ name: names[lines.length] || ('线路' + (sid || (lines.length + 1))), eps: eps });
    }
    // 兜底：全局按 sid 分组
    if (!lines.length) {
        const groups = {}, order = [];
        const epRe = /<a[^>]+href="(\/vodplay\/\d+-\d+-\d+\/?)"[^>]*>([\s\S]{0,30}?)<\/a>/g;
        let e;
        while ((e = epRe.exec(html))) {
            const sid = pick(/-(\d+)-\d+\/?$/, e[1]);
            if (!sid) continue;
            if (!groups[sid]) { groups[sid] = []; order.push(sid); }
            groups[sid].push(txt(e[2]) + '$' + e[1]);
        }
        for (let i = 0; i < order.length; i++) lines.push({ name: '线路' + order[i], eps: groups[order[i]] });
    }

    const vod = {
        vod_id: vid,
        vod_name: name || title,
        vod_pic: pic,
        vod_year: year,
        type_name: typeName,
        vod_remarks: (yearInName ? yearInName + ' · ' : '') + '共' + lines.length + '线路',
        vod_actor: actor,
        vod_director: director,
        vod_content: content || (title + ' ' + SITE),
        vod_play_from: lines.length ? lines.map(function (x) { return x.name; }).join('$$$') : SITE,
        vod_play_url: lines.length ? lines.map(function (x) { return x.eps.join('#'); }).join('$$$') : ''
    };
    return json({ list: [vod] });
}

/* ---------------- 播放 ---------------- */
function play(flag, id, flags) {
    let path = String(id == null ? '' : id).trim();
    if (path.indexOf('$') >= 0 && path.indexOf('/vodplay/') > 0) path = path.split('$').slice(1).join('$');
    if (!path) return json({ parse: 0, jx: 0, url: '', msg: '缺少播放参数', header: '' });
    const b = base();
    const page = /^https?:\/\//i.test(path) ? path : (b + (path.charAt(0) === '/' ? path : '/' + path));
    const html = get_(page, b + '/');
    const raw = pick(/(?:player_data|player_aaaa)\s*=\s*(\{[\s\S]{0,5000}?\})\s*<\/script>/, html);
    let u = '';
    let encrypt = 0;
    try {
        const j = JSON.parse(raw.replace(/\\\//g, '/'));
        u = String(j.url == null ? '' : j.url);
        encrypt = parseInt(j.encrypt, 10) || 0;
    } catch (e) {
        u = pick(/"url"\s*:\s*"([^"]+)"/, raw).replace(/\\\//g, '/');
    }
    // 本站播放地址是 base64 + %XX 双重编码（encrypt=2）
    if (encrypt === 2 || (!/^https?:/i.test(u) && u)) {
        const d = unesc(b64decode(u));
        if (d) u = d;
    } else if (encrypt === 1) {
        u = unesc(u);
    }
    const header = JSON.stringify({ 'User-Agent': UA });
    if (isDirect(u)) {
        return json({ parse: 0, jx: 0, url: u, msg: '', header: header });
    }
    if (u && /^https?:\/\//i.test(u)) {
        // 极少见的非 m3u8 直链（如 mp4 带复杂参数）：仍按直链给
        return json({ parse: 0, jx: 0, url: u, msg: '', header: header });
    }
    // 兜底：交给 App 内置浏览器嗅探播放页
    return json({ parse: 1, jx: 0, url: page, msg: '', header: JSON.stringify({ 'User-Agent': UA, 'Referer': b + '/' }) });
}

/* ---------------- 嗅探判定 ---------------- */
function sniffer() { return true; }
function isVideo(url) {
    const u = String(url == null ? '' : url);
    if (!u) return false;
    if (u.indexOf('.html') >= 0 || u.indexOf('url=http') >= 0) return false;
    return /\.(m3u8|mp4|flv|mkv|avi|rm|wmv|mpg|m4a|ts)(\?|$)/i.test(u);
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
