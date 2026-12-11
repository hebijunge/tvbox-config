// 央视网[官] —— CCTV 点播 / 搜索（drpy 规则）
// 数据链路（2026-12-06 实测通过）：
//   列表/搜索：https://search.cctv.com/ifsearch.php?page=1&qtext=新闻联播&type=video
//     → 200，JSON {total:141499, list:[{id,title,channel,urllink,imglink,durations,playtime}]}
//   播放：https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do?pid=<32位guid>
//     → 200，{ack:"yes", hls_url:"https://hls.cntv.cdn20.com/.../main.m3u8?maxbr=2048", video:{chapters:[mp4 450/850/1200/2000]}}
//   guid 取自搜索结果 imglink 里的 32 位 hex（形如 .../8351e16c...-180.jpg）；取不到时回退到抓视频页 HTML 里的 guid = "..."
// 注意：旧 xyq/json/cctv.json 只有 {"errcode":"1001","msg":"url error"}（那是调错了的 api.cntv.cn 返回），
// 本规则改走 search.cctv.com + vdn.apps.cntv.cn，不再用 api.cntv.cn/video/videolistById。
// 直播台（CCTV-1…17 等）不在此源里，已在 live.txt / webview.m3u 台单里。
var rule = {
    title: '央视网[官]',
    host: 'https://www.cctv.com',
    homeUrl: '',
    searchUrl: 'https://search.cctv.com/ifsearch.php?page=fypage&qtext=**&type=video',
    url: 'https://search.cctv.com/ifsearch.php?page=fypage&qtext=fyclass&type=video',
    searchable: 2,
    quickSearch: 0,
    filterable: 0,
    multi: 1,
    timeout: 8000,
    class_name: '新闻联播&焦点访谈&今日说法&等着我&开讲啦&综艺&纪录片&体育&军事&农业&少儿&戏曲&美食',
    class_url: '%E6%96%B0%E9%97%BB%E8%81%94%E6%92%AD&%E7%84%A6%E7%82%B9%E8%AE%BF%E8%B0%88&%E4%BB%8A%E6%97%A5%E8%AF%B4%E6%B3%95&%E7%AD%89%E7%9D%80%E6%88%91&%E5%BC%80%E8%AE%B2%E5%95%A6&%E7%BB%BC%E8%89%BA&%E7%BA%AA%E5%BD%95%E7%89%87&%E4%BD%93%E8%82%B2&%E5%86%9B%E4%BA%8B&%E5%86%9C%E4%B8%9A&%E5%B0%91%E5%84%BF&%E6%88%8F%E6%9B%B2&%E7%BE%8E%E9%A3%9F',
    limit: 20,
    play_parse: false,
    lazy: '',
    一级: `js:
        let d = [];
        let html = request(input);
        let list = JSON.parse(html).list || [];
        list.forEach(function(it){
            let m = (it.imglink || '').match(/([a-f0-9]{32})/);
            d.push({
                title: it.title,
                img: it.imglink,
                desc: (it.channel || '') + ' ' + (it.durations ? it.durations + '秒' : ''),
                url: m ? m[1] : it.urllink
            });
        });
        setResult(d);
    `,
    二级: `js:
        let guid = input;
        if (!/^[a-f0-9]{32}$/.test(guid)) {
            let html = request(input);
            let m = html.match(/guid = "([a-f0-9]{32})"/);
            guid = m ? m[1] : '';
        }
        let j = JSON.parse(request('https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do?pid=' + guid));
        VOD = {
            vod_name: j.title || '',
            vod_pic: j.image || '',
            vod_content: (j.column || '') + ' ' + (j.play_channel || ''),
            vod_play_from: '央视网',
            vod_play_url: '正片$' + (j.hls_url || '')
        };
    `,
    搜索: `js:
        let d = [];
        let html = request(input);
        let list = JSON.parse(html).list || [];
        list.forEach(function(it){
            let m = (it.imglink || '').match(/([a-f0-9]{32})/);
            d.push({
                title: it.title,
                img: it.imglink,
                desc: (it.channel || '') + ' ' + (it.durations ? it.durations + '秒' : ''),
                url: m ? m[1] : it.urllink
            });
        });
        setResult(d);
    `
};
