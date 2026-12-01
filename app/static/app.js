/* =========================================================
   Jarvis — Frontend uygulama katmanı
   API sözleşmesi: http://127.0.0.1:8000
   ========================================================= */

(function () {
  'use strict';

  var API_BASE = 'http://127.0.0.1:8000';

  // ---------------- DOM kısayolları ----------------
  var $ = function (id) { return document.getElementById(id); };

  var el = {
    root: document.documentElement,
    stageMode: $('stage-mode'),
    stageHint: $('stage-hint'),
    modeBadge: $('mode-badge'),
    modeLabel: $('mode-label'),
    metaModel: $('meta-model'),
    metaCtx: $('meta-ctx'),
    metaTps: $('meta-tps'),
    metaUptime: $('meta-uptime'),
    metaConn: $('meta-conn'),
    connPill: $('conn-pill'),
    btnMic: $('btn-mic'),
    btnMic2: $('btn-mic-2'),
    btnVoice: $('btn-voice'),
    btnMemory: $('btn-memory'),
    btnHistory: $('btn-history'),
    btnClearLog: $('btn-clear-log'),
    chatLog: $('chat-log'),
    chatError: $('chat-error'),
    thinkingRow: $('thinking-row'),
    composer: $('composer'),
    input: $('chat-input'),
    btnSend: $('btn-send'),
    memoryDrawer: $('memory-drawer'),
    memorySearch: $('memory-search'),
    memoryList: $('memory-list'),
    btnMemoryClear: $('btn-memory-clear'),
    btnMemoryClose: $('btn-memory-close'),
    historyDrawer: $('history-drawer'),
    historyList: $('history-list'),
    btnHistoryClose: $('btn-history-close'),
    btnFiles: $('btn-files'),
    btnOrb: $('btn-orb'),
    btnMode: $('btn-mode'),
    filesDrawer: $('files-drawer'),
    filesRoots: $('fs-roots'),
    filesPath: $('fs-path'),
    filesList: $('fs-list'),
    filesPreview: $('fs-preview'),
    btnFilesClose: $('btn-files-close'),
    btnFilesUp: $('fs-up'),
    toast: $('toast')
  };

  // ---------------- Uygulama durumu ----------------
  var state = {
    mode: 'idle',
    model: '—',
    context: 0,
    backend: '—',
    version: '—',
    busy: false,          // istek sürüyor mu
    listening: false,     // mikrofon açık mı
    voice: true,          // sesli okuma açık mı
    ttsActive: false,
    lastFocus: null       // komut onayında odak kaymasın
  };

  var orb = window.JarvisOrb || {
    setState: function () {}, setEnergy: function () {}, setSpeaking: function () {},
    pulse: function () {}, dispose: function () {}
  };

  var MODE_LABELS = {
    idle: 'Boşta',
    listening: 'Dinliyor',
    thinking: 'Düşünüyor',
    speaking: 'Konuşuyor'
  };

  // =========================================================
  // Yardımcılar
  // =========================================================
  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // Basit markdown: kod blokları ve satır içi kod
  function renderText(text) {
    var safe = escapeHtml(text);
    var parts = safe.split(/(```[\s\S]*?```)/g);
    var out = '';
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      if (p.indexOf('```') === 0) {
        var body = p.replace(/^```[a-zA-Z0-9_+-]*\n?/, '').replace(/```$/, '');
        out += '<pre><code>' + body + '</code></pre>';
      } else {
        out += p.replace(/`([^`\n]+)`/g, '<code>$1</code>');
      }
    }
    return out;
  }

  function fmtTime(ts) {
    if (!ts) return '';
    var d;
    if (typeof ts === 'number') {
      d = new Date(ts > 1e12 ? ts : ts * 1000);
    } else {
      d = new Date(ts);
      if (isNaN(d.getTime())) return '';
    }
    return d.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
  }

  function fmtDuration(s) {
    if (typeof s !== 'number' || !isFinite(s)) return '—';
    if (s < 60) return Math.round(s) + ' sn';
    var m = Math.floor(s / 60);
    var sec = Math.round(s % 60);
    if (m < 60) return m + ' dk ' + sec + ' sn';
    return Math.floor(m / 60) + ' sa ' + (m % 60) + ' dk';
  }

  function fmtCtx(n) {
    if (!n) return '—';
    if (n >= 1024 && n % 1024 === 0) return (n / 1024) + 'K';
    return String(n);
  }

  var toastTimer = 0;
  function toast(msg) {
    if (!el.toast) return;
    el.toast.textContent = msg;
    el.toast.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.toast.hidden = true; }, 3200);
  }

  function showError(msg) {
    if (!el.chatError) return;
    el.chatError.textContent = msg;
    el.chatError.hidden = false;
  }

  function clearError() {
    if (!el.chatError) return;
    el.chatError.hidden = true;
    el.chatError.textContent = '';
  }

  // =========================================================
  // API katmanı
  // =========================================================
  function apiUrl(path) { return API_BASE + path; }

  function setConn(on) {
    if (el.connPill) {
      el.connPill.textContent = on ? 'bağlı' : 'çevrimdışı';
      el.connPill.setAttribute('data-state', on ? 'on' : 'off');
    }
    if (el.metaConn) el.metaConn.textContent = on ? 'bağlı' : 'bağlantı yok';
  }

  function apiGet(path) {
    return fetch(apiUrl(path), { method: 'GET', headers: { 'Accept': 'application/json' } })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      });
  }

  function apiPost(path, body) {
    return fetch(apiUrl(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }

  // GET /api/state
  function loadState() {
    return apiGet('/api/state').then(function (s) {
      state.model = s.model || '—';
      state.context = s.context || 0;
      state.backend = s.backend || '—';
      state.version = s.version || '—';
      if (el.metaModel) el.metaModel.textContent = state.model;
      if (el.metaCtx) el.metaCtx.textContent = fmtCtx(state.context);
      if (s.mode && MODE_LABELS[s.mode]) applyMode(s.mode, false);
      setConn(true);
      return s;
    }).catch(function () {
      setConn(false);
      throw new Error('Sunucuya ulaşılamıyor');
    });
  }

  // GET /api/metrics (periyodik)
  function loadMetrics() {
    return apiGet('/api/metrics').then(function (m) {
      if (el.metaTps) el.metaTps.textContent = (m.tps != null ? m.tps.toFixed(2) : '—');
      if (el.metaUptime) el.metaUptime.textContent = fmtDuration(m.uptime_s);
      if (m.ctx_used != null && el.metaCtx) el.metaCtx.textContent = fmtCtx(m.ctx_used);
      if (m.model && el.metaModel) el.metaModel.textContent = m.model;
      if ($('meta-cpu')) $('meta-cpu').textContent = (m.cpu_pct != null ? m.cpu_pct + '%' : '—');
      if ($('meta-ram')) $('meta-ram').textContent = (m.ram_used_mb != null ? Math.round(m.ram_used_mb) + ' MB' : '—');
      if ($('meta-disk')) $('meta-disk').textContent = (m.disk_used_gb != null ? m.disk_used_gb + ' GB' : '—');
      if (m.history && m.history.length) { perfHistory = m.history; drawSpark($('spark-cpu'), perfHistory); }
      if (m.session != null) setSessionPill(m.session, null);
      setConn(true);
    }).catch(function () { setConn(false); });
  }

  // POST /api/chat — SSE akışı
  function streamChat(message, handlers) {
    return fetch(apiUrl('/api/chat'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'text/event-stream' },
      body: JSON.stringify({ message: message, mode: workerMode })
    }).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      var ctype = resp.headers.get('Content-Type') || '';
      if (ctype.indexOf('text/event-stream') === -1) {
        // Sunucu düz JSON döndürdüyse yine de işleyelim
        return resp.json().then(function (data) {
          if (data && data.type) handlers.onEvent(data);
          else if (data && data.content) handlers.onToken(data.content);
          if (handlers.onDone) handlers.onDone();
        });
      }
      if (!resp.body || !resp.body.getReader) {
        return resp.text().then(function (txt) {
          parseSse(txt, handlers);
          if (handlers.onDone) handlers.onDone();
        });
      }

      var reader = resp.body.getReader();
      var decoder = new TextDecoder('utf-8');
      var buffer = '';

      function pump() {
        return reader.read().then(function (chunk) {
          if (chunk.done) {
            if (buffer.trim()) parseSse(buffer, handlers);
            if (handlers.onDone) handlers.onDone();
            return;
          }
          buffer += decoder.decode(chunk.value, { stream: true });
          var idx;
          // SSE olayları boş satır ile ayrılır
          while ((idx = buffer.indexOf('\n\n')) !== -1) {
            var block = buffer.slice(0, idx);
            buffer = buffer.slice(idx + 2);
            parseSseBlock(block, handlers);
          }
          return pump();
        });
      }
      return pump();
    });
  }

  function parseSse(text, handlers) {
    var blocks = text.split(/\n\n/);
    for (var i = 0; i < blocks.length; i++) parseSseBlock(blocks[i], handlers);
  }

  function parseSseBlock(block, handlers) {
    var lines = block.split('\n');
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line || line.indexOf(':') === 0) continue;      // yorum satırı
      if (line.indexOf('data:') !== 0) continue;
      var payload = line.slice(5).trim();
      if (!payload || payload === '[DONE]') continue;
      var obj;
      try {
        obj = JSON.parse(payload);
      } catch (e) {
        console.warn('[Jarvis] SSE ayrıştırılamadı:', payload);
        continue;
      }
      handlers.onEvent(obj);
    }
  }

  // POST /api/approve
  function approve(id, approved) {
    return apiPost('/api/approve', { id: id, approved: !!approved });
  }

  // GET /api/pending
  function loadPending() {
    return apiGet('/api/pending').then(function (d) {
      var items = (d && d.items) || [];
      items.forEach(function (c) { renderCommandCard(c); });
      return items;
    }).catch(function () { return []; });
  }

  // GET /api/history
  function loadHistory(limit) {
    return apiGet('/api/history?limit=' + (limit || 100)).then(function (d) {
      var items = (d && d.items) || [];
      renderHistory(items.slice(-30));
      return items;
    }).catch(function () { return []; });
  }

  // GET /api/memory
  function searchMemory(q) {
    return apiGet('/api/memory?q=' + encodeURIComponent(q || '')).then(function (d) {
      var hits = (d && d.hits) || [];
      renderMemory(hits);
      return hits;
    }).catch(function (e) {
      renderMemory([]);
      showError('Bellek araması başarısız: ' + e.message);
      return [];
    });
  }

  // POST /api/memory/clear
  function clearMemory() {
    return apiPost('/api/memory/clear', {}).then(function (r) {
      toast(r && r.ok ? 'Bellek temizlendi' : 'Bellek temizlenemedi');
      renderMemory([]);
      return r;
    }).catch(function (e) {
      showError('Bellek temizlenemedi: ' + e.message);
    });
  }

  // =========================================================
  // Mod yönetimi (orb + arayüz eşleşmesi)
  // =========================================================
  function applyMode(mode, force) {
    if (!MODE_LABELS[mode]) mode = 'idle';
    if (state.mode === mode && !force) return;
    state.mode = mode;
    if (el.root) el.root.setAttribute('data-mode', mode);
    if (el.modeBadge) el.modeBadge.setAttribute('data-mode', mode);
    if (el.modeLabel) el.modeLabel.textContent = MODE_LABELS[mode];
    if (el.stageMode) el.stageMode.textContent = MODE_LABELS[mode];
    if (orb.setState) orb.setState(mode);
    updateHint();
  }

  function updateHint() {
    if (!el.stageHint) return;
    var hints = {
      idle: 'Mikrofonu açıp konuşmaya başlayabilirsiniz',
      listening: 'Dinliyorum… konuşun',
      thinking: 'Jarvis düşünüyor…',
      speaking: 'Jarvis konuşuyor'
    };
    el.stageHint.textContent = hints[state.mode] || hints.idle;
  }

  // =========================================================
  // Sohbet arayüzü
  // =========================================================
  function addMessage(role, html, stamp) {
    var wrap = document.createElement('div');
    wrap.className = 'msg ' + (role === 'user' ? 'msg-user' : 'msg-jarvis');
    var bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.innerHTML = html;
    wrap.appendChild(bubble);
    var time = document.createElement('span');
    time.className = 'stamp';
    time.textContent = stamp || fmtTime(new Date().toISOString());
    wrap.appendChild(time);
    el.chatLog.appendChild(wrap);
    scrollDown();
    return bubble;
  }

  function scrollDown() {
    if (el.chatLog) el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }

  function setBusy(b) {
    state.busy = b;
    if (el.input) el.input.disabled = b;
    if (el.btnSend) el.btnSend.disabled = b;
    if (el.thinkingRow) el.thinkingRow.hidden = !b;
  }

  // Komut onay kartı
  function renderCommandCard(cmd) {
    if (!cmd || !cmd.id) return null;
    // Aynı komut iki kez eklenmesin
    var existing = el.chatLog.querySelector('[data-cmd-id="' + cmd.id + '"]');
    if (existing) return existing;

    var card = document.createElement('div');
    card.className = 'cmd-card';
    card.setAttribute('data-cmd-id', cmd.id);
    card.setAttribute('data-risk', cmd.risk || 'safe');

    var head = document.createElement('div');
    head.className = 'cmd-head';
    var badge = document.createElement('span');
    badge.className = 'cmd-badge';
    badge.textContent = (cmd.risk || 'safe').toUpperCase();
    var title = document.createElement('span');
    title.className = 'cmd-title';
    title.textContent = 'Komut onayı';
    head.appendChild(badge);
    head.appendChild(title);

    var pre = document.createElement('pre');
    pre.className = 'cmd-text';
    pre.textContent = cmd.command || '';

    var reason = document.createElement('p');
    reason.className = 'cmd-reason';
    reason.textContent = cmd.reason || 'Açıklama yok.';

    var actions = document.createElement('div');
    actions.className = 'cmd-actions';

    var btnOk = document.createElement('button');
    btnOk.type = 'button';
    btnOk.className = 'btn btn-approve';
    btnOk.textContent = 'Onayla';
    btnOk.setAttribute('aria-label', 'Komutu onayla ve çalıştır');

    var btnNo = document.createElement('button');
    btnNo.type = 'button';
    btnNo.className = 'btn btn-reject';
    btnNo.textContent = 'Reddet';
    btnNo.setAttribute('aria-label', 'Komutu reddet');

    actions.appendChild(btnOk);
    actions.appendChild(btnNo);

    var output = document.createElement('div');
    output.className = 'cmd-output';
    output.hidden = true;

    card.appendChild(head);
    card.appendChild(pre);
    card.appendChild(reason);
    card.appendChild(actions);
    card.appendChild(output);
    el.chatLog.appendChild(card);
    scrollDown();

    function decide(approved) {
      btnOk.disabled = true;
      btnNo.disabled = true;
      actions.remove();
      output.hidden = false;
      output.textContent = approved ? 'Çalıştırılıyor…' : 'Reddediliyor…';

      approve(cmd.id, approved).then(function (res) {
        if (approved) {
          var txt = (res && res.output != null) ? res.output : '(çıktı yok)';
          var meta = [];
          if (res && res.exit_code != null) meta.push('çıkış kodu ' + res.exit_code);
          if (res && res.ms != null) meta.push(res.ms + ' ms');
          output.textContent = txt + (meta.length ? '\n\n[' + meta.join(' · ') + ']' : '');
        } else {
          output.textContent = 'Komut reddedildi.';
          var note = document.createElement('div');
          note.className = 'cmd-note no';
          note.textContent = 'Reddedildi — komut çalıştırılmadı.';
          card.appendChild(note);
        }
        scrollDown();
      }).catch(function (e) {
        output.textContent = 'İşlem başarısız: ' + e.message;
        btnOk.disabled = false;
        btnNo.disabled = false;
        actions.style.display = 'flex';
      });
    }

    btnOk.addEventListener('click', function () { decide(true); });
    btnNo.addEventListener('click', function () { decide(false); });

    return card;
  }

  // =========================================================
  // Bellek & geçmiş panelleri
  // =========================================================
  function renderMemory(hits) {
    if (!el.memoryList) return;
    el.memoryList.innerHTML = '';
    if (!hits || !hits.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Sonuç bulunamadı.';
      el.memoryList.appendChild(empty);
      return;
    }
    hits.forEach(function (h) {
      var item = document.createElement('div');
      item.className = 'memory-item';
      item.setAttribute('role', 'listitem');

      var head = document.createElement('div');
      head.className = 'item-head';
      var role = document.createElement('span');
      role.className = 'item-role';
      role.textContent = h.role || '—';
      var time = document.createElement('span');
      time.className = 'item-time';
      time.textContent = fmtTime(h.ts);
      head.appendChild(role);
      head.appendChild(time);
      if (h.score != null) {
        var score = document.createElement('span');
        score.className = 'item-score';
        score.textContent = ' ' + Number(h.score).toFixed(3);
        head.appendChild(score);
      }

      var text = document.createElement('div');
      text.className = 'item-text';
      text.textContent = h.content || '';

      item.appendChild(head);
      item.appendChild(text);
      el.memoryList.appendChild(item);
    });
  }

  function renderHistory(items) {
    if (!el.historyList) return;
    el.historyList.innerHTML = '';
    if (!items || !items.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Henüz mesaj yok.';
      el.historyList.appendChild(empty);
      return;
    }
    items.slice().reverse().forEach(function (m) {
      var item = document.createElement('div');
      item.className = 'history-item';
      item.setAttribute('role', 'listitem');

      var head = document.createElement('div');
      head.className = 'item-head';
      var role = document.createElement('span');
      role.className = 'item-role';
      role.textContent = m.role === 'user' ? 'Siz' : 'Jarvis';
      var time = document.createElement('span');
      time.className = 'item-time';
      time.textContent = fmtTime(m.ts);
      head.appendChild(role);
      head.appendChild(time);

      var text = document.createElement('div');
      text.className = 'item-text';
      text.textContent = m.content || '';

      item.appendChild(head);
      item.appendChild(text);
      el.historyList.appendChild(item);
    });
  }


  // =========================================================
  // Dosya kontrol paneli (salt okunur)
  // =========================================================
  var fsState = { path: '', parent: '', selected: null };

  function fsIconSvg(type) {
    if (type === 'dir') {
      return '<svg class="fs-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 7.2A1.7 1.7 0 0 1 5.2 5.5h3.1a1.7 1.7 0 0 1 1.3.6l1 1.2h7.2a1.7 1.7 0 0 1 1.7 1.7v7.3a1.7 1.7 0 0 1-1.7 1.7H5.2a1.7 1.7 0 0 1-1.7-1.7Z" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
    }
    return '<svg class="fs-icon file" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3.5h7l5 5v12H6Z" fill="none" stroke="currentColor" stroke-width="1.6"/><path d="M13 3.5v5h5" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
  }

  function fsFormatSize(n) {
    if (!n) return '';
    if (n < 1024) return n + ' B';
    if (n < 1048576) return (n / 1024).toFixed(1) + ' KB';
    if (n < 1073741824) return (n / 1048576).toFixed(1) + ' MB';
    return (n / 1073741824).toFixed(2) + ' GB';
  }

  function loadFsRoots() {
    if (!el.filesRoots) return;
    return apiGet('/api/fs/roots').then(function (d) {
      el.filesRoots.innerHTML = '';
      (d.items || []).forEach(function (r) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'fs-chip';
        b.textContent = r.label;
        b.title = r.path;
        b.addEventListener('click', function () { listDir(r.path); });
        el.filesRoots.appendChild(b);
      });
    }).catch(function () { /* yok sayilir */ });
  }

  function listDir(path) {
    if (!el.filesList) return Promise.resolve();
    var url = '/api/fs/list' + (path ? '?path=' + encodeURIComponent(path) : '');
    return apiGet(url).then(function (d) {
      if (!d.ok) {
        el.filesList.innerHTML = '';
        var err = document.createElement('div');
        err.className = 'empty-note';
        err.textContent = d.error || 'Klasor okunamadi.';
        el.filesList.appendChild(err);
        el.filesPath.textContent = path || '';
        fsState.path = '';
        fsState.parent = '';
        return;
      }
      fsState.path = d.path;
      fsState.parent = d.parent || '';
      el.filesPath.textContent = d.path;
      el.filesPath.title = d.path;
      el.filesList.innerHTML = '';
      if (!d.items.length) {
        var e0 = document.createElement('div');
        e0.className = 'empty-note';
        e0.textContent = 'Bu klasör boş.';
        el.filesList.appendChild(e0);
        return;
      }
      d.items.forEach(function (it) {
        var row = document.createElement('button');
        row.type = 'button';
        row.className = 'fs-row';
        row.title = it.path;
        row.innerHTML = fsIconSvg(it.type) +
          '<span class="fs-name"></span>' +
          '<span class="fs-size"></span>';
        row.querySelector('.fs-name').textContent = it.name;
        row.querySelector('.fs-size').textContent = it.type === 'dir' ? '' : fsFormatSize(it.size);
        row.addEventListener('click', function () {
          if (it.type === 'dir') {
            listDir(it.path);
          } else {
            fsState.selected = it.path;
            Array.prototype.forEach.call(el.filesList.querySelectorAll('.fs-row'), function (x) {
              x.classList.remove('active');
            });
            row.classList.add('active');
            previewFile(it.path);
          }
        });
        el.filesList.appendChild(row);
      });
    }).catch(function () {
      el.filesList.innerHTML = '';
      var err = document.createElement('div');
      err.className = 'empty-note';
      err.textContent = 'Sunucuya ulasilamadi.';
      el.filesList.appendChild(err);
    });
  }

  function previewFile(path) {
    if (!el.filesPreview) return;
    apiGet('/api/fs/read?path=' + encodeURIComponent(path)).then(function (d) {
      el.filesPreview.hidden = false;
      el.filesPreview.innerHTML = '';
      var head = document.createElement('div');
      head.className = 'fs-preview-title';
      var t = document.createElement('span');
      t.textContent = path;
      var openBtn = document.createElement('button');
      openBtn.type = 'button';
      openBtn.className = 'ghost-btn small';
      openBtn.textContent = 'Varsayilan programda ac';
      openBtn.addEventListener('click', function () {
        apiPost('/api/fs/open', { path: path }).then(function (r) {
          if (!r.ok) toast(r.error || 'Acildi.');
          else toast('Dosya aciliyor...');
        });
      });
      head.appendChild(t);
      head.appendChild(openBtn);
      el.filesPreview.appendChild(head);
      var pre = document.createElement('pre');
      pre.textContent = d.ok ? d.text : (d.error || 'Okunamadi.');
      el.filesPreview.appendChild(pre);
    }).catch(function () { /* yoksay */ });
  }

  function toggleDrawer(drawer, btn) {
    if (!drawer) return;
    var open = drawer.hidden;
    // Aynı anda tek panel açık kalsın
    if (open) {
      el.memoryDrawer.hidden = true;
      el.historyDrawer.hidden = true;
      el.filesDrawer.hidden = true;
      $('tools-drawer').hidden = true;
      el.btnMemory.setAttribute('aria-expanded', 'false');
      el.btnHistory.setAttribute('aria-expanded', 'false');
      el.btnFiles.setAttribute('aria-expanded', 'false');
      $('btn-tools').setAttribute('aria-expanded', 'false');
    }
    drawer.hidden = !open;
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      if (drawer === el.memoryDrawer) searchMemory(el.memorySearch ? el.memorySearch.value : '');
      else if (drawer === el.historyDrawer) loadHistory(100);
      else if (drawer === el.filesDrawer) { loadFsRoots(); listDir(fsState.path || ''); }
      else if (drawer === $('tools-drawer')) showToolTab(currentToolTab);
    }
  }

  // =========================================================
  // Çalışma modu: auto (varsayilan) | local | worker
  // =========================================================
  var WORK_MODES = [
    { id: 'auto', label: 'Otomatik', title: 'Mod: Otomatik — iş görevleri Gemini işçisine gider' },
    { id: 'local', label: 'Yerel', title: 'Mod: Yerel — sadece yerel model (hızlı sohbet)' },
    { id: 'worker', label: 'İşçi', title: 'Mod: İşçi — her istek Gemini işçisine gider' }
  ];
  var workerMode = 'auto';
  try { workerMode = localStorage.getItem('jarvis.mode') || 'auto'; } catch (e) { /* yoksay */ }

  function setWorkerMode(m) {
    workerMode = m;
    try { localStorage.setItem('jarvis.mode', m); } catch (e) { /* yoksay */ }
    var d = WORK_MODES.filter(function (x) { return x.id === m; })[0] || WORK_MODES[0];
    if (el.btnMode) {
      el.btnMode.textContent = d.label;
      el.btnMode.title = d.title;
      el.btnMode.setAttribute('aria-label', d.title);
      el.btnMode.setAttribute('data-mode', d.id);
    }
  }

  function cycleWorkerMode() {
    var i = 0;
    for (var k = 0; k < WORK_MODES.length; k++) { if (WORK_MODES[k].id === workerMode) i = k; }
    setWorkerMode(WORK_MODES[(i + 1) % WORK_MODES.length].id);
  }

  // =========================================================
  // Mesaj gönderme akışı
  // =========================================================
  var speechQueue = [];

  function send(text) {
    if (state.busy) return;
    var msg = (text || '').trim();
    if (!msg) return;

    clearError();
    addMessage('user', renderText(msg));
    if (el.input) {
      el.input.value = '';
      el.input.style.height = 'auto';
    }

    setBusy(true);
    applyMode('thinking');
    if (orb.pulse) orb.pulse();

    var bubble = addMessage('jarvis', '');
    var buffer = '';
    var cmdCount = 0;

    function flush() {
      bubble.innerHTML = renderText(buffer) + '<span class="caret"></span>';
      scrollDown();
    }

    streamChat(msg, {
      onEvent: function (ev) {
        if (!ev || !ev.type) return;
        switch (ev.type) {
          case 'state':
            if (ev.mode && MODE_LABELS[ev.mode]) applyMode(ev.mode);
            break;

          case 'token':
            buffer += (ev.text || '');
            flush();
            break;

          case 'worker':
            buffer += '\n\u26A1 ' + (ev.text || '') + '\n\n';
            flush();
            break;

          case 'step':
            buffer += '\n\u25B8 ' + (ev.text || '') + '\n';
            flush();
            break;

          case 'step_result':
            buffer += '   \u2192 ' + (ev.text || '') + '\n';
            flush();
            break;

          case 'command':
            cmdCount++;
            renderCommandCard(ev);
            addMessage('jarvis', renderText('Onayınızı bekleyen bir komut var: <code>' +
              escapeHtml(ev.command || '') + '</code>'));
            break;

          case 'done':
            if (ev.tps != null && el.metaTps) el.metaTps.textContent = Number(ev.tps).toFixed(2);
            break;

          case 'error':
            showError(ev.message || 'Bilinmeyen bir hata oluştu.');
            break;
        }
      },
      onDone: function () {
        bubble.innerHTML = renderText(buffer);
        if (!buffer.trim()) {
          bubble.innerHTML = '<span style="color:var(--txt-faint)">(yanıt alınamadı)</span>';
        }
        setBusy(false);
        if (cmdCount > 0) {
          applyMode('idle');
        } else if (state.voice && buffer.trim()) {
          speak(buffer);
        } else {
          applyMode('idle');
          if (orb.setEnergy) orb.setEnergy(0);
        }
        scrollDown();
      }
    }).catch(function (e) {
      bubble.innerHTML = '<span style="color:var(--blocked)">' + escapeHtml('İstek başarısız: ' + e.message) + '</span>';
      setBusy(false);
      showError('Sunucuya ulaşılamadı: ' + e.message);
      applyMode('idle');
      setConn(false);
    });
  }

  // =========================================================
  // Sesli okuma (TTS)
  // =========================================================
  var ttsVoice = null;

  function pickVoice() {
    if (!window.speechSynthesis) return null;
    var voices = window.speechSynthesis.getVoices() || [];
    var tr = voices.filter(function (v) { return (v.lang || '').toLowerCase().indexOf('tr') === 0; });
    // Türkçe yoksa sistem varsayılanını kullan
    return tr[0] || voices[0] || null;
  }

  function speak(text) {
    if (!state.voice || !window.speechSynthesis || !text) return;
    try {
      window.speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(text);
      u.lang = 'tr-TR';
      if (!ttsVoice) ttsVoice = pickVoice();
      if (ttsVoice) u.voice = ttsVoice;
      u.rate = 1.02;
      u.pitch = 1.0;

      u.onstart = function () {
        state.ttsActive = true;
        applyMode('speaking');
        if (orb.setSpeaking) orb.setSpeaking(true);
        startSpeakingPulse();
      };
      u.onboundary = function (ev) {
        // Harf sınırında enerji tazele (orb canlansın)
        if (orb.setEnergy) orb.setEnergy(0.35 + Math.random() * 0.35);
        if (ev.name === 'word' && orb.pulse) orb.pulse();
      };
      u.onend = function () {
        state.ttsActive = false;
        stopSpeakingPulse();
        if (orb.setSpeaking) orb.setSpeaking(false);
        if (orb.setEnergy) orb.setEnergy(0);
        if (state.mode === 'speaking') applyMode('idle');
      };
      u.onerror = function () {
        state.ttsActive = false;
        stopSpeakingPulse();
        if (orb.setSpeaking) orb.setSpeaking(false);
        if (orb.setEnergy) orb.setEnergy(0);
        if (state.mode === 'speaking') applyMode('idle');
      };

      window.speechSynthesis.speak(u);
    } catch (e) {
      console.warn('[Jarvis] Sesli okuma başarısız:', e);
    }
  }

  // Konuşma sırasında enerji dalgalandırması
  var speakTimer = 0;
  function startSpeakingPulse() {
    stopSpeakingPulse();
    var t0 = Date.now();
    speakTimer = setInterval(function () {
      var phase = (Date.now() - t0) / 1000;
      var v = 0.35 + 0.3 * Math.abs(Math.sin(phase * 3.4)) + 0.18 * Math.abs(Math.sin(phase * 7.1));
      if (orb.setEnergy) orb.setEnergy(Math.min(1, v));
    }, 60);
  }
  function stopSpeakingPulse() {
    if (speakTimer) { clearInterval(speakTimer); speakTimer = 0; }
  }

  // =========================================================
  // Mikrofon (Web Speech + seviye ölçümü)
  // =========================================================
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var recognition = null;
  var audioCtx = null, micStream = null, analyser = null, micBuf = null, micRaf = 0;

  function micSupported() { return !!SR; }

  function setupRecognition() {
    if (!SR) return false;
    try {
      recognition = new SR();
    } catch (e) {
      recognition = null;
      return false;
    }
    recognition.lang = 'tr-TR';
    recognition.continuous = true;
    recognition.interimResults = true;

    var finalText = '';

    recognition.onstart = function () {
      state.listening = true;
      applyMode('listening');
      updateMicButtons();
    };

    recognition.onresult = function (event) {
      var interim = '';
      finalText = '';
      for (var i = event.resultIndex; i < event.results.length; i++) {
        var res = event.results[i];
        if (res.isFinal) finalText += res[0].transcript;
        else interim += res[0].transcript;
      }
      if (el.input) {
        // Ara sonuçları girdi kutusuna yaz, nihai metin biriktir
        el.input.value = finalText || interim;
        autoGrow();
      }
    };

    recognition.onerror = function (e) {
      if (e && e.error === 'not-allowed') {
        showError('Mikrofon izni verilmedi.');
        stopListening();
      } else if (e && e.error === 'no-speech') {
        // sessizlik, normal
      } else if (e && e.error) {
        showError('Mikrofon hatası: ' + e.error);
      }
    };

    recognition.onend = function () {
      if (state.listening) {
        // Chrome kısa süre sonra kendini kapatabilir, yeniden başlat
        try { recognition.start(); } catch (err) { /* zaten çalışıyor */ }
      }
    };

    return true;
  }

  // Gerçek ses seviyesi ölçümü (AnalyserNode)
  function startLevelMeter() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    if (!window.AudioContext && !window.webkitAudioContext) return;
    try {
      audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      micStream = navigator.mediaDevices.getUserMedia({ audio: true });
      micStream.then(function (stream) {
        if (!state.listening) return;
        var src = audioCtx.createMediaStreamSource(stream);
        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0.75;
        src.connect(analyser);
        micBuf = new Uint8Array(analyser.fftSize);
        micLoop();
      }).catch(function () { /* seviye ölçümü opsiyonel */ });
    } catch (e) { /* yoksay */ }
  }

  function micLoop() {
    if (!analyser || !state.listening) return;
    micRaf = requestAnimationFrame(micLoop);
    analyser.getByteTimeDomainData(micBuf);
    var sum = 0;
    for (var i = 0; i < micBuf.length; i++) {
      var v = (micBuf[i] - 128) / 128;
      sum += v * v;
    }
    var rms = Math.sqrt(sum / micBuf.length);
    var level = Math.min(1, rms * 3.2);
    if (orb.setEnergy) orb.setEnergy(level);
  }

  function stopLevelMeter() {
    if (micRaf) { cancelAnimationFrame(micRaf); micRaf = 0; }
    analyser = null;
    if (micStream) {
      var s = micStream;
      micStream = null;
      if (s && s.getTracks) s.getTracks().forEach(function (t) { t.stop(); });
    }
    if (audioCtx) {
      try { audioCtx.close(); } catch (e) { /* yoksay */ }
      audioCtx = null;
    }
  }

  function startListening() {
    if (!recognition) {
      showError('Tarayıcınız sesli girişi desteklemiyor.');
      return;
    }
    try {
      recognition.start();
    } catch (e) { /* zaten başlamış olabilir */ }
    state.listening = true;
    updateMicButtons();
    startLevelMeter();
  }

  function stopListening() {
    state.listening = false;
    if (recognition) {
      try { recognition.stop(); } catch (e) { /* yoksay */ }
    }
    stopLevelMeter();
    if (orb.setEnergy) orb.setEnergy(0);
    if (state.mode === 'listening') applyMode('idle');
    updateMicButtons();
  }

  function toggleListening() {
    if (state.listening) stopListening();
    else startListening();
  }

  function updateMicButtons() {
    [el.btnMic, el.btnMic2].forEach(function (b) {
      if (!b) return;
      b.classList.toggle('active', state.listening);
      b.setAttribute('aria-pressed', state.listening ? 'true' : 'false');
      b.setAttribute('aria-label', state.listening ? 'Mikrofonu kapat' : 'Mikrofonu aç');
      b.title = state.listening ? 'Mikrofonu kapat' : 'Mikrofonu aç';
    });
  }

  // =========================================================
  // Ses aç/kapat butonu (localStorage)
  // =========================================================
  var VOICE_KEY = 'jarvis.voice.enabled';

  function loadVoicePref() {
    var v = null;
    try { v = localStorage.getItem(VOICE_KEY); } catch (e) { v = null; }
    state.voice = v === null ? true : (v === '1' || v === 'true');
  }

  function saveVoicePref() {
    try { localStorage.setItem(VOICE_KEY, state.voice ? '1' : '0'); } catch (e) { /* yoksay */ }
  }

  function updateVoiceButton() {
    if (!el.btnVoice) return;
    el.btnVoice.classList.toggle('active', state.voice);
    el.btnVoice.setAttribute('aria-pressed', state.voice ? 'true' : 'false');
    el.btnVoice.setAttribute('aria-label', state.voice ? 'Sesli okumayı kapat' : 'Sesli okumayı aç');
    el.btnVoice.title = state.voice ? 'Sesli okuma: açık' : 'Sesli okuma: kapalı';
  }

  // =========================================================
  // Girdi alanı yardımcıları
  // =========================================================
  function autoGrow() {
    if (!el.input) return;
    el.input.style.height = 'auto';
    el.input.style.height = Math.min(el.input.scrollHeight, 140) + 'px';
  }

  // =========================================================
  // Bağlantı (event listener) kurulumu
  // =========================================================
  function bindEvents() {
    // Mesaj gönderme
    el.composer.addEventListener('submit', function (e) {
      e.preventDefault();
      var v = el.input.value;
      send(v);
    });

    el.input.addEventListener('input', autoGrow);
    el.input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        send(el.input.value);
      }
    });

    // Mikrofon
    el.btnMic.addEventListener('click', toggleListening);
    el.btnMic2.addEventListener('click', toggleListening);

    // Ses aç/kapat
    el.btnVoice.addEventListener('click', function () {
      state.voice = !state.voice;
      saveVoicePref();
      updateVoiceButton();
      if (!state.voice && window.speechSynthesis) {
        try { window.speechSynthesis.cancel(); } catch (e) { /* yoksay */ }
        if (orb.setSpeaking) orb.setSpeaking(false);
        if (state.mode === 'speaking') applyMode('idle');
      }
      toast(state.voice ? 'Sesli okuma açık' : 'Sesli okuma kapalı');
    });

    // Paneller
    el.btnMemory.addEventListener('click', function () {
      toggleDrawer(el.memoryDrawer, el.btnMemory);
    });
    el.btnMemoryClose.addEventListener('click', function () {
      el.memoryDrawer.hidden = true;
      el.btnMemory.setAttribute('aria-expanded', 'false');
    });
    el.btnHistory.addEventListener('click', function () {
      toggleDrawer(el.historyDrawer, el.btnHistory);
    });
    el.btnHistoryClose.addEventListener('click', function () {
      el.historyDrawer.hidden = true;
      el.btnHistory.setAttribute('aria-expanded', 'false');
    });
    el.btnFiles.addEventListener('click', function () {
      toggleDrawer(el.filesDrawer, el.btnFiles);
    });
    // Calisma modu (Otomatik / Yerel / Isci)
    if (el.btnMode) {
      el.btnMode.addEventListener('click', cycleWorkerMode);
      setWorkerMode(workerMode);
    }
    // 3B <-> 2D cekirdek degistirici
    if (el.btnOrb) {
      el.btnOrb.addEventListener('click', function () {
        var cur = 'off';
        try { cur = localStorage.getItem('jarvis.orb') || 'off'; } catch (e) { /* yoksay */ }
        var order = ['off', '2d', '3d'];
        var next = order[(order.indexOf(cur) + 1) % order.length];
        try { localStorage.setItem('jarvis.orb', next); } catch (e) { /* yoksay */ }
        var labels = {
          'off': 'Cekirdek animasyonu kapali (en hizli)',
          '2d': '2D cekirdek aciliyor',
          '3d': '3B cekirdek aciliyor (CPU cok artar)'
        };
        toast(labels[next]);
        setTimeout(function () { location.reload(); }, 400);
      });
    }
    el.btnFilesClose.addEventListener('click', function () {
      el.filesDrawer.hidden = true;
      el.btnFiles.setAttribute('aria-expanded', 'false');
    });
    if (el.btnFilesUp) {
      el.btnFilesUp.addEventListener('click', function () {
        if (fsState.parent) listDir(fsState.parent);
      });
    }

    // --- Faz 1: araclar paneli ---
    $('btn-tools').addEventListener('click', function () {
      toggleDrawer($('tools-drawer'), $('btn-tools'));
    });
    $('btn-tools-close').addEventListener('click', function () {
      $('tools-drawer').hidden = true;
      $('btn-tools').setAttribute('aria-expanded', 'false');
    });
    var toolTabs = document.querySelectorAll('#tools-drawer .tool-tab');
    for (var ti = 0; ti < toolTabs.length; ti++) {
      toolTabs[ti].addEventListener('click', function (ev) {
        showToolTab(ev.currentTarget.getAttribute('data-tab'));
      });
    }
    $('btn-new-session').addEventListener('click', function () { newSession(''); });
    $('btn-session-new').addEventListener('click', function () {
      var name = $('session-title').value;
      $('session-title').value = '';
      newSession(name);
    });
    $('btn-topics-refresh').addEventListener('click', loadTopics);
    var topicTimer = 0;
    $('topics-filter').addEventListener('input', function () {
      clearTimeout(topicTimer);
      topicTimer = setTimeout(loadTopics, 250);
    });
    $('btn-code-search').addEventListener('click', runCodeSearch);
    $('code-q').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); runCodeSearch(); }
    });
    $('btn-diff-run').addEventListener('click', runDiff);
    $('btn-daily-refresh').addEventListener('click', loadDaily);
    $('btn-export').addEventListener('click', runExport);
    $('btn-notify').addEventListener('click', toggleNotify);

    // Bellek arama (debounce)
    var memTimer = 0;
    el.memorySearch.addEventListener('input', function () {
      clearTimeout(memTimer);
      memTimer = setTimeout(function () {
        searchMemory(el.memorySearch.value);
      }, 280);
    });

    // Bellek temizle (onay iste)
    el.btnMemoryClear.addEventListener('click', function () {
      if (window.confirm('Tüm bellek kayıtları silinsin mi? Bu işlem geri alınamaz.')) {
        clearMemory();
      }
    });

    // Yerel log temizleme
    el.btnClearLog.addEventListener('click', function () {
      el.chatLog.innerHTML = '';
      addMessage('jarvis', '<span style="color:var(--txt-faint)">Sohbet görünümü temizlendi.</span>');
    });

    // Klavye kısayolu: Escape panelleri kapatır
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        el.memoryDrawer.hidden = true;
        el.historyDrawer.hidden = true;
        el.filesDrawer.hidden = true;
        $('tools-drawer').hidden = true;
        el.btnMemory.setAttribute('aria-expanded', 'false');
        el.btnHistory.setAttribute('aria-expanded', 'false');
        el.btnFiles.setAttribute('aria-expanded', 'false');
        $('btn-tools').setAttribute('aria-expanded', 'false');
      }
    });

    // TTS sesleri geç yüklenebilir
    if (window.speechSynthesis) {
      window.speechSynthesis.onvoiceschanged = function () { ttsVoice = pickVoice(); };
      ttsVoice = pickVoice();
    }
  }

  // =========================================================
  // Faz 1 - konu seridi, oturumlar, performans gostergesi
  // =========================================================
  var currentToolTab = 'topics';
  var perfHistory = [];

  function drawSpark(canvas, data) {
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext('2d');
    var w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    if (!data || data.length < 2) return;
    ctx.beginPath();
    for (var i = 0; i < data.length; i++) {
      var x = 1 + (i / (data.length - 1)) * (w - 2);
      var y = h - 2 - (Math.max(0, Math.min(100, data[i])) / 100) * (h - 4);
      if (i === 0) { ctx.moveTo(x, y); } else { ctx.lineTo(x, y); }
    }
    ctx.strokeStyle = '#7dd3fc';
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.lineTo(w - 1, h);
    ctx.lineTo(1, h);
    ctx.closePath();
    ctx.fillStyle = 'rgba(125,211,252,0.14)';
    ctx.fill();
  }

  function setSessionPill(id, title) {
    if (id == null) return;
    state.activeSession = state.activeSession || { id: id, title: '' };
    state.activeSession.id = id;
    if (title) state.activeSession.title = title;
    var pill = $('session-pill');
    if (!pill) return;
    pill.textContent = state.activeSession.title || ('Oturum ' + id);
    pill.setAttribute('title', 'Aktif oturum #' + id);
  }

  function showToolTab(name) {
    currentToolTab = name;
    var panes = document.querySelectorAll('#tools-drawer .tool-pane');
    for (var i = 0; i < panes.length; i++) {
      panes[i].hidden = panes[i].getAttribute('data-pane') !== name;
    }
    var tabs = document.querySelectorAll('#tools-drawer .tool-tab');
    for (var k = 0; k < tabs.length; k++) {
      var on = tabs[k].getAttribute('data-tab') === name;
      tabs[k].classList.toggle('active', on);
      tabs[k].setAttribute('aria-selected', on ? 'true' : 'false');
    }
    if (name === 'topics') loadTopics();
    else if (name === 'sessions') loadSessions();
    else if (name === 'search') loadCodeRoots();
    else if (name === 'daily') loadDaily();
  }

  // --- Konu seridi (ozellik 1) ---
  function loadTopics() {
    var list = $('topic-list');
    if (!list) return Promise.resolve();
    return apiGet('/api/topics?limit=60').then(function (d) {
      renderTopics((d && d.items) || []);
      if (d && d.session != null) setSessionPill(d.session, null);
    }).catch(function () { renderTopics([]); });
  }

  function renderTopics(items) {
    var list = $('topic-list');
    if (!list) return;
    list.innerHTML = '';
    var f = $('topics-filter');
    var filter = f ? f.value.toLowerCase() : '';
    var shown = items.filter(function (t) {
      if (!filter) return true;
      return (t.title || '').toLowerCase().indexOf(filter) !== -1 ||
             (t.keyword || '').toLowerCase().indexOf(filter) !== -1;
    });
    if (!shown.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Konu bulunamadi.';
      list.appendChild(empty);
      return;
    }
    shown.forEach(function (t) {
      var item = document.createElement('button');
      item.type = 'button';
      item.className = 'topic-item';
      item.setAttribute('role', 'listitem');
      var head = document.createElement('div');
      head.className = 'item-head';
      var when = document.createElement('span');
      when.className = 'item-time';
      when.textContent = t.date + ' ' + t.time;
      var cnt = document.createElement('span');
      cnt.className = 'item-score';
      cnt.textContent = t.count + ' mesaj';
      head.appendChild(when);
      head.appendChild(cnt);
      if (t.keyword) {
        var kw = document.createElement('span');
        kw.className = 'item-role';
        kw.textContent = t.keyword;
        head.appendChild(kw);
      }
      var title = document.createElement('div');
      title.className = 'item-text';
      title.textContent = t.title;
      item.appendChild(head);
      item.appendChild(title);
      item.addEventListener('click', function () {
        apiGet('/api/sessions/' + t.session_id + '/messages?limit=100').then(function (d) {
          $('tools-drawer').hidden = true;
          $('btn-tools').setAttribute('aria-expanded', 'false');
          $('history-drawer').hidden = false;
          $('btn-history').setAttribute('aria-expanded', 'true');
          renderHistory((d && d.items) || []);
        });
      });
      list.appendChild(item);
    });
  }

  // --- Oturumlar (ozellik 3) ---
  function loadSessions() {
    var list = $('session-list');
    if (!list) return Promise.resolve();
    return apiGet('/api/sessions').then(function (d) {
      renderSessions((d && d.items) || [], d && d.active);
      if (d && d.active != null) setSessionPill(d.active, null);
    }).catch(function () { renderSessions([], 1); });
  }

  function renderSessions(items, active) {
    var list = $('session-list');
    if (!list) return;
    list.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Oturum yok.';
      list.appendChild(empty);
      return;
    }
    items.forEach(function (s) {
      var row = document.createElement('div');
      row.className = 'session-item' + (s.id === active ? ' active' : '');
      var main = document.createElement('button');
      main.type = 'button';
      main.className = 'session-main';
      var t = document.createElement('span');
      t.className = 'session-title';
      t.textContent = s.title;
      var meta = document.createElement('span');
      meta.className = 'session-meta';
      meta.textContent = s.n_msgs + ' mesaj - ' + fmtTime(s.updated);
      main.appendChild(t);
      main.appendChild(meta);
      main.addEventListener('click', function () { activateSession(s.id, s.title); });
      row.appendChild(main);
      if (s.id !== 1) {
        var del = document.createElement('button');
        del.type = 'button';
        del.className = 'ghost-btn small danger';
        del.textContent = 'Sil';
        del.addEventListener('click', function (ev) {
          ev.stopPropagation();
          if (!window.confirm('"' + s.title + '" oturumu silinsin mi?')) return;
          apiPost('/api/sessions', { action: 'delete', id: s.id }).then(function (r) {
            toast(r && r.ok ? 'Oturum silindi' : 'Silinemedi');
            loadSessions();
          });
        });
        row.appendChild(del);
      }
      list.appendChild(row);
    });
  }

  function activateSession(id, title) {
    apiPost('/api/sessions', { action: 'activate', id: id }).then(function (r) {
      if (!r || !r.ok) { toast((r && r.error) || 'Oturum acilamadi'); return; }
      setSessionPill(r.active, title);
      $('chat-log').innerHTML = '';
      loadSessions();
      loadHistory(100);
      toast('Aktif oturum: ' + (title || ('#' + r.active)));
    });
  }

  function newSession(title) {
    var t = title || '';
    apiPost('/api/sessions', { action: 'create', title: t }).then(function (r) {
      if (!r || !r.ok) { toast('Oturum olusturulamadi'); return; }
      activateSession(r.id, t || ('Oturum ' + r.id));
    });
  }

  // --- Yerel kod arama (ozellik 2) ---
  var codeRootsLoaded = false;
  function loadCodeRoots() {
    var sel = $('code-root');
    if (!sel || codeRootsLoaded) return;
    codeRootsLoaded = true;
    var ws = document.createElement('option');
    ws.value = '';
    ws.textContent = 'Calisma klasoru (workspace)';
    sel.appendChild(ws);
    apiGet('/api/fs/roots').then(function (d) {
      (d.items || []).forEach(function (r) {
        var o = document.createElement('option');
        o.value = r.path;
        o.textContent = r.label;
        sel.appendChild(o);
      });
    }).catch(function () { });
  }

  function runCodeSearch() {
    var list = $('code-list');
    if (!list) return;
    var q = $('code-q') ? $('code-q').value : '';
    var root = $('code-root') ? $('code-root').value : '';
    var rx = $('code-regex') && $('code-regex').checked;
    if (!q.trim()) { toast('Arama metni bos'); return; }
    $('code-meta').textContent = 'Araniyor...';
    list.innerHTML = '';
    apiGet('/api/code-search?q=' + encodeURIComponent(q) +
           '&root=' + encodeURIComponent(root) +
           '&regex=' + (rx ? 'true' : 'false') + '&limit=60').then(function (d) {
      if (!d.ok) { $('code-meta').textContent = d.error || 'Arama basarisiz.'; return; }
      $('code-meta').textContent = d.files + ' dosya tarandi, ' + d.hits.length +
        ' eslesme, ' + d.ms + ' ms' + (d.truncated ? ' (sure siniri)' : '');
      renderCodeHits(d.hits || []);
    }).catch(function (e) {
      $('code-meta').textContent = 'Arama hatasi: ' + e.message;
    });
  }

  function renderCodeHits(hits) {
    var list = $('code-list');
    if (!list) return;
    list.innerHTML = '';
    if (!hits.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Eslesme yok.';
      list.appendChild(empty);
      return;
    }
    hits.forEach(function (h) {
      var row = document.createElement('button');
      row.type = 'button';
      row.className = 'code-hit';
      var head = document.createElement('div');
      head.className = 'item-head';
      var f = document.createElement('span');
      f.className = 'item-role';
      f.textContent = h.rel;
      var l = document.createElement('span');
      l.className = 'item-time';
      l.textContent = 'satir ' + h.line_no;
      head.appendChild(f);
      head.appendChild(l);
      var code = document.createElement('div');
      code.className = 'code-line';
      code.textContent = h.line;
      row.appendChild(head);
      row.appendChild(code);
      row.addEventListener('click', function () {
        $('diff-a').value = h.path;
        showToolTab('diff');
        toast('Diff icin ikinci dosya yolunu gir');
      });
      list.appendChild(row);
    });
  }

  // --- Renkli diff (ozellik 6) ---
  function runDiff() {
    if (!$('diff-view')) return;
    var a = $('diff-a').value.trim();
    var b = $('diff-b').value.trim();
    if (!a || !b) { toast('Iki dosya yolu da gerekli'); return; }
    $('diff-stats').textContent = 'Hesaplaniyor...';
    $('diff-view').innerHTML = '';
    apiGet('/api/diff?path=' + encodeURIComponent(a) + '&other=' + encodeURIComponent(b))
      .then(function (d) {
        if (!d.ok) { $('diff-stats').textContent = d.error || 'Diff uretilemedi.'; return; }
        var st = d.stats || {};
        $('diff-stats').textContent = d.a_name + ' -> ' + d.b_name + '  |  +' +
          st.added + ' eklenen, -' + st.removed + ' silinen, ~' + st.changed +
          ' degisen, ' + d.rows.length + ' satir';
        renderDiff(d.rows || []);
      }).catch(function (e) {
        $('diff-stats').textContent = 'Diff hatasi: ' + e.message;
      });
  }

  function renderDiff(rows) {
    var box = $('diff-view');
    if (!box) return;
    box.innerHTML = '';
    var table = document.createElement('table');
    table.className = 'diff-table';
    var tb = document.createElement('tbody');
    rows.forEach(function (r) {
      var tr = document.createElement('tr');
      tr.className = 'diff-' + r.type;
      var a = document.createElement('td');
      a.className = 'diff-no';
      a.textContent = r.a_no == null ? '' : String(r.a_no);
      var b = document.createElement('td');
      b.className = 'diff-no';
      b.textContent = r.b_no == null ? '' : String(r.b_no);
      var la = document.createElement('td');
      la.className = 'diff-txt';
      la.textContent = r.a;
      var lb = document.createElement('td');
      lb.className = 'diff-txt';
      lb.textContent = r.b;
      tr.appendChild(a); tr.appendChild(b); tr.appendChild(la); tr.appendChild(lb);
      tb.appendChild(tr);
    });
    table.appendChild(tb);
    box.appendChild(table);
  }

  // --- Gunluk analiz (ozellik 13) ---
  function loadDaily() {
    if (!$('daily-view')) return Promise.resolve();
    $('daily-note').textContent = 'Taraniyor...';
    return apiGet('/api/daily-report').then(function (d) {
      $('daily-note').textContent = (d && d.ms != null ? d.ms + ' ms' : '');
      renderDaily(d);
    }).catch(function (e) {
      $('daily-note').textContent = '';
      $('daily-view').innerHTML = '';
      var err = document.createElement('div');
      err.className = 'empty-note';
      err.textContent = 'Gunluk okunamadi: ' + e.message;
      $('daily-view').appendChild(err);
    });
  }

  function renderDaily(d) {
    var box = $('daily-view');
    if (!box || !d) return;
    box.innerHTML = '';
    var head = document.createElement('div');
    head.className = 'daily-head';
    head.textContent = d.date + ' - ' + d.total_lines + ' log satiri, ' +
      ((d.requests && d.requests.total) || 0) + ' istek, ' + (d.error_total || 0) + ' hata';
    box.appendChild(head);
    var errors = d.errors || [];
    var t = document.createElement('h4');
    t.className = 'daily-h';
    t.textContent = 'Hata siniflari';
    box.appendChild(t);
    if (!errors.length) {
      var ok = document.createElement('div');
      ok.className = 'empty-note';
      ok.textContent = 'Loglarda hata sinifi bulunamadi.';
      box.appendChild(ok);
    } else {
      var list = document.createElement('div');
      list.className = 'daily-list';
      errors.forEach(function (e) {
        var row = document.createElement('div');
        row.className = 'daily-row';
        var n = document.createElement('span');
        n.className = 'daily-count';
        n.textContent = e.count + 'x';
        var c = document.createElement('span');
        c.className = 'daily-cls';
        c.textContent = e.cls;
        var s = document.createElement('span');
        s.className = 'daily-sample';
        s.textContent = e.sample || '';
        row.appendChild(n); row.appendChild(c); row.appendChild(s);
        list.appendChild(row);
      });
      box.appendChild(list);
    }
    var reqs = (d.requests && d.requests.by_path) || [];
    if (reqs.length) {
      var t2 = document.createElement('h4');
      t2.className = 'daily-h';
      t2.textContent = 'En cok istenen uclar';
      box.appendChild(t2);
      var l2 = document.createElement('div');
      l2.className = 'daily-list';
      reqs.forEach(function (r) {
        var row = document.createElement('div');
        row.className = 'daily-row';
        var n = document.createElement('span');
        n.className = 'daily-count';
        n.textContent = r[1] + 'x';
        var c = document.createElement('span');
        c.className = 'daily-cls';
        c.textContent = r[0];
        row.appendChild(n); row.appendChild(c);
        l2.appendChild(row);
      });
      box.appendChild(l2);
    }
  }

  // --- Rapor disa aktarma (ozellik 21) ---
  function runExport() {
    if (!$('export-result')) return;
    var fmt = $('export-format').value;
    var from = $('export-from').value;
    var to = $('export-to').value;
    var fromTs = from ? new Date(from + 'T00:00:00').getTime() / 1000 : 0;
    var toTs = to ? new Date(to + 'T23:59:59').getTime() / 1000 : 0;
    $('export-result').textContent = 'Hazirlaniyor...';
    apiGet('/api/export?format=' + encodeURIComponent(fmt) +
           '&from_ts=' + fromTs + '&to_ts=' + toTs).then(function (d) {
      if (!d.ok) { $('export-result').textContent = d.error || 'Disa aktarma basarisiz.'; return; }
      $('export-result').innerHTML = '';
      var ok = document.createElement('div');
      ok.className = 'export-ok';
      ok.textContent = 'Hazir: ' + d.name + ' (' + d.messages + ' mesaj, ' +
        d.commands + ' komut, ' + d.bytes + ' bayt)';
      var p = document.createElement('div');
      p.className = 'export-path';
      p.textContent = d.path;
      $('export-result').appendChild(ok);
      $('export-result').appendChild(p);
      toast('Rapor masaustune yazildi');
    }).catch(function (e) {
      $('export-result').textContent = 'Hata: ' + e.message;
    });
  }

  // --- Windows bildirim (ozellik 10) ---
  function updateNotifyButton(on) {
    var b = $('btn-notify');
    if (!b) return;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', on ? 'true' : 'false');
    b.setAttribute('aria-label', on ? 'Windows bildirimlerini kapat' : 'Windows bildirimlerini ac');
    b.title = 'Windows bildirimleri: ' + (on ? 'acik' : 'kapali');
  }

  function loadNotifyState() {
    return apiGet('/api/notifications').then(function (d) {
      updateNotifyButton(!!(d && d.enabled));
    }).catch(function () { });
  }

  function toggleNotify() {
    var b = $('btn-notify');
    var on = !(b && b.getAttribute('aria-pressed') === 'true');
    apiPost('/api/notifications', { enabled: on }).then(function (d) {
      updateNotifyButton(!!(d && d.enabled));
      toast(on ? 'Windows bildirimleri acik' : 'Windows bildirimleri kapali');
    }).catch(function () { });
  }

  // ===== FAZ1-BOLUM-2 =====

  // =========================================================
  // Başlatma
  // =========================================================
  function init() {
    loadVoicePref();
    updateVoiceButton();
    updateMicButtons();
    bindEvents();

    // Mikrofon desteği kontrolü
    if (!micSupported()) {
      [el.btnMic, el.btnMic2].forEach(function (b) {
        if (!b) return;
        b.disabled = true;
        b.title = 'Tarayıcınız desteklemiyor';
        b.setAttribute('aria-label', 'Mikrofon: tarayıcınız desteklemiyor');
      });
    } else {
      setupRecognition();
    }

    applyMode('idle', true);

    // İlk yükleme verileri
    loadState().catch(function () {
      setConn(false);
      toast('Backend bağlantısı kurulamadı (127.0.0.1:8000)');
    });
    loadPending();
    loadHistory(100);
    loadNotifyState();
    loadSessions();

    // Periyodik metrikler
    // Metrikler: istekler yigilmasin diye ust uste binmez (onceki bitmeden
// yenisi gonderilmez).
var metricsBusy = false;
setInterval(function () {
  if (metricsBusy || state.busy) return;
  metricsBusy = true;
  loadMetrics().finally(function () { metricsBusy = false; });
}, 3000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
