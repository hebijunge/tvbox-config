// IPTV live spider (cleaned): no promo names, no promo poster.
var SOURCES = [
  {
    name: 'TV直播',
    url: 'https://gh-proxy.org/https://raw.githubusercontent.com/pyapk/1/refs/heads/main/zby'
  },
  {
    name: '易发TV直播',
    url: 'https://gh-proxy.org/https://raw.githubusercontent.com/fafa002/yf2025/refs/heads/main/yiyifafa.txt'
  }
];

var cache = {};

function isPromo(text) {
  return /👖|裤佬|stymei|jsnzkpg|TG频道|官网地址/i.test(text || '');
}

function cleanName(text) {
  return (text || '').replace(/👖/g, '').replace(/裤佬/g, '').trim();
}

function loadSource(index) {
  if (cache[index]) return cache[index];
  var groups = [];
  try {
    var response = req(SOURCES[index].url, { method: 'GET', headers: {} });
    var content = typeof response === 'string' ? response : (response && response.content) || '';
    content = content.trim();
    // Upstream proxy sometimes returns an HTML landing page instead of the
    // playlist; never parse that as channels.
    if (!content || content.indexOf('<') === 0 || content.indexOf('MIRROR_PRE') >= 0) {
      cache[index] = groups;
      return groups;
    }
    var current = null;
    var lines = content.split(/\r?\n/);
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line) continue;
      if (line.indexOf('#genre#') > 0) {
        var groupName = cleanName(line.split(',')[0]);
        if (!groupName || isPromo(groupName)) {
          current = 'skip';
          continue;
        }
        current = { name: groupName, channels: [] };
        groups.push(current);
        continue;
      }
      var comma = line.indexOf(',');
      if (comma <= 0) continue;
      var channelName = cleanName(line.substring(0, comma));
      var channelUrl = line.substring(comma + 1).trim();
      if (!channelName || isPromo(channelName)) continue;
      if (!/^https?:\/\//i.test(channelUrl)) continue;
      if (current === 'skip') continue;
      if (!current) {
        current = { name: SOURCES[index].name, channels: [] };
        groups.push(current);
      }
      current.channels.push(channelName + '$' + channelUrl);
    }
    groups = groups.filter(function (g) { return g.channels.length > 0; });
  } catch (e) {
    groups = [];
  }
  cache[index] = groups;
  return groups;
}

function toVod(sourceIndex, groupIndex, group) {
  return {
    vod_id: sourceIndex + '$$$' + groupIndex,
    vod_name: group.name,
    vod_pic: '',
    vod_remarks: '',
    type_name: '',
    vod_year: '',
    vod_area: '',
    vod_actor: '',
    vod_director: '',
    vod_content: '',
    vod_play_from: SOURCES[sourceIndex].name,
    vod_play_url: group.channels.join('#')
  };
}

function init(inputData) {}

function home(param) {
  var classes = SOURCES.map(function (s, i) {
    return { type_id: String(i), type_name: s.name };
  });
  return JSON.stringify({ class: classes, filters: null });
}

function homeVod(param) {
  var groups = loadSource(0);
  var list = groups.map(function (g, i) { return toVod(0, i, g); });
  return JSON.stringify({ list: list });
}

function category(categoryId, page, filter, extend) {
  var index = parseInt(categoryId, 10) || 0;
  if (page && page != 1) return JSON.stringify({ list: [] });
  var groups = loadSource(index);
  var list = groups.map(function (g, i) { return toVod(index, i, g); });
  return JSON.stringify({ list: list });
}

function detail(detailId) {
  var parts = String(detailId).split('$$$');
  var index = parseInt(parts[0], 10) || 0;
  var groupIndex = parseInt(parts[1], 10) || 0;
  var groups = loadSource(index);
  if (!groups[groupIndex]) return JSON.stringify({ list: [] });
  return JSON.stringify({ list: [toVod(index, groupIndex, groups[groupIndex])] });
}

function play(playId, playUrl, param) {
  return JSON.stringify({ parse: 0, url: playUrl, header: {}, js: '', extra: {} });
}

function search(keyword, param) {
  return JSON.stringify({ list: [] });
}

__JS_SPIDER__ = {
  init: init,
  home: home,
  homeVod: homeVod,
  category: category,
  detail: detail,
  play: play,
  search: search
};
