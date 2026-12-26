(function () {
  'use strict';

  var ROUND_SCHEDULE = {
    1: { label: '第 1 轮', time: '08:05 - 11:55' },
    2: { label: '第 2 轮', time: '12:05 - 15:55' },
    3: { label: '第 3 轮', time: '16:05 - 19:55' },
    4: { label: '第 4 轮', time: '20:05 - 23:55' }
  };

  var state = {
    pokemon: [],
    fruits: [],
    raw: null,
    rank: 'all',
    shinyOnly: false,
    pokemonQuery: '',
    fruitQuery: ''
  };

  function $(selector, root) {
    return (root || document).querySelector(selector);
  }

  function $$(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatBeijing(value) {
    if (!value) return '-';
    var date = new Date(value);
    if (isNaN(date.getTime())) return String(value);
    var parts = new Intl.DateTimeFormat('zh-CN', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    }).formatToParts(date);
    var map = {};
    parts.forEach(function (part) {
      map[part.type] = part.value;
    });
    return map.year + '-' + map.month + '-' + map.day + ' ' + map.hour + ':' + map.minute;
  }

  function imageMarkup(url, placeholderText, className) {
    if (!url) {
      return '<div class="img-placeholder"><span>' + escapeHtml(placeholderText || '暂无图片') + '</span></div>';
    }
    return (
      '<img class="data-img ' + (className || '') + '" loading="lazy" decoding="async"' +
      ' src="' + escapeHtml(url) + '" alt="' + escapeHtml(placeholderText || '') + '"' +
      ' data-fallback="' + escapeHtml(placeholderText || '?') + '">'
    );
  }

  function bindImageFallbacks(root) {
    $$('img.data-img', root).forEach(function (img) {
      function fail() {
        var placeholder = document.createElement('div');
        placeholder.className = 'img-placeholder';
        placeholder.innerHTML = '<span>' + escapeHtml(img.getAttribute('data-fallback') || '?') + '</span>';
        if (img.parentNode) img.parentNode.replaceChild(placeholder, img);
      }
      if (img.complete && img.naturalWidth === 0) {
        fail();
      } else {
        img.addEventListener('error', fail, { once: true });
      }
    });
  }

  function getFilteredPokemon() {
    var query = state.pokemonQuery.trim().toLowerCase();
    return state.pokemon.filter(function (item) {
      if (state.rank !== 'all' && String(item.rank) !== state.rank) return false;
      if (state.shinyOnly && !item.is_shiny) return false;
      if (!query) return true;
      return [item.name, item.id, item.image_id, item.handbook_id].some(function (field) {
        return String(field == null ? '' : field).toLowerCase().indexOf(query) !== -1;
      });
    });
  }

  function renderPokemon() {
    var grid = $('#pokemonGrid');
    var info = $('#pokemonInfo');
    if (!grid) return;

    var list = getFilteredPokemon();
    info.textContent = state.pokemon.length
      ? '共 ' + state.pokemon.length + ' 只精灵，当前显示 ' + list.length + ' 只'
      : '暂无精灵数据';

    if (!list.length) {
      grid.innerHTML = '<div class="empty-state">没有找到符合条件的精灵</div>';
      return;
    }

    grid.innerHTML = list.map(function (item) {
      var rank = Number(item.rank) || 0;
      var rankClass = rank >= 1 && rank <= 4 ? 'rank-' + rank : '';
      return (
        '<article class="card pokemon-card">' +
          '<div class="card-media">' +
            imageMarkup(item.image_url, item.name, '') +
            '<span class="id-tag">NO.' + escapeHtml(item.id) + '</span>' +
            (item.is_shiny ? '<span class="shiny-tag">异色</span>' : '') +
          '</div>' +
          '<div class="card-body">' +
            '<h3 class="card-title" title="' + escapeHtml(item.name) + '">' + escapeHtml(item.name) + '</h3>' +
            '<div class="card-meta">' +
              (rank ? '<span class="pill ' + rankClass + '">' + rank + ' 阶</span>' : '') +
            '</div>' +
          '</div>' +
        '</article>'
      );
    }).join('');

    bindImageFallbacks(grid);
  }

  function renderFruits() {
    var grid = $('#fruitsGrid');
    var info = $('#fruitsInfo');
    if (!grid) return;

    var query = state.fruitQuery.trim().toLowerCase();
    var list = state.fruits.filter(function (item) {
      return !query || String(item.name || '').toLowerCase().indexOf(query) !== -1;
    });

    info.textContent = state.fruits.length
      ? '共 ' + state.fruits.length + ' 种果实，当前显示 ' + list.length + ' 种'
      : '暂无果实数据';

    if (!list.length) {
      grid.innerHTML = '<div class="empty-state">没有找到符合条件的果实</div>';
      return;
    }

    grid.innerHTML = list.map(function (item) {
      return (
        '<article class="card fruit-card">' +
          '<div class="card-media fruit-media">' +
            imageMarkup(item.image_url, '暂无图片', '') +
          '</div>' +
          '<div class="card-body">' +
            '<h3 class="card-title" title="' + escapeHtml(item.name) + '">' + escapeHtml(item.name) + '</h3>' +
          '</div>' +
        '</article>'
      );
    }).join('');

    bindImageFallbacks(grid);
  }

  function roundOfItem(item) {
    var time = String(item.start_time_str || '');
    var hour = parseInt(time.slice(11, 13), 10);
    if (hour === 8) return 1;
    if (hour === 12) return 2;
    if (hour === 16) return 3;
    if (hour === 20) return 4;
    if (Array.isArray(item.rounds) && item.rounds.length) {
      var first = Number(item.rounds[0]);
      if (first >= 1 && first <= 4) return first;
    }
    return 1;
  }

  function itemCard(item) {
    var rounds = Array.isArray(item.rounds) ? item.rounds : [];
    var roundPills = rounds.map(function (round) {
      return '<span class="round-pill">第 ' + escapeHtml(round) + ' 轮</span>';
    }).join('');
    return (
      '<article class="card item-card">' +
        '<div class="card-media item-media">' +
          imageMarkup(item.image, String(item.name || '?').slice(0, 1), '') +
        '</div>' +
        '<div class="card-body">' +
          '<div class="item-head">' +
            '<h4>' + escapeHtml(item.name) + '</h4>' +
            '<span class="item-price">' + escapeHtml(item.price) + '</span>' +
          '</div>' +
          (item.category ? '<p class="item-cat">' + escapeHtml(item.category) + '</p>' : '') +
          (item.description ? '<p class="item-desc">' + escapeHtml(item.description) + '</p>' : '') +
          '<div class="item-foot">' +
            (item.limit ? '<span>限购 ' + escapeHtml(item.limit) + '</span>' : '') +
            roundPills +
          '</div>' +
        '</div>' +
      '</article>'
    );
  }

  function renderMerchant() {
    var root = $('#merchantContent');
    if (!root) return;

    var raw = state.raw;
    if (!raw) {
      root.innerHTML = '<div class="empty-state">暂无远行商人数据</div>';
      return;
    }

    var isOpen = raw.status === 'open';
    var currentRound = Number(raw.round) || 0;
    var currentItems = Array.isArray(raw.current_items) ? raw.current_items : [];
    var startedTime = raw.startedAtBeijing ? raw.startedAtBeijing.slice(11, 16) : '';
    var refreshTime = raw.nextRefreshBeijing ? raw.nextRefreshBeijing.slice(11, 16) : '';
    var nextTime = isOpen
      ? (raw.nextRefreshBeijing || '-')
      : (raw.nextActiveBeijing || raw.nextRefreshBeijing || '-');

    var html = [];

    html.push(
      '<div class="merchant-hero ' + (isOpen ? 'is-open' : 'is-closed') + '">' +
        '<div class="hero-main">' +
          '<span class="status-dot" aria-hidden="true"></span>' +
          '<div>' +
            '<p class="hero-label">远行商人</p>' +
            '<h2>' + (isOpen ? '正在营业' : '休息中') + '</h2>' +
          '</div>' +
        '</div>' +
        '<div class="hero-stats">' +
          '<div class="stat"><span class="stat-label">当前轮次</span><span class="stat-value">' +
            (isOpen && currentRound ? '第 ' + currentRound + ' 轮' : '-') +
          '</span></div>' +
          '<div class="stat"><span class="stat-label">本轮时间</span><span class="stat-value">' +
            (isOpen && startedTime ? escapeHtml(startedTime + ' - ' + refreshTime) : '-') +
          '</span></div>' +
          '<div class="stat"><span class="stat-label">' + (isOpen ? '下次刷新' : '下次开启') + '</span><span class="stat-value">' +
            escapeHtml(String(nextTime).slice(0, 16)) +
          '</span></div>' +
        '</div>' +
      '</div>'
    );

    if (raw.stale) {
      html.push('<div class="notice">当前数据可能不是最新，请稍后再试。</div>');
    }
    if (raw.lastFetchError) {
      html.push('<div class="notice">上次抓取错误：' + escapeHtml(raw.lastFetchError) + '</div>');
    }

    html.push(
      '<div class="merchant-meta">' +
        (raw.merchantPosition ? '<span>商人位置：<strong>' + escapeHtml(raw.merchantPosition) + '</strong></span>' : '') +
        '<span>数据更新：<strong>' + escapeHtml(formatBeijing(raw.fetchedAt)) + '</strong></span>' +
        '<span>数据时区：<strong>' + escapeHtml(raw.timezone || 'Asia/Shanghai') + '</strong></span>' +
      '</div>'
    );

    html.push(
      '<section class="merchant-section">' +
        '<h3 class="section-title">本轮在售 <span class="count-badge">' + currentItems.length + '</span></h3>' +
        (currentItems.length
          ? '<div class="item-grid">' + currentItems.map(itemCard).join('') + '</div>'
          : '<div class="empty-state">' + (isOpen ? '本轮暂无在售物品' : '商人休息中，当前无在售物品') + '</div>') +
      '</section>'
    );

    var groups = { 1: [], 2: [], 3: [], 4: [] };
    (Array.isArray(raw.items) ? raw.items : []).forEach(function (item) {
      var round = roundOfItem(item);
      groups[round].push(item);
    });

    var roundsHtml = [1, 2, 3, 4].map(function (round) {
      var list = groups[round];
      var first = list[0];
      var timeRange = first && first.start_time_str && first.end_time_str
        ? first.start_time_str.slice(11, 16) + ' - ' + first.end_time_str.slice(11, 16)
        : ROUND_SCHEDULE[round].time;
      var isCurrent = isOpen && round === currentRound;
      return (
        '<details class="round-block' + (isCurrent ? ' current' : '') + '"' + (isCurrent ? ' open' : '') + '>' +
          '<summary>' +
            '<span>' + ROUND_SCHEDULE[round].label + '</span>' +
            '<span class="round-time">' + escapeHtml(timeRange) + '</span>' +
            '<span class="round-count">' + list.length + ' 件</span>' +
          '</summary>' +
          '<div class="round-items">' +
            (list.length
              ? list.map(itemCard).join('')
              : '<div class="empty-state small">本轮暂无物品</div>') +
          '</div>' +
        '</details>'
      );
    }).join('');

    html.push(
      '<section class="merchant-section">' +
        '<h3 class="section-title">各轮次物品</h3>' +
        roundsHtml +
      '</section>'
    );

    root.innerHTML = html.join('');
    bindImageFallbacks(root);
  }

  function setTab(tab) {
    if (['pokemon', 'fruits', 'merchant'].indexOf(tab) === -1) tab = 'pokemon';

    $$('.tab').forEach(function (button) {
      button.classList.toggle('active', button.getAttribute('data-tab') === tab);
    });
    $$('.panel').forEach(function (panel) {
      panel.classList.toggle('active', panel.getAttribute('data-panel') === tab);
    });

    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', '#' + tab);
    }
  }

  function bindEvents() {
    $('#tabs').addEventListener('click', function (event) {
      var button = event.target.closest('.tab');
      if (button) setTab(button.getAttribute('data-tab'));
    });

    $('#pokemonSearch').addEventListener('input', function (event) {
      state.pokemonQuery = event.target.value;
      renderPokemon();
    });

    $('#rankFilters').addEventListener('click', function (event) {
      var button = event.target.closest('.chip');
      if (!button) return;
      $$('.chip', event.currentTarget).forEach(function (chip) {
        chip.classList.toggle('active', chip === button);
      });
      state.rank = button.getAttribute('data-rank');
      renderPokemon();
    });

    $('#shinyOnly').addEventListener('change', function (event) {
      state.shinyOnly = event.target.checked;
      renderPokemon();
    });

    $('#fruitSearch').addEventListener('input', function (event) {
      state.fruitQuery = event.target.value;
      renderFruits();
    });
  }

  function loadJson(url) {
    return fetch(url, { cache: 'no-store' }).then(function (response) {
      if (!response.ok) throw new Error(url + ' 返回 HTTP ' + response.status);
      return response.json();
    });
  }

  function init() {
    bindEvents();

    Promise.all([
      loadJson('./pokemon.json').then(function (data) { state.pokemon = data; }, function (error) { return error; }),
      loadJson('./fruits.json').then(function (data) { state.fruits = data; }, function (error) { return error; }),
      loadJson('./raw.json').then(function (data) { state.raw = data; }, function (error) { return error; })
    ]).then(function (results) {
      var errors = results.filter(function (result) {
        return result instanceof Error;
      });

      var errorBanner = $('#globalError');
      if (errors.length) {
        errorBanner.hidden = false;
        errorBanner.textContent = '部分数据加载失败：' + errors.map(function (error) {
          return error.message;
        }).join('；');
      }

      if (Array.isArray(state.pokemon)) {
        $('#pokemonCount').textContent = state.pokemon.length;
      } else {
        state.pokemon = [];
        $('#pokemonCount').textContent = '-';
      }

      if (Array.isArray(state.fruits)) {
        $('#fruitsCount').textContent = state.fruits.length;
      } else {
        state.fruits = [];
        $('#fruitsCount').textContent = '-';
      }

      var merchantBadge = $('#merchantBadge');
      if (state.raw && typeof state.raw === 'object') {
        var isOpen = state.raw.status === 'open';
        merchantBadge.textContent = isOpen ? '营业中' : '休息中';
        merchantBadge.classList.add(isOpen ? 'open' : 'closed');
        $('#dataUpdated').textContent = '商人数据更新于 ' + formatBeijing(state.raw.fetchedAt) + '（北京时间）';
      } else {
        state.raw = null;
        merchantBadge.textContent = '-';
      }

      renderPokemon();
      renderFruits();
      renderMerchant();
      setTab((window.location.hash || '').replace('#', '') || 'pokemon');
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
