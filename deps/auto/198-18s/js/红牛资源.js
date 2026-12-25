// 红牛资源 drpy 规则（给 TVBox 用，走 drpy2.min.js，不用 jar）
// 接口：hongniuzy2.com/api.php/provide/vod（2026-12-09 实测通，共 119882 条）
// 全 44 分类（含空大类 电影/连续剧/综艺/动漫/短剧），台湾剧排第一，
// 电视版隐藏伦理片21/擦边短剧50：class_name不含，推荐/一级/搜索按type_id过滤（2026-12-25）。香色版保留全分类。
// 两条播放线：hnyun 是播放页、hnm3u8 是直连 m3u8，二级里把直连排前面默认播。
// 注意：分片主机 hnts.ymuuy.com:65 单连接限速，香色播放器串行拉片会卡，
// TVBox 播放器预缓冲更强，故上电视；画面内烧录的赞助广告字去不掉。
var rule = {
    title: '红牛资源',
    host: 'https://www.hongniuzy2.com',
    homeUrl: '/api.php/provide/vod?ac=detail',
    searchUrl: '/api.php/provide/vod?ac=detail&wd=**&pg=fypage',
    detailUrl: '/api.php/provide/vod?ac=detail&ids=fyid',
    searchable: 2,
    quickSearch: 0,
    filterable: 1,
    play_parse: false,
    lazy: '',
    multi: 1,
    timeout: 8000,
    limit: 6,
    url: '/api.php/provide/vod?ac=detail&t=fyclass&pg=fypage&f=',
    class_name: '台湾剧&电影&连续剧&综艺&动漫&短剧&动作片&喜剧片&爱情片&科幻片&恐怖片&剧情片&战争片&国产剧&港澳剧&日剧&欧美剧&泰剧&韩剧&纪录片&动漫电影&体育赛事&预告片&足球&篮球&台球&其他赛事&中国动漫&日本动漫&欧美动漫&大陆综艺&日韩综艺&港台综艺&欧美综艺&古装仙侠&现代都市&穿越年代&言情总裁&重生民国&反转爽剧&脑洞悬疑&AI漫剧',
    class_url: '16&1&2&3&4&30&5&6&7&8&9&10&11&12&13&14&15&17&18&19&20&29&31&32&33&34&35&36&37&38&39&40&41&42&43&44&45&46&47&48&49&51',
    推荐: `js: let d=[]; var cate_exclude='21,50'.split(','); let html=request(input); let list=JSON.parse(html).list||[]; list.forEach(function(it){ if(cate_exclude.indexOf(String(it.type_id))===-1){ d.push({title:it.vod_name,img:it.vod_pic,desc:it.vod_remarks,url:it.vod_id}); } }); setResult(d);`,
    一级: `js:
        let d = [];
        let html = request(input);
        let list = JSON.parse(html).list;
        var cate_exclude='21,50'.split(',');
        list.forEach(function (it){
            if(cate_exclude.indexOf(String(it.type_id))===-1){
            d.push({
                title:it.vod_name,
                img:it.vod_pic,
                desc:it.vod_remarks,
                url:it.vod_id
            });
            }
        });
        setResult(d);
    `,
    二级: `js:
        let html = request(input);
        let list = JSON.parse(html).list;
        if(list.length===1){
           VOD = list[0];
            VOD.vod_blurb = (VOD.vod_blurb || '').replace(/　/g, '').replace(/<[^>]*>/g, '');
            VOD.vod_content = (VOD.vod_content || '').replace(/　/g, '').replace(/<[^>]*>/g, '');
            // 直连 m3u8（hnm3u8）排前面默认播，播放页（hnyun）放后面当备用。
            try {
                var from = (VOD.vod_play_from || '').split('$$$');
                var urls = (VOD.vod_play_url || '').split('$$$');
                var pairs = [];
                for (var i = 0; i < urls.length; i++) {
                    pairs.push({ from: from[i] || '', url: urls[i] || '' });
                }
                pairs.sort(function (a, b) {
                    var sa = (a.url.indexOf('.m3u8') > -1) ? 0 : 1;
                    var sb = (b.url.indexOf('.m3u8') > -1) ? 0 : 1;
                    return sa - sb;
                });
                VOD.vod_play_from = pairs.map(function (p) { return p.from; }).join('$$$');
                VOD.vod_play_url = pairs.map(function (p) { return p.url; }).join('$$$');
            } catch (e) {}
        }
    `,
    搜索: `js:
        let d = [];
        let html = request(input);
        let list = JSON.parse(html).list;
        var cate_exclude='21,50'.split(',');
        list.forEach(function (it){
            if(cate_exclude.indexOf(String(it.type_id))===-1){
            d.push({
                title:it.vod_name,
                img:it.vod_pic,
                desc:it.vod_remarks,
                url:it.vod_id
            });
            }
        });
        setResult(d);
    `,
}
