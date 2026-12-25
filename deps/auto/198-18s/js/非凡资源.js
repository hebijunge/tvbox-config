// 非凡资源 drpy 规则（给 TVBox 用，走 drpy2.min.js，不用 jar）
// 接口：ffzy5.tv/api.php/provide/vod（2026-12-07 实测通，共 99469 条；https 也通）
// 写法照抄量子资源.js：同款 JSON 采集站，同样有两条播放线。
// 去广告：非凡有两条线，feifan 是 share 播放页（含广告）、ffm3u8 是直连 m3u8，
// 默认播第一条，所以在二级里把直连 m3u8 排到前面，share 播放页放后面当备用。
// 注意：视频 CDN（vip.ffzy-play5.com）从本机出口返回 403（地域限制），
// m3u8 里是否还有贴片分片没法在本机验证，需在电视上确认；和量子当时一样。
var rule = {
    title: '非凡资源',
    host: 'https://ffzy5.tv',
    homeUrl: '/api.php/provide/vod?ac=detail',
    searchUrl: '/api.php/provide/vod?ac=detail&wd=**&pg=fypage',
    detailUrl: '/api.php/provide/vod?ac=detail&ids=fyid', //非必填,二级详情拼接链接
    searchable: 2,
    quickSearch: 0,
    filterable: 1,
    play_parse: false,
    lazy: '',
    multi: 1,
    timeout: 5000,
    limit: 6,
    url: '/api.php/provide/vod?ac=detail&t=fyclass&pg=fypage&f=',
    class_name: '电影片&连续剧&综艺片&动漫片&动作片&喜剧片&爱情片&科幻片&恐怖片&剧情片&战争片&国产剧&香港剧&韩国剧&欧美剧&记录片&台湾剧&日本剧&海外剧&泰国剧&大陆综艺&港台综艺&日韩综艺&欧美综艺&国产动漫&日韩动漫&欧美动漫&港台动漫&海外动漫&短剧',
    class_url: '1&2&3&4&6&7&8&9&10&11&12&13&14&15&16&20&21&22&23&24&25&26&27&28&29&30&31&32&33&36',
    推荐: `js: let d=[]; var cate_exclude='34'.split(','); let html=request(input); let list=JSON.parse(html).list||[]; list.forEach(function(it){ if(cate_exclude.indexOf(String(it.type_id))===-1){ d.push({title:it.vod_name,img:it.vod_pic,desc:it.vod_remarks,url:it.vod_id}); } }); setResult(d);`,
    // 一级: 'json:list;vod_name;vod_pic;vod_remarks;vod_id',
    一级: `js:
        function getParam(url,name) {
            var reg = new RegExp("(^|&)" + name + "=([^&]*)(&|$)", "i");
            var r = url.split('?')[1].match(reg); //获取url中"?"符后的字符串并正则匹配
            var context = "";
            if (r != null)
                context = decodeURIComponent(r[2]);
            reg = null;
            r = null;
            return context == null || context == "" || context == "undefined" ? "" : context;
        }
        let d = [];
        // 电视端删伦理片34
        var cate_exclude = '34'.split(','); // 电视端删擦边/伦理分类（用户2026-12-25）
        let type_id = getParam(input,'t');
        if(cate_exclude.indexOf(String(type_id)) === -1){
            let html = request(input);
            let list = JSON.parse(html).list;
            list.forEach(function (it){
                if(cate_exclude.indexOf(String(it.type_id)) === -1){
                    d.push({
                        title:it.vod_name,
                        img:it.vod_pic,
                        desc:it.vod_remarks,
                        url:it.vod_id
                    });
                }
            });
        }
        setResult(d);
        // log(input);
    `,
    /**
     * 资源采集站，二级链接解析
     */
    // 二级: `json:list;vod_name;vod_pic;vod_remarks;vod_id`,
    二级: `js:
        let html = request(input);
        let list = JSON.parse(html).list;
        if(list.length===1){
           VOD = list[0];
            VOD.vod_blurb = (VOD.vod_blurb || '').replace(/　/g, '').replace(/<[^>]*>/g, '');
            VOD.vod_content = (VOD.vod_content || '').replace(/　/g, '').replace(/<[^>]*>/g, '');
            // 去广告：非凡资源有两条播放线路，feifan 是 share 播放页（含广告）、ffm3u8 是直连 m3u8。
            // 默认播第一条，所以把直连 m3u8 排到前面，share 播放页放后面当备用，默认播放不再经过广告页。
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
    /**
     * 搜索解析 过滤部分资源
     */
    // 搜索: 'json:list;vod_name;vod_pic;vod_remarks;vod_id',
    搜索: `js:
        let d = [];
        // 电视端删伦理片34
        var cate_exclude = '34'.split(','); // 电视端删擦边/伦理分类（用户2026-12-25）
        let html = request(input);
        let list = JSON.parse(html).list;
        list.forEach(function (it){
            if(cate_exclude.indexOf(String(it.type_id)) === -1){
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
