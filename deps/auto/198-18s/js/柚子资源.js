// 柚子资源 drpy 规则（2026-12-25 由 type0 采集站转 drpy）
// 转 drpy 原因：type0 的 categories 白名单 TVBox 认、168影视导入时丢弃并现拉上游全部62类，
// 擦边剧118/倫理片61/福利19 就露出来。drpy class_name 写死59类（62-3），
// 推荐/一级/搜索再按 tid 过滤 19,61,118。接口 XML：api.yzzy-api.com/inc/api.php
var rule = {
    title: '柚子资源',
    host: 'https://api.yzzy-api.com',
    homeUrl: '/inc/api.php?ac=list',
    searchUrl: '/inc/api.php?ac=list&wd=**&pg=fypage',
    detailUrl: '/inc/api.php?ac=videolist&ids=fyid',
    searchable: 2,
    quickSearch: 1,
    filterable: 0,
    play_parse: false,
    lazy: '',
    timeout: 8000,
    limit: 6,
    url: '/inc/api.php?ac=videolist&t=fyclass&pg=fypage',
    class_name: '电影&连续剧&综艺&动漫&动作片&喜剧片&爱情片&科幻片&恐怖片&剧情片&战争片&国产剧&台湾剧&韩国剧&欧美剧&香港剧&泰国剧&日本剧&记录片&动画片&海外剧&大陆综艺&港台综艺&日韩综艺&欧美综艺&国产动漫&日韩动漫&欧美动漫&港台动漫&海外动漫&搞笑&音乐&影视&汽车&短剧大全&体育&漫剧&玄幻&剧情&女性成长&权谋&豪门&奇幻&宫斗&脑洞&科幻&冒险&仙侠&喜剧&动作&悬疑&战神&刑侦&求生&商战&恐怖&武侠&爱情&AI漫剧',
    class_url: '1&2&3&4&5&6&7&8&9&10&11&12&13&14&15&16&17&18&20&41&54&62&63&64&65&66&67&68&69&70&78&79&80&81&83&94&95&96&97&98&99&100&101&102&103&104&105&106&107&108&109&110&111&112&113&114&115&116&117',
    推荐: `js:
        var cate_exclude = ['19','61','118']; // 福利/倫理片/擦边剧
        function tag(s,t){ var a=s.split('<'+t+'>')[1]; if(!a) return ''; a=a.split('</'+t+'>')[0];
            a=a.replace('<![CDATA[','').replace(']]>',''); return a.trim(); }
        function parseList(html){ var d=[]; var vs=html.split('<video>').slice(1);
            vs.forEach(function(v){ var tid=tag(v,'tid'); if(cate_exclude.indexOf(String(tid))>-1) return;
                d.push({title:tag(v,'name'),img:tag(v,'pic'),desc:tag(v,'note'),url:tag(v,'id')}); }); return d; }
 setResult(parseList(request(input)));`,
    一级: `js:
        var cate_exclude = ['19','61','118']; // 福利/倫理片/擦边剧
        function tag(s,t){ var a=s.split('<'+t+'>')[1]; if(!a) return ''; a=a.split('</'+t+'>')[0];
            a=a.replace('<![CDATA[','').replace(']]>',''); return a.trim(); }
        function parseList(html){ var d=[]; var vs=html.split('<video>').slice(1);
            vs.forEach(function(v){ var tid=tag(v,'tid'); if(cate_exclude.indexOf(String(tid))>-1) return;
                d.push({title:tag(v,'name'),img:tag(v,'pic'),desc:tag(v,'note'),url:tag(v,'id')}); }); return d; }

        var tid=parseInt((input.split('t=')[1]||''),10);
        setResult(cate_exclude.indexOf(String(tid))>-1 ? [] : parseList(request(input)));`,
    二级: `js:
        var cate_exclude = ['19','61','118']; // 福利/倫理片/擦边剧
        function tag(s,t){ var a=s.split('<'+t+'>')[1]; if(!a) return ''; a=a.split('</'+t+'>')[0];
            a=a.replace('<![CDATA[','').replace(']]>',''); return a.trim(); }
        function parseList(html){ var d=[]; var vs=html.split('<video>').slice(1);
            vs.forEach(function(v){ var tid=tag(v,'tid'); if(cate_exclude.indexOf(String(tid))>-1) return;
                d.push({title:tag(v,'name'),img:tag(v,'pic'),desc:tag(v,'note'),url:tag(v,'id')}); }); return d; }

        var html=request(input); var vs=html.split('<video>').slice(1);
        if(vs.length){ var v=vs[0]; var froms=[],urls=[];
            v.split('<dd flag="').slice(1).forEach(function(dd){
                froms.push(dd.split('"')[0]);
                urls.push((dd.split('<![CDATA[')[1]||'').split(']]>')[0]); });
            VOD={vod_id:tag(v,'id'),vod_name:tag(v,'name'),vod_pic:tag(v,'pic'),
                vod_remarks:tag(v,'note'),type_name:tag(v,'type'),vod_year:tag(v,'year'),
                vod_area:tag(v,'area'),vod_actor:tag(v,'actor'),vod_director:tag(v,'director'),
                vod_content:(tag(v,'des')||'').replace(/<[^>]*>/g,''),
                vod_play_from:froms.join('$$$'),vod_play_url:urls.join('$$$')}; }`,
    搜索: `js:
        var cate_exclude = ['19','61','118']; // 福利/倫理片/擦边剧
        function tag(s,t){ var a=s.split('<'+t+'>')[1]; if(!a) return ''; a=a.split('</'+t+'>')[0];
            a=a.replace('<![CDATA[','').replace(']]>',''); return a.trim(); }
        function parseList(html){ var d=[]; var vs=html.split('<video>').slice(1);
            vs.forEach(function(v){ var tid=tag(v,'tid'); if(cate_exclude.indexOf(String(tid))>-1) return;
                d.push({title:tag(v,'name'),img:tag(v,'pic'),desc:tag(v,'note'),url:tag(v,'id')}); }); return d; }
 setResult(parseList(request(input)));`,
}
