// 豆瓣荐片 · 聚合入口（FongMi 5.9.9 模块蜘蛛 / QuickJS）
// 列表来自豆瓣（热门/最新/高分…），点开自动并发搜索多个影视采集源，按源分线路返回，选源即播。
import {Spider, net} from "catvod";

const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36";
const HD = { "User-Agent": UA, "Referer": "https://movie.douban.com/" };
const HM = { "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X)", "Referer": "https://m.douban.com/" };

const DEFAULT_SOURCES = [
  { name: "魔都", api: "https://www.mdzyapi.com/api.php/provide/vod/" },
  { name: "360", api: "https://360zy.com/api.php/provide/vod" },
  { name: "光速", api: "https://api.guangsuapi.com/api.php/provide/vod/" },
  { name: "红牛", api: "https://www.hongniuzy2.com/api.php/provide/vod/" },
  { name: "淘片", api: "https://taopianapi.com/cjapi/mc/vod/json.html" },
  { name: "速播", api: "https://subocj.com/api.php/provide/vod/" },
  { name: "大众", api: "https://cdn.dzzyapi.com/api.php/provide/vod/" }
];

const CATS = [
  { tid: "movie_hot", name: "🔥 电影·热门", type: "movie", tag: "热门" },
  { tid: "movie_new", name: "🆕 电影·最新", type: "movie", tag: "最新" },
  { tid: "movie_score", name: "⭐ 电影·豆瓣高分", type: "movie", tag: "豆瓣高分" },
  { tid: "movie_anime", name: "🎨 电影·动画", type: "movie", tag: "动画" },
  { tid: "tv_hot", name: "📺 剧集·热门", type: "tv", tag: "热门" },
  { tid: "tv_new", name: "🆕 剧集·最新", type: "tv", tag: "最新" },
  { tid: "tv_cn", name: "🇨🇳 剧集·国产剧", type: "tv", tag: "国产剧" },
  { tid: "tv_us", name: "🇺🇸 剧集·欧美剧", type: "tv", tag: "欧美剧" },
  { tid: "tv_jp", name: "🇯🇵 剧集·日剧", type: "tv", tag: "日剧" },
  { tid: "tv_kr", name: "🇰🇷 剧集·韩剧", type: "tv", tag: "韩剧" },
  { tid: "tv_anime", name: "🎌 剧集·日本动漫", type: "tv", tag: "日本动漫" },
  { tid: "tv_anime_cn", name: "🐉 剧集·国产动漫", type: "tv", tag: "国产动漫" }
];

function pic(u) {
  const s = String(u || "");
  if (!/doubanio\.com|douban\.com/i.test(s)) return s;
  if (s.indexOf("@Referer=") >= 0) return s;
  return s + "@Referer=https://movie.douban.com/";
}

function norm(s) {
  return String(s || "")
    .toLowerCase()
    .replace(/\(.*?\)|（.*?）|\[.*?\]|【.*?】/g, "")
    .replace(/[第季集部\s·・.\-_:：!！?？,，、'"“”‘’]/g, "")
    .replace(/\d+/g, "");
}

function jiacc(a, b) {
  if (!a || !b) return 0;
  const A = norm(a), B = norm(b);
  if (!A || !B) return 0;
  if (A === B) return 1;
  if (A.includes(B) || B.includes(A)) return 0.85;
  const ga = new Set();
  for (let i = 0; i < A.length - 1; i++) ga.add(A.slice(i, i + 2));
  const gb = new Set();
  for (let i = 0; i < B.length - 1; i++) gb.add(B.slice(i, i + 2));
  let inter = 0;
  for (const g of ga) if (gb.has(g)) inter++;
  return (2 * inter) / (ga.size + gb.size || 1);
}

function pickLine(playUrl) {
  const lines = String(playUrl || "").split("$$$");
  let best = "", bestScore = -1;
  for (const line of lines) {
    const eps = line.split("#").filter(x => x.includes("$"));
    if (!eps.length) continue;
    let score = Math.min(eps.length, 60);
    const first = eps[0].split("$").slice(1).join("$");
    if (/\.m3u8/i.test(first)) score += 40;
    if (/^https?:/i.test(first)) score += 20;
    if (score > bestScore) { bestScore = score; best = line; }
  }
  return best;
}

const SRC_TIMEOUT = 9000;      // 单个采集源请求超时
const SOFT_WAIT = 4000;        // 详情页最多等这么久就先用已返回的源
const HARD_WAIT = 8500;        // 一个源都没返回时的兜底等待
const CACHE_TTL = 10 * 60 * 1000;

export default class Douban extends Spider {
  constructor() {
    super();
    this.detailCache = {};
  }

  init(ext) {
    this.sources = DEFAULT_SOURCES;
    if (!ext) return;
    try {
      const o = typeof ext === "string" ? JSON.parse(ext) : ext;
      if (o && Array.isArray(o.sources) && o.sources.length) {
        this.sources = o.sources.filter(x => x && x.api).map(x => ({ name: x.name || "源", api: x.api }));
      }
    } catch (e) {}
  }

  async doubanList(type, tag, page) {
    const limit = 20;
    const start = (Math.max(1, Number(page || 1)) - 1) * limit;
    const url = "https://movie.douban.com/j/search_subjects?type=" + type + "&tag=" + encodeURIComponent(tag)
      + "&page_limit=" + limit + "&page_start=" + start + "&sort=recommend";
    const r = await net.json(url, { headers: HD, timeout: 15000 });
    const subs = (r && r.subjects) || [];
    const list = subs.map(it => ({
      vod_id: "db|" + it.id + "|" + encodeURIComponent(it.title) + "|" + type,
      vod_name: it.title,
      vod_pic: pic(it.cover),
      vod_remarks: (it.rate ? "豆瓣 " + it.rate : (it.is_new ? "新片" : "")) + (it.episodes_info ? " · " + it.episodes_info : "")
    }));
    return { list, page: Number(page || 1), pagecount: subs.length >= limit ? 99 : Number(page || 1), limit, total: subs.length >= limit ? 9999 : list.length };
  }

  homeContent(filter) {
    return { class: CATS.map(c => ({ type_id: c.tid, type_name: c.name })) };
  }

  async homeVideoContent() {
    const r = await this.doubanList("movie", "热门", 1);
    return { list: r.list.slice(0, 12) };
  }

  async categoryContent(tid, pg, filter, extend) {
    const c = CATS.find(x => x.tid === tid) || CATS[0];
    return this.doubanList(c.type, c.tag, pg);
  }

  async searchContent(key, quick, pg) {
    const kw = String(key || "").trim();
    if (!kw) return { list: [] };
    let list = [];
    try {
      const r = await net.json("https://movie.douban.com/j/subject_suggest?q=" + encodeURIComponent(kw), { headers: HD, timeout: 12000 });
      const arr = Array.isArray(r) ? r : [];
      list = arr.filter(it => it && it.id && (it.type === "movie" || it.type === "tv" || it.type === "tvshow")).map(it => ({
        vod_id: "db|" + it.id + "|" + encodeURIComponent(it.title) + "|" + (it.type === "movie" ? "movie" : "tv"),
        vod_name: it.title,
        vod_pic: pic(it.img),
        vod_remarks: (it.year ? it.year + " · " : "") + (it.sub_title || "")
      }));
    } catch (e) {
      list = [];
    }
    if (!list.length) {
      // 豆瓣没搜到就直接全网采集源搜
      const res = await this.multiSearch(kw);
      list = res.map(x => ({
        vod_id: "q|" + encodeURIComponent(kw),
        vod_name: x.vod_name,
        vod_pic: x.vod_pic,
        vod_remarks: "全网：" + x.n + " 源"
      }));
    }
    return { list: list.slice(0, 20) };
  }

  async cmsSearch(src, title) {
    const sep = src.api.includes("?") ? "&" : "?";
    const url = src.api + sep + "ac=detail&wd=" + encodeURIComponent(title);
    const r = await net.json(url, { headers: { "User-Agent": UA }, timeout: SRC_TIMEOUT });
    const arr = (r && r.list) || [];
    let best = null, bestScore = 0;
    for (const it of arr) {
      const sc = jiacc(it.vod_name, title);
      if (sc > bestScore) { bestScore = sc; best = it; }
    }
    if (!best || bestScore < 0.55) return null;
    const line = pickLine(best.vod_play_url);
    if (!line) return null;
    return { name: src.name, line, item: best };
  }

  async multiSearch(title) {
    const jobs = this.sources.map(src =>
      this.cmsSearch(src, title).then(r => r).catch(() => null)
    );
    const res = (await Promise.all(jobs)).filter(Boolean);
    return res.map(r => ({ n: r.name, vod_name: r.item.vod_name, vod_pic: pic(r.item.vod_pic || "") }));
  }

  // 并发搜所有采集源：谁先回来先用谁，最多等 SOFT_WAIT；一个都没有就继续等到 HARD_WAIT
  async gatherSources(title) {
    const results = [];
    const total = this.sources.length;
    let left = total;
    let done;
    const allDone = new Promise(r => { done = r; });
    this.sources.forEach(src => {
      Promise.resolve()
        .then(() => this.cmsSearch(src, title))
        .then(r => { if (r) results.push(r); })
        .catch(() => null)
        .then(() => { if (--left === 0) done(); });
    });
    await Promise.race([allDone, net.sleep(SOFT_WAIT)]);
    if (!results.length) {
      await Promise.race([allDone, net.sleep(HARD_WAIT - SOFT_WAIT)]);
    }
    // 按预设源顺序重排，保证「魔都/360/…」次序稳定
    const order = {};
    this.sources.forEach((x, i) => { order[x.name] = i; });
    results.sort((a, b) => (order[a.name] || 0) - (order[b.name] || 0));
    return results;
  }

  async detailContent(ids) {
    const out = [];
    for (const id of ids) {
      const hit = this.detailCache[id];
      if (hit && Date.now() - hit.at < CACHE_TTL) { out.push(hit.item); continue; }
      const parts = String(id).split("|");
      const title = parts.length > 2 ? decodeURIComponent(parts[2]) : "";
      const doubanId = parts.length > 1 && parts[1] ? parts[1] : "";
      // 豆瓣元信息与采集源搜索同时进行，不再串行等
      const metaP = (doubanId && !id.startsWith("q|"))
        ? net.json("https://m.douban.com/rexxar/api/v2/" + (parts[3] === "tv" ? "tv" : "movie") + "/" + doubanId, { headers: HM, timeout: 6000 }).catch(() => null)
        : Promise.resolve(null);
      const foundP = this.gatherSources(title);
      const metaR = await Promise.all([metaP, foundP]);
      const meta = metaR[0];
      const found = metaR[1];

      if (!found.length) {
        throw new Error("全网未找到「" + title + "」，可回到搜索页换个关键词或去站点列表切到影视源");
      }

      const froms = [];
      const urls = [];
      for (const f of found) {
        froms.push(f.name);
        urls.push(f.line);
      }
      const first = found[0].item;
      const rating = meta && meta.rating && meta.rating.value ? ("豆瓣 " + meta.rating.value) : "";
      const intro = (meta && (meta.intro || meta.summary)) || first.vod_content || "";
      const item = {
        vod_id: id,
        vod_name: (meta && meta.title) || title,
        vod_pic: pic((meta && (meta.cover_url || meta.pic && (meta.pic.large || meta.pic.normal))) || first.vod_pic || ""),
        vod_year: (meta && meta.year) || first.vod_year || "",
        vod_area: (first.vod_area || ""),
        vod_actor: (first.vod_actor || ""),
        vod_director: (first.vod_director || (meta && (meta.directors || []).map(d => d.name).join(" / ")) || ""),
        vod_content: (rating ? rating + " · " : "") + "共 " + found.length + " 个源可播\n" + String(intro).slice(0, 500),
        vod_remarks: rating || first.vod_remarks || "",
        vod_play_from: froms.join("$$$"),
        vod_play_url: urls.join("$$$")
      };
      this.detailCache[id] = { at: Date.now(), item: item };
      out.push(item);
    }
    return { list: out };
  }

  async playerContent(flag, id, vipFlags) {
    const url = String(id || "");
    if (!/^https?:\/\//i.test(url)) throw new Error("播放地址无效");
    return {
      parse: 0,
      url,
      header: { "User-Agent": UA }
    };
  }
}
