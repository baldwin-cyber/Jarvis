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
    metaLang: $('meta-lang'),
    metaAgents: $('meta-agents'),
    btnTranslator: $('btn-translator'),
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
      if (s.profile) applyProfileState(s);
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
      if (el.metaCtx) {
        var lim = state.context ? fmtCtx(state.context) : '';
        var used = (m.ctx_used != null) ? fmtCtx(m.ctx_used) : '0';
        el.metaCtx.textContent = lim ? (lim + ' · ' + used + ' dolu') : used;
      }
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
      body: JSON.stringify({
        message: message,
        mode: workerMode,
        canli_ceviri: state.canliCeviri !== false,
        escalate: state.escalate !== false
      })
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
  function addMessage(role, html, stamp, msgId) {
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
    if (msgId) {
      // Mesaj duzenleme: baloncuk duzenlenebilir olur; kaydetmek icin
      // disari tiklanir (Ctrl+Enter da calisir).
      wrap.setAttribute('data-eski', (bubble.innerText || '').trim());
      bubble.setAttribute('contenteditable', 'true');
      bubble.setAttribute('spellcheck', 'false');
      bubble.title = 'Duzenlemek icin tikla; kaydetmek icin disari tikla';
      bubble.addEventListener('blur', function () {
        mesajKaydet(msgId, bubble, wrap);
      });
      bubble.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { ev.preventDefault(); bubble.blur(); }
      });
    }
    return bubble;
  }

  function mesajKaydet(msgId, bubble, wrap) {
    var yeni = (bubble.innerText || '').trim();
    var eski = wrap.getAttribute('data-eski') || '';
    if (!yeni || yeni === eski) return;
    apiPost('/api/history/edit', { id: msgId, content: yeni }).then(function (d) {
      if (d && d.ok) {
        wrap.setAttribute('data-eski', yeni);
        wrap.classList.add('msg-edited');
        toast('Mesaj duzenlendi');
      }
    }).catch(function () { toast('Duzenleme kaydedilemedi'); });
  }

  // --- Canli ceviri: akistan gelen metin cumle cumle cevrilir.
  function liveCevirKur(bubble) {
    var d = { kalan: '', cevriler: '', calisiyor: false, kutu: null, dil: '' };
    var kutu = document.createElement('div');
    kutu.className = 'bubble-tr';
    if (bubble.parentNode) bubble.parentNode.insertBefore(kutu, bubble.nextSibling);
    d.kutu = kutu;
    return d;
  }

  function liveCevirBitir(d) {
    if (!d || !d.dil) return Promise.resolve(d ? d.cevriler : '');
    var parcalar = d.kalan.match(/[^.!?\n]+[.!?](\s|$)/g);
    var son = (parcalar || []).join(' ').trim();
    d.kalan = d.kalan.replace(/[^.!?\n]+[.!?](\s|$)/g, ' ');
    if (!son) return Promise.resolve(d.cevriler);
    return apiPost('/api/translate', { text: son, target: d.dil, provider: 'hiz' })
      .then(function (r) {
        if (r && r.ok && r.text) d.cevriler += ' ' + r.text;
        return d.cevriler;
      })
      .catch(function () { return d.cevriler; });
  }

  function liveCevirEkle(d, metin) {
    if (!d || !d.dil || !metin) return;
    d.kalan += metin;
    var parcalar = d.kalan.match(/[^.!?\n]+[.!?](\s|$)/g);
    if (!parcalar) return;
    var parcaMetin = parcalar.join(' ').trim();
    d.kalan = d.kalan.replace(/[^.!?\n]+[.!?](\s|$)/g, ' ');
    if (!parcaMetin || d.calisiyor) return;
    d.calisiyor = true;
    apiPost('/api/translate', { text: parcaMetin, target: d.dil, provider: 'hiz' })
      .then(function (r) {
        d.calisiyor = false;
        if (r && r.ok && r.text) {
          d.cevriler += ' ' + r.text;
          if (d.kutu) d.kutu.textContent = d.cevriler.trim();
        }
      })
      .catch(function () { d.calisiyor = false; });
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
    var liveTr = liveCevirKur(bubble);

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
            liveCevirEkle(liveTr, ev.text || '');
            break;

          // Alt ajan 1 karari: sohbet mi, yazilim gorevi mi?
          case 'agents':
            if (el.metaAgents) {
              el.metaAgents.textContent = (ev.tur === 'gorev') ? 'Görev' : 'Sohbet';
              el.metaAgents.title = (ev.gerekce || '') +
                ' (güven ' + (ev.guven != null ? ev.guven : '-') + ')';
            }
            break;

          // Dil katmani: algilanan dil ve modele gonderim dili
          case 'language':
            if (el.metaLang) {
              el.metaLang.textContent = ev.ad || ev.lang || '—';
              el.metaLang.title = 'Algılanan dil: ' + (ev.ad || ev.lang) +
                ' (güven ' + (ev.conf != null ? ev.conf : '-') + ')' +
                (ev.cevirdi ? ' | Modele İngilizce gönderildi (' + (ev.saglayici || '') + ')' : '');
            }
            // Canli ceviri hedefi: kullanici diline cevir.
            if (liveTr && ev.lang && ev.lang !== 'en' &&
                (ev.conf == null || ev.conf >= 0.12)) {
              liveTr.dil = ev.lang;
            }
            break;

          // Ceviri basladi: baloncuk soluklastirilir, rozet bilgi verir
          case 'translation_pending':
            bubble.style.opacity = '0.55';
            if (el.metaLang) {
              el.metaLang.title = 'Cevriliyor: ' + (ev.ad || ev.lang || '') + '...';
            }
            break;

          // Cevap, kullanici diline cevrildi: baloncuk metnini degistir
          case 'translation':
            bubble.style.opacity = '';
            if (el.metaLang) {
              el.metaLang.title = 'Algilanan dil: ' + (ev.ad || ev.lang || '') +
                ' | Cevrildi (' + (ev.saglayici || '') + ')';
            }
            if (ev.text) {
              buffer = ev.text;
              flush();
            }
            break;

          // Gemini eskalasyonu: yerel model emin degilse devreye girdi
          case 'escalate':
            bubble.classList.remove('bubble-wait');
            if (el.metaLang) {
              el.metaLang.title = ev.text || 'Gemini yardimi';
            }
            if (ev.phase === 'start') bubble.classList.add('bubble-wait');
            break;

          // Cevap tamamen degisti (Gemini cevabi ya da duzeltme)
          case 'replace':
            if (ev.text) {
              buffer = ev.text;
              flush();
              if (liveTr) {
                liveTr.kalan = '';
                liveTr.cevriler = '';
                liveTr.dil = '';
                if (liveTr.kutu) liveTr.kutu.textContent = '';
              }
            }
            break;

          // Hava durumu bilgisi kullanildi
          case 'weather':
            if (el.metaLang) {
              el.metaLang.title = 'Hava durumu: ' + (ev.sehir || '') + ' ' +
                (ev.sicaklik != null ? ev.sicaklik + ' derece, ' : '') +
                (ev.aciklama || '') + ' (' + (ev.kaynak || '') + ')';
            }
            break;

          // Web aramasi sonuclari kullanildi
          case 'websearch':
            if (el.metaLang) {
              el.metaLang.title = 'Web aramasi: ' + (ev.adet || 0) + ' sonuc (' +
                (ev.saglayici || []).join(', ') + ')';
            }
            break;

          // Konusma Ani Motoru: niyet + guven rozeti
          case 'niyet':
            var niyetEl = $('chat-intent');
            if (niyetEl) {
              var vv = ev.varliklar || {};
              var vp = [];
              if (vv.sehir) vp.push(vv.sehir);
              if (vv.para) vp.push(vv.para);
              if (vv.tarih) vp.push(vv.tarih);
              niyetEl.textContent = ((ev.etiketler && ev.etiketler[0]) ? ev.etiketler[0] : 'sohbet') +
                (vp.length ? ' · ' + vp.join(' · ') : '') +
                ' (guven ' + Math.round((ev.guven || 0) * 100) + '%)';
              niyetEl.setAttribute('title', 'Niyet: ' + (ev.ana || '') +
                ' | devralinan: ' + ((ev.devral || []).join(', ') || 'yok') +
                ' | sistemler: ' + ((ev.sistemler || []).join(', ') || 'yok'));
            }
            break;

          // Konusma Ani Motoru: ilerleme adimi
          case 'ilerleme':
            ilerlemeGoster(ev.metin || ev.adim || '', true);
            break;

          // Takip onerileri (tiklanabilir cipler)
          case 'oneriler':
            gosterOneriler(ev.liste || []);
            break;

          // Kaynak izleme (provenance)
          case 'kaynak':
            var kaynakEl = $('chat-intent');
            if (kaynakEl) {
              kaynakEl.setAttribute('title', 'Kaynaklar: ' + (ev.liste || []).join(', ') +
                ' · ' + (ev.tazelik || ''));
            }
            break;
          // Sistem kayit defteri: arac cagrisi / otomatik eslesme
          case 'system':
            if (ev.phase === 'auto') {
              if (el.metaLang) {
                el.metaLang.title = 'Sistem: ' + (ev.adlar || []).join(', ') +
                  ' (' + (ev.adet || 0) + ') ';
              }
            } else if (ev.phase === 'done') {
              if (el.metaLang) {
                el.metaLang.title = 'Sistem sonucu alindi (' + (ev.adet || 0) + ')';
              }
            } else if (ev.ad) {
              if (el.metaLang) {
                el.metaLang.title = 'Sistem: ' + ev.ad + (ev.ok ? '' : ' (hata)');
              }
              if (ev.cikti) {
                buffer += '\n\u2699 ' + ev.ad + ': ' + ev.cikti.slice(0, 400) + '\n';
                flush();
              }
            }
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
            ilerlemeGoster('', false);
            break;

          case 'error':
            showError(ev.message || 'Bilinmeyen bir hata oluştu.');
            break;
        }
      },
      onDone: function () {
        bubble.style.opacity = '';
        bubble.classList.remove('bubble-wait');
        bubble.innerHTML = renderText(buffer);
        if (!buffer.trim()) {
          bubble.innerHTML = '<span style="color:var(--txt-faint)">(yanıt alınamadı)</span>';
        }
        // Canli ceviri: kalan cumleleri cevirip baloncugu Turkce metne cevir.
        if (liveTr && liveTr.dil) {
          liveCevirBitir(liveTr).then(function (tr) {
            if (tr && tr.trim()) {
              buffer = tr.trim();
              flush();
            }
            if (liveTr.kutu && liveTr.kutu.parentNode) {
              liveTr.kutu.parentNode.removeChild(liveTr.kutu);
            }
          });
        } else if (liveTr.kutu && liveTr.kutu.parentNode) {
          liveTr.kutu.parentNode.removeChild(liveTr.kutu);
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

    // --- Faz 2: araclar paneli, profil ve surum gecmisi ---
    $('btn-templates-refresh').addEventListener('click', loadTemplates);
    $('btn-tmpl-scaffold').addEventListener('click', function () {
      var id = templatesSel;
      if (!id && templatesCache.length) id = templatesCache[0].id;
      if (!id) { toast('Once sablon secin'); return; }
      scaffoldTemplate({ id: id });
    });
    $('btn-tests-run').addEventListener('click', runTests);
    $('btn-lint-run').addEventListener('click', runLint);
    $('btn-spell-check').addEventListener('click', runSpell);
    $('btn-sched-add').addEventListener('click', addSchedule);
    $('btn-sched-refresh').addEventListener('click', loadSchedule);
    if ($('btn-corpus-search')) $('btn-corpus-search').addEventListener('click', corpusSearch);
    if ($('btn-corpus-index')) $('btn-corpus-index').addEventListener('click', function () {
      corpusNote('Indeksleme baslatildi...');
      apiPost('/api/corpus/index', {}).then(function (d) {
        corpusNote((d && d.not) || 'Indeksleme baslatildi.');
        setTimeout(loadCorpusStatus, 3000);
      }).catch(function (e) { corpusNote('Indeksleme hatasi: ' + e.message); });
    });
    if ($('corpus-q')) $('corpus-q').addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); corpusSearch(); }
    });
    if ($('btn-sys-refresh')) $('btn-sys-refresh').addEventListener('click', function () { sysCiz(); });
    if ($('btn-sys-run')) $('btn-sys-run').addEventListener('click', function () { sysCalistir(sysSecili); });
    if ($('sys-q')) $('sys-q').addEventListener('input', function () { sysCiz(); });
    if ($('sys-cat')) $('sys-cat').addEventListener('change', function () { sysCiz(); });
    if ($('sys-arg')) $('sys-arg').addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); sysCalistir(sysSecili); }
    });

    // =========================================================
    // v1.14  MODEL TARAYICISI + MASAUSTU KONTROLU
    // =========================================================
    function escBr(s) {
      return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
        .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    }

    function brDurum() {
      return apiGet('/api/tarayici/durum').then(function (d) {
        if (!d) return null;
        var not = $('br-note');
        if (not) {
          not.textContent = d.acik
            ? ('Tarayıcı açık · ' + (d.sekme || []).length + ' sekme · port ' + d.port)
            : 'Tarayıcı kapalı. "Tarayıcıyı Aç" ile model tarayıcısını aç.';
        }
        var kutu = $('br-tabs');
        if (kutu) {
          var s = '';
          (d.sekme || []).forEach(function (t) {
            s += '<div class="br-tab"><b>' + escBr(t.baslik || '(başlıksız)')
              + '</b><span>' + escBr(t.url || '') + '</span></div>';
          });
          kutu.innerHTML = s || '<div class="tool-note">Açık sekme yok.</div>';
        }
        var g = $('br-history');
        if (g) {
          var h = (d.gezilen || []).slice(-12).reverse().map(function (u) {
            return '• ' + escBr(u);
          }).join('<br>');
          g.innerHTML = h ? ('Son gezilen:<br>' + h) : 'Henüz gezinti yok.';
        }
        if (!d.acik) return null;
        return apiGet('/api/tarayici/ekran').then(function (e) {
          var img = $('br-live');
          if (img && e && e.ok && e.resim) {
            img.src = 'data:image/jpeg;base64,' + e.resim;
            img.hidden = false;
          }
          return d;
        }).catch(function () { return d; });
      }).catch(function () { return null; });
    }

    function brAc() {
      var url = ($('web-url') && $('web-url').value) || '';
      return apiPost('/api/tarayici/ac', { url: url }).then(function (d) {
        if (!d || !d.ok) toast((d && d.not) || 'Tarayıcı açılamadı');
        else toast('Model tarayıcısı açıldı');
        return brDurum();
      }).catch(function (e) { toast('Tarayıcı hatası: ' + e.message); });
    }

    function brKapat() {
      return apiPost('/api/tarayici/kapat', {}).then(function () {
        toast('Tarayıcı kapatıldı');
        return brDurum();
      }).catch(function () {});
    }

    function ctlDurum() {
      return apiGet('/api/kontrol/durum').then(function (d) {
        var b = $('btn-ctl-toggle');
        if (b) b.textContent = (d && d.aktif) ? 'Kontrolü Kapat' : 'Kontrolü Aç';
        var n = $('ctl-note');
        if (n && d) {
          n.textContent = d.aktif
            ? 'Kontrol AÇIK — model klavyeyi ve fareyi kullanıyor.'
            : 'Kontrol kapalı. Açınca model klavyeyi ve fareyi kullanır.';
        }
        return apiGet('/api/kontrol/akis').then(function (a) {
          var k = $('ctl-log');
          if (k && a) {
            var s = '';
            (a.gunluk || []).slice().reverse().forEach(function (g) {
              s += '<div class="ctl-row"><b>' + escBr(g.zaman) + '</b> '
                + escBr(g.eylem) + ' <span>' + escBr(g.detay || '') + '</span></div>';
            });
            k.innerHTML = s || '<div class="tool-note">Henüz eylem yok.</div>';
          }
          return apiGet('/api/kontrol/ekran').then(function (e) {
            var img = $('ctl-live');
            if (img && e && e.ok && e.resim) {
              img.src = 'data:image/jpeg;base64,' + e.resim;
              img.hidden = false;
            }
            return a;
          }).catch(function () { return a; });
        });
      }).catch(function () {});
    }


    // =========================================================
    // v1.14  ILK ACILIS: SISTEM TARAMASI + OTOMATIK MODEL
    // =========================================================

    // =========================================================
    // v1.15  MODEL SECIM EKRANI (1B-4B, Q4/Q5/Q8)
    // =========================================================
    function modelListesiYukle() {
      return apiGet('/api/model-secim').then(function (d) {
        if (!d || !d.liste) return null;
        var kutu = $('setup-models');
        if (!kutu) return d;
        var html = '';
        d.liste.forEach(function (m) {
          var btn = m.aktif
            ? '<span class="m-rozet">Aktif</span>'
            : '<button type="button" class="ghost-btn small m-btn" data-model="'
              + escBr(m.id) + '">' + (m.diskte ? 'Kullan' : 'İndir') + '</button>';
          html += '<div class="mrow' + (m.aktif ? ' aktif' : '') + '">'
            + '<div class="m-bilgi">'
            + '<div class="m-ad">' + escBr(m.ad) + ' <span class="m-q">'
            + escBr(m.quant) + '</span></div>'
            + '<div class="m-meta">' + (m.boyut_mb || 0) + ' MB · ' + (m.b || 0)
            + 'B · min RAM ' + (m.min_ram || 0) + ' GB'
            + (m.mmproj ? ' · yerel görsel' : '') + '</div>'
            + '<div class="m-not">' + escBr(m.not || '') + '</div>'
            + '</div><div class="m-sag">' + btn + '</div></div>';
        });
        kutu.innerHTML = html;
        var ctxNot = $('setup-ctx-note');
        if (ctxNot) {
          ctxNot.textContent = 'Otomatik bağlam: ' + (d.oto_ctx || 0)
            + ' token · merdiven: ' + (d.baglam_merdiveni || []).join(' / ');
        }
        var oneriNot = $('setup-note');
        if (oneriNot && d.oneri) {
          oneriNot.textContent = 'Öneri: ' + d.oneri.ad + ' ' + (d.oneri.quant || '')
            + ' · bağlam ' + (d.oneri.baglam || 0) + ' · ' + (d.oneri.gerekce || '')
            + (d.oneri.diskte_var ? ' (diskte hazır)'
              : ' (indirilecek: ' + (d.oneri.indirilecek_mb || 0) + ' MB)');
        }
        return d;
      }).catch(function () { return null; });
    }

    function setupIndirmeIzle() {
      var kutu = $('setup-progress');
      if (kutu) kutu.hidden = false;
      var timer = setInterval(function () {
        apiGet('/api/model-indir/durum').then(function (s) {
          var fill = $('setup-bar-fill');
          if (fill && s) fill.style.width = (s.yuzde || 0) + '%';
          var not = $('setup-progress-note');
          if (not && s) {
            not.textContent = (s.model || '') + ' · %' + (s.yuzde || 0)
              + ' (' + (s.mb || 0) + '/' + (s.toplam_mb || 0) + ' MB)'
              + (s.hata ? (' · HATA: ' + s.hata) : '');
          }
          if (s && (s.bitti || s.hata)) {
            clearInterval(timer);
            modelListesiYukle();
            if (s.bitti) {
              toast('Model indirildi, aktiflestiriliyor...');
              apiPost('/api/model-kur', { model: s.model || '' })
                .then(function (d2) {
                  if (d2 && d2.ok) {
                    toast('Aktif model: ' + d2.model + ' · bağlam '
                      + (d2.baglam || 0));
                  }
                  modelListesiYukle();
                })
                .catch(function () { modelListesiYukle(); });
            }
          }
        }).catch(function () { clearInterval(timer); });
      }, 1200);
    }

    function modelKur(model_id) {
      return apiPost('/api/model-kur', { model: model_id || '' }).then(function (d) {
        if (!d || !d.ok) {
          toast((d && (d.hata || d.not)) || 'İşlem başarısız');
          return null;
        }
        if (d.adim === 'indiriliyor') {
          toast('Model indiriliyor: ' + d.model);
          setupIndirmeIzle();
        } else {
          toast('Aktif model: ' + d.model + ' · bağlam ' + (d.baglam || 0));
        }
        modelListesiYukle();
        return d;
      }).catch(function (e) { toast('Hata: ' + e.message); return null; });
    }

    function setupSatir(ad, yuzde, not) {
      var w = Math.max(2, Math.min(100, Math.round(yuzde || 0)));
      return '<div class="bar-row"><span class="bar-k">' + escBr(ad)
        + '</span><div class="bar"><span style="width:' + w + '%"></span></div>'
        + '<span class="bar-v">' + escBr(not) + '</span></div>';
    }

    function setupTara() {
      return apiGet('/api/donanim').then(function (d) {
        if (!d || !d.donanim) return null;
        var don = d.donanim;
        var ram = don.ram || {};
        var gpu = don.gpu || {};
        var disk = don.disk || {};
        var b = $('setup-bars');
        if (b) {
          var s = '';
          s += setupSatir('İşlemci', don.cpu.kullanim_yuzde || 0,
            (don.cpu.ad || 'CPU') + ' · ' + (don.cpu.mantik || 0) + ' iş parçacığı');
          s += setupSatir('Bellek', ram.yuzde || 0,
            (don.ram_gb || 0) + ' GB · boş '
            + Math.round((ram.bos_mb || 0) / 1024) + ' GB');
          if (gpu.var) {
            s += setupSatir('GPU', gpu.tip === 'nvidia' ? 55 : 20,
              (gpu.ad || 'GPU') + ' · ' + (don.vram_gb || 0) + ' GB VRAM');
          }
          s += setupSatir('Disk', 100 - (disk.yuzde || 0),
            'boş ' + (disk.bos_gb || 0) + ' GB / ' + (disk.toplam_gb || 0) + ' GB');
          b.innerHTML = s;
        }
        var o = d.oneri || {};
        var m = $('setup-model');
        if (m) {
          m.innerHTML = '<div class="setup-model-ad">' + escBr(o.ad || '')
            + '</div><div class="setup-model-note">Bağlam: '
            + (d.baglam || o.baglam || 8192) + ' token · ' + escBr(o.gerekce || '')
            + '</div><div class="setup-model-note">Boyut: ' + (o.boyut_mb || 0)
            + ' MB</div>';
          window.__setupModel = o.model_id || '';
        }
        var sub = $('setup-sub');
        if (sub) sub.textContent = 'Donanım tarandı. Sana uygun model ve bağlam seçildi.';
        var nt = $('setup-note');
        if (nt) nt.textContent = 'Cihazı zorlamadan en mantıklı seçim yapıldı.';
        return d;
      }).catch(function () { return null; });
    }

    function setupAc() {
      var ov = $('setup-overlay');
      if (!ov) return;
      ov.hidden = false;
      setupTara();
      modelListesiYukle();
      if (window.__setupTimer) clearInterval(window.__setupTimer);
      window.__setupTimer = setInterval(setupTara, 5000);
    }

    function setupKapat() {
      var ov = $('setup-overlay');
      if (ov) ov.hidden = true;
      if (window.__setupTimer) {
        clearInterval(window.__setupTimer);
        window.__setupTimer = 0;
      }
    }

    function setupIndir() {
      var mid = window.__setupModel;
      if (!mid) { toast('Önce tarama yapılmalı'); return; }
      var p = $('setup-progress');
      if (p) p.hidden = false;
      apiPost('/api/model-indir', { model: mid }).then(function (d) {
        if (!d || !d.ok) {
          toast((d && d.hata) || 'İndirme başlatılamadı');
          return;
        }
        toast('İndirme başladı');
        var timer = setInterval(function () {
          apiGet('/api/model-indir/durum').then(function (s) {
            var fill = $('setup-bar-fill');
            if (fill && s) fill.style.width = (s.yuzde || 0) + '%';
            var not = $('setup-progress-note');
            if (not && s) {
              not.textContent = (s.model || mid) + ' · %' + (s.yuzde || 0)
                + ' (' + (s.mb || 0) + '/' + (s.toplam_mb || 0) + ' MB)'
                + (s.hata ? (' · HATA: ' + s.hata) : '');
            }
            if (s && (s.bitti || s.hata)) {
              clearInterval(timer);
              if (s.bitti) toast('Model indirildi');
            }
          }).catch(function () { clearInterval(timer); });
        }, 1200);
      }).catch(function (e) { toast('İndirme hatası: ' + e.message); });
    }

    if ($('btn-ustup')) $('btn-ustup').addEventListener('click', ustupDegistir);
    if ($('btn-sistem')) $('btn-sistem').addEventListener('click', setupAc);
    if ($('btn-model-sec')) $('btn-model-sec').addEventListener('click', setupAc);
    if ($('btn-setup-oto')) $('btn-setup-oto').addEventListener('click', function () {
      modelKur('');
    });
    if ($('setup-models')) $('setup-models').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('.m-btn') : null;
      if (!btn) return;
      modelKur(btn.getAttribute('data-model'));
    });
    if ($('btn-setup-indir')) $('btn-setup-indir').addEventListener('click', setupIndir);
    if ($('btn-setup-basar')) $('btn-setup-basar').addEventListener('click', function () {
      try { localStorage.setItem('jarvis_setup_done', '1'); } catch (e) {}
      setupKapat();
    });
    // Ilk acilis: sistem taramasi ekrani bir kez gosterilir
    try {
      if (!localStorage.getItem('jarvis_setup_done')) setupAc();
    } catch (e) { setupAc(); }
    if ($('btn-web')) $('btn-web').addEventListener('click', function () {
      toggleDrawer($('web-drawer'), $('btn-web'));
      brDurum();
      if (window.__brTimer) clearInterval(window.__brTimer);
      window.__brTimer = setInterval(brDurum, 2000);
    });
    if ($('btn-web-close')) $('btn-web-close').addEventListener('click', function () {
      $('web-drawer').hidden = true;
      $('btn-web').setAttribute('aria-expanded', 'false');
      if (window.__brTimer) { clearInterval(window.__brTimer); window.__brTimer = 0; }
    });
    if ($('btn-br-ac')) $('btn-br-ac').addEventListener('click', brAc);
    if ($('btn-br-yenile')) $('btn-br-yenile').addEventListener('click', brDurum);
    if ($('btn-br-kapat')) $('btn-br-kapat').addEventListener('click', brKapat);
    if ($('btn-kontrol')) $('btn-kontrol').addEventListener('click', function () {
      toggleDrawer($('ctl-drawer'), $('btn-kontrol'));
      ctlDurum();
      if (window.__ctlTimer) clearInterval(window.__ctlTimer);
      window.__ctlTimer = setInterval(ctlDurum, 1500);
    });
    if ($('btn-ctl-close')) $('btn-ctl-close').addEventListener('click', function () {
      $('ctl-drawer').hidden = true;
      $('btn-kontrol').setAttribute('aria-expanded', 'false');
      if (window.__ctlTimer) { clearInterval(window.__ctlTimer); window.__ctlTimer = 0; }
    });
    if ($('btn-ctl-toggle')) $('btn-ctl-toggle').addEventListener('click', function () {
      apiPost('/api/kontrol/aktif', { tus: 'ac' }).then(function () { return ctlDurum(); });
    });
    if ($('btn-ctl-stop')) $('btn-ctl-stop').addEventListener('click', function () {
      apiPost('/api/kontrol/aktif', { tus: 'kapat' }).then(function () {
        toast('Kontrol kapatıldı');
        return ctlDurum();
      });
    });
    if ($('btn-ctl-yaz')) $('btn-ctl-yaz').addEventListener('click', function () {
      var yazi = ($('ctl-text') && $('ctl-text').value) || '';
      apiPost('/api/kontrol/yaz', { metin: yazi }).then(function (d) {
        if (!d || !d.ok) toast((d && d.not) || 'Yazılamadı');
        return ctlDurum();
      }).catch(function (e) { toast('Hata: ' + e.message); });
    });
    if ($('btn-ctl-enter')) $('btn-ctl-enter').addEventListener('click', function () {
      apiPost('/api/kontrol/tus', { tus: 'enter' }).then(function () { return ctlDurum(); });
    });
    if ($('btn-web-go')) $('btn-web-go').addEventListener('click', webAra);
    if ($('btn-web-dl')) $('btn-web-dl').addEventListener('click', webIndir);
    if ($('web-url')) $('web-url').addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); webAra(); }
    });
    if ($('btn-term')) $('btn-term').addEventListener('click', function () {
      toggleDrawer($('term-drawer'), $('btn-term'));
    });
    if ($('btn-term-close')) $('btn-term-close').addEventListener('click', function () {
      $('term-drawer').hidden = true;
      $('btn-term').setAttribute('aria-expanded', 'false');
    });
    if ($('btn-term-run')) $('btn-term-run').addEventListener('click', termCalistir);
    if ($('term-cmd')) $('term-cmd').addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { ev.preventDefault(); termCalistir(); }
    });
    if ($('sys-grid')) $('sys-grid').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('.system-card') : null;
      if (!btn) return;
      sysSecili = btn.getAttribute('data-sys') || '';
      var grid = $('sys-grid');
      var kartlar = grid ? grid.querySelectorAll('.system-card') : [];
      for (var i = 0; i < kartlar.length; i++) { kartlar[i].classList.remove('sel'); }
      btn.classList.add('sel');
      sysCalistir(sysSecili);
    });
    if ($('btn-profile')) $('btn-profile').addEventListener('click', cycleProfile);
    if (el.btnTranslator) {
      el.btnTranslator.addEventListener('click', function () {
        var aktif = !(state.translator && state.translator.aktif);
        apiPost('/api/translator/settings', { aktif: aktif }).then(function () {
          loadTranslatorState();
        }).catch(function (e) { showError('Dil katmanı değiştirilemedi: ' + e.message); });
      });
      loadTranslatorState();
    }
    $('btn-versions').addEventListener('click', function () {
      if (!fsState.selected) { toast('Once bir dosya secin'); return; }
      var box = $('ver-list');
      if (box && !box.hidden) { box.hidden = true; return; }
      loadVersions(fsState.selected);
    });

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
    else if (name === 'templates') loadTemplates();
    else if (name === 'tests') loadLastTest();
    else if (name === 'lint') runLint();
    else if (name === 'spell') runSpell();
    else if (name === 'schedule') loadSchedule();
    else if (name === 'corpus') loadCorpusStatus();
    else if (name === 'systems') loadSystems();
    else if (name === 'gorevler') loadGorevler();
    else if (name === 'saglik') loadSaglik();
  }


  // --- Saat / tarih (sistemden gercek zaman) ---
  function saatGuncelle() {
    return apiGet('/api/saat').then(function (d) {
      if (!d || !d.ok) return null;
      var s = $('meta-saat');
      if (s) { s.textContent = d.saat || '—'; s.title = (d.gun || '') + ' ' + (d.tarih || ''); }
      return d;
    }).catch(function () { return null; });
  }

  function saatBaslat() {
    saatGuncelle();
    if (window._saatTimer) clearInterval(window._saatTimer);
    window._saatTimer = setInterval(saatGuncelle, 1000);
  }

  // --- Uslup: kapali / samimi / kufurlu ---
  function ustupGoster(ayar) {
    var b = $('btn-ustup');
    if (!b || !ayar) return;
    var ad = ayar.ad || 'samimi';
    var et = ad === 'kufurlu' ? 'Kafalı' : (ad === 'kapali' ? 'Resmi' : 'Samimi');
    b.textContent = 'Uslup: ' + et;
    b.title = 'Konusma ustupu: ' + (ayar.aciklama || ad);
    b.setAttribute('data-seviye', ad);
  }

  function ustupYukle() {
    return apiGet('/api/ustup').then(function (d) {
      if (d && d.ok) ustupGoster(d.ustup);
      return d;
    }).catch(function () { return null; });
  }

  function ustupDegistir() {
    var b = $('btn-ustup');
    if (!b) return Promise.resolve();
    var su = b.getAttribute('data-seviye') || 'samimi';
    var siralar = ['kapali', 'samimi', 'kufurlu'];
    var sira = (siralar.indexOf(su) + 1) % siralar.length;
    var hedef = siralar[sira];
    return apiPost('/api/ustup', { seviye: hedef }).then(function (d) {
      if (d && d.ok) {
        ustupGoster(d.ustup);
        toast('Uslup: ' + (d.ustup.ad || hedef));
      } else {
        toast((d && d.not) || 'Uslup degistirilemedi');
      }
      return d;
    }).catch(function (e) { toast('Uslup hatasi: ' + e.message); });
  }

  // --- Tarayici paneli ---
  function webNote(metin) {
    var n = $('web-note');
    if (n) n.textContent = metin || '';
  }

  function webAra() {
    var q = (($('web-url') || {}).value || '').trim();
    var out = $('web-out');
    if (!q) { webNote('URL veya sorgu yaz.'); return Promise.resolve(); }
    webNote('Yukleniyor: ' + q);
    if (out) out.textContent = '';
    return apiGet('/api/browser?q=' + encodeURIComponent(q)).then(function (d) {
      if (!d || !d.ok) { webNote((d && (d.hata || d.not)) || 'Sayfa acilamadi.'); return d; }
      webNote(d.url + ' | ' + (d.karakter || 0) + ' karakter');
      if (out) {
        out.innerHTML = '<div class="web-ozet">' + escapeHtml(d.ozet || '') + '</div>' +
          '<pre class="web-metin">' + escapeHtml(d.metin || '') + '</pre>';
      }
      return d;
    }).catch(function (e) { webNote('Hata: ' + e.message); return null; });
  }

  function webIndir() {
    var q = (($('web-url') || {}).value || '').trim();
    if (!q) { webNote('Once adres gir.'); return Promise.resolve(); }
    webNote('Indiriliyor...');
    return apiPost('/api/browser/download', { url: q }).then(function (d) {
      if (d && d.ok) {
        webNote('Indirildi: ' + d.dosya + ' (' + Math.round((d.bayt||0)/1024) + ' KB)');
        toast('Dosya indirildi');
      } else {
        webNote((d && (d.hata || d.not)) || 'Indirme basarisiz.');
      }
      return d;
    }).catch(function (e) { webNote('Hata: ' + e.message); return null; });
  }

  // --- Terminal paneli ---
  function termNote(metin) {
    var n = $('term-note');
    if (n) n.textContent = metin || '';
  }

  function termCalistir() {
    var komut = (($('term-cmd') || {}).value || '').trim();
    var out = $('term-out');
    if (!komut) { termNote('Komut yaz.'); return Promise.resolve(); }
    termNote('Calistiriliyor: ' + komut);
    if (out) out.textContent = '$ ' + komut + '\n...';
    return apiPost('/api/terminal', { komut: komut }).then(function (d) {
      if (!d) return null;
      var metin = d.ok ? (d.cikti || '(cikti yok)') : ('Hata: ' + (d.hata || d.not || 'bilinmiyor'));
      if (out) out.textContent = '$ ' + komut + '\n' + metin;
      termNote(d.ok ? 'Calistirildi (kod ' + d.kod + ')' : 'Basarisiz');
      return d;
    }).catch(function (e) { termNote('Hata: ' + e.message); return null; });
  }

  // --- Sistem kayit defteri (ucretsiz HTTP sistemleri) ---
  var sysSecili = '';

  function sysNote(metin) {
    var n = $('sys-note');
    if (n) n.textContent = metin || '';
  }

  function loadSystems() {
    return apiGet('/api/systems').then(function (d) {
      if (!d || !d.ok) { sysNote((d && d.not) || 'Sistemler yuklenemedi.'); return d; }
      var sel = $('sys-cat');
      if (sel && sel.options.length <= 1) {
        var cats = d.kategoriler || [];
        for (var i = 0; i < cats.length; i++) {
          var opt = document.createElement('option');
          opt.value = cats[i];
          opt.textContent = cats[i];
          sel.appendChild(opt);
        }
      }
      sysNote((d.adet || 0) + ' sistem kayitli.');
      return sysCiz();
    }).catch(function () { sysNote('Sistem modulune erisilemedi.'); return null; });
  }

  function sysCiz() {
    var q = (($('sys-q') || {}).value || '').trim();
    var cat = (($('sys-cat') || {}).value || '');
    var url = '/api/systems';
    var par = [];
    if (q) par.push('q=' + encodeURIComponent(q));
    if (cat) par.push('kategori=' + encodeURIComponent(cat));
    if (par.length) url += '?' + par.join('&');
    return apiGet(url).then(function (d) {
      if (!d || !d.ok) { sysNote((d && d.not) || 'Sistemler yuklenemedi.'); return d; }
      var liste = d.sistemler || [];
      sysNote(liste.length + ' sistem gosteriliyor.');
      var grid = $('sys-grid');
      if (!grid) return d;
      var html = '';
      for (var i = 0; i < liste.length; i++) {
        var s = liste[i];
        html += '<button type="button" class="system-card" data-sys="' +
          escapeHtml(s.id || '') + '">' +
          '<div class="sc-ad">' + escapeHtml(s.ad || s.id || '') + '</div>' +
          '<div class="sc-kategori">' + escapeHtml(s.kategori || '') + '</div>' +
          '<div class="sc-not">' + escapeHtml(s.not || '') + '</div>' +
          '</button>';
      }
      if (!html) html = '<div class="system-out">Eslesen sistem yok.</div>';
      grid.innerHTML = html;
      return d;
    }).catch(function (e) { sysNote('Hata: ' + e.message); return null; });
  }

  function sysCalistir(id) {
    var sorgu = (($('sys-arg') || {}).value || '').trim();
    var out = $('sys-out');
    if (!id) return Promise.resolve();
    if (out) { out.hidden = false; out.textContent = 'Calistiriliyor: ' + id + '...'; }
    sysNote('Calistiriliyor: ' + id);
    return apiPost('/api/systems/run', { id: id, sorgu: sorgu }).then(function (d) {
      if (!d) return null;
      var metin = d.ok ? (d.cikti || '') : ('Hata: ' + (d.hata || d.not || 'bilinmiyor'));
      if (out) {
        out.hidden = false;
        out.textContent = (d.ad || id) + '\n\n' + metin +
          (d.kaynak ? '\n\nKaynak: ' + d.kaynak : '');
      }
      sysNote(d.ok ? 'Calistirildi: ' + (d.ad || id) : 'Hata: ' + (d.hata || 'bilinmiyor'));
      return d;
    }).catch(function (e) {
      if (out) { out.hidden = false; out.textContent = 'Hata: ' + e.message; }
      return null;
    });
  }

  // --- Yerel veri deposu (internetsiz arastirma) ---
  function corpusNote(metin) {
    var n = $('corpus-note');
    if (n) n.textContent = metin || '';
  }

  function loadCorpusStatus() {
    return apiGet('/api/corpus/status').then(function (d) {
      if (!d) return null;
      if (!d.ok) { corpusNote(d.not || 'Corpus kullanilamiyor.'); return d; }
      var bol = d.bolumler || {};
      var parcalar = [];
      for (var k in bol) { parcalar.push(k + ': ' + bol[k]); }
      var mb = d.bayt ? Math.round(d.bayt / 1048576) : 0;
      corpusNote('Indeks: ' + (d.belge || 0) + ' belge | ' + mb + ' MB metin' +
        (parcalar.length ? ' | ' + parcalar.join(', ') : ''));
      return d;
    }).catch(function () { corpusNote('Corpus modulune erisilemedi.'); return null; });
  }

  function corpusSearch() {
    var q = (($('corpus-q') || {}).value || '').trim();
    var sec = (($('corpus-section') || {}).value || '');
    var list = $('corpus-list');
    if (!list) return Promise.resolve();
    if (q.length < 2) { corpusNote('En az 2 karakter yaz.'); list.innerHTML = ''; return Promise.resolve(); }
    corpusNote('Araniyor...');
    return apiGet('/api/corpus/search?q=' + encodeURIComponent(q) +
      '&section=' + encodeURIComponent(sec) + '&limit=15').then(function (d) {
        if (!d || !d.ok) { corpusNote((d && d.not) || 'Arama basarisiz.'); list.innerHTML = ''; return d; }
        var sonuc = d.sonuclar || [];
        corpusNote(sonuc.length + ' sonuc bulundu.');
        var html = '';
        for (var i = 0; i < sonuc.length; i++) {
          var s = sonuc[i];
          html += '<div class="corpus-item"><div class="corpus-head">' +
            '<span class="corpus-bolum">' + escapeHtml(s.bolum || '') + '</span>' +
            '<span class="corpus-baslik">' + escapeHtml(s.baslik || '') + '</span></div>' +
            '<div class="corpus-alinti">' + escapeHtml(s.alinti || '') + '</div></div>';
        }
        if (!html) html = '<div class="corpus-item"><div class="corpus-alinti">Sonuc yok.</div></div>';
        list.innerHTML = html;
        return d;
      }).catch(function (e) { corpusNote('Arama hatasi: ' + e.message); return null; });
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

  // ===== FAZ2-BOLUM =====
  // Sablonlar, testler, kod denetleyici, yazim denetimi,
  // zamanlayici, enerji profili ve surum gecmisi

  var PROFILE_DEFAULTS = [
    { id: 'pil', label: 'Pil' },
    { id: 'balanced', label: 'Dengeli' },
    { id: 'max', label: 'Maksimum' }
  ];

  var profileState = {
    profile: 'balanced',
    ctx: 0,
    options: [],
    orb: 'off',
    worker: 'active'
  };

  function profileLabel(id) {
    for (var i = 0; i < PROFILE_DEFAULTS.length; i++) {
      if (PROFILE_DEFAULTS[i].id === id) return PROFILE_DEFAULTS[i].label;
    }
    return id || '-';
  }

  // --- Dil katmani (ceviri) -------------------------------------------
  function loadTranslatorState() {
    return apiGet('/api/translator/status').then(function (d) {
      if (!d) return null;
      state.translator = d;
      var b = el.btnTranslator;
      if (b) {
        b.textContent = d.aktif ? 'Dil: TR→EN' : 'Dil: kapalı';
        b.classList.toggle('active', !!d.aktif);
        b.title = d.aktif
          ? 'Dil katmanı açık: mesajın ' + (d.dil_sayisi || '157') + ' dil tespitiyle algılanır, ' +
            'modele İngilizce gönderilir, cevap özgün diline geri çevrilir. Tıklayarak kapat.'
          : 'Dil katmanı kapalı: mesaj doğrudan modele gider. Tıklayarak aç.';
      }
      return d;
    }).catch(function () { return null; });
  }

  function updateProfileButton() {
    var b = $('btn-profile');
    if (!b) return;
    var label = profileLabel(profileState.profile);
    for (var i = 0; i < profileState.options.length; i++) {
      if (profileState.options[i].id === profileState.profile && profileState.options[i].label) {
        label = profileState.options[i].label;
      }
    }
    b.textContent = label;
    b.title = 'Enerji profili: ' + label +
      (profileState.ctx ? ' (' + fmtCtx(profileState.ctx) + ' baglam)' : '');
  }

  function applyProfileState(d) {
    if (!d) return;
    if (d.profile) profileState.profile = d.profile;
    if (d.ctx != null) profileState.ctx = d.ctx;
    if (d.options && d.options.length) profileState.options = d.options;
    if (d.orb) {
      profileState.orb = d.orb;
      try { localStorage.setItem('jarvis.orb', d.orb); } catch (e) { /* yoksay */ }
    }
    if (d.worker) profileState.worker = d.worker;
    updateProfileButton();
  }

  // GET /api/profile
  function loadProfile() {
    return apiGet('/api/profile').then(function (d) {
      applyProfileState(d);
      return d;
    }).catch(function () { return null; });
  }

  // POST /api/profile
  function applyProfile(id) {
    return apiPost('/api/profile', { profile: id }).then(function (d) {
      applyProfileState(d);
      toast('Enerji profili: ' + profileLabel(profileState.profile));
      return d;
    }).catch(function (e) {
      toast('Profil degistirilemedi: ' + e.message);
    });
  }

  function cycleProfile() {
    var ids = [];
    for (var i = 0; i < profileState.options.length; i++) ids.push(profileState.options[i].id);
    if (!ids.length) {
      for (var k = 0; k < PROFILE_DEFAULTS.length; k++) ids.push(PROFILE_DEFAULTS[k].id);
    }
    var idx = 0;
    for (var m = 0; m < ids.length; m++) { if (ids[m] === profileState.profile) idx = m; }
    applyProfile(ids[(idx + 1) % ids.length]);
  }

  // --- Sablonlar ---
  var templatesCache = [];
  var templatesSel = '';

  function loadTemplates() {
    var list = $('tmpl-list');
    if (!list) return Promise.resolve();
    $('tmpl-note').textContent = 'Yukleniyor...';
    return apiGet('/api/templates').then(function (d) {
      templatesCache = (d && d.items) || [];
      $('tmpl-note').textContent = templatesCache.length + ' sablon bulundu';
      renderTemplates(templatesCache);
    }).catch(function (e) {
      $('tmpl-note').textContent = 'Sablonlar okunamadi: ' + e.message;
      renderTemplates([]);
    });
  }

  function renderTemplates(items) {
    var list = $('tmpl-list');
    if (!list) return;
    list.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Sablon bulunamadi.';
      list.appendChild(empty);
      return;
    }
    items.forEach(function (t) {
      var item = document.createElement('div');
      item.className = 'tmpl-item';
      item.setAttribute('data-template', t.id || '');

      var head = document.createElement('div');
      head.className = 'item-head';
      var name = document.createElement('span');
      name.className = 'tmpl-name';
      name.textContent = t.name || t.id;
      var id = document.createElement('span');
      id.className = 'item-time';
      id.textContent = t.id;
      head.appendChild(name);
      head.appendChild(id);

      var desc = document.createElement('div');
      desc.className = 'tmpl-desc';
      desc.textContent = t.desc || '';

      var files = document.createElement('div');
      files.className = 'tmpl-files';
      files.textContent = (t.files || []).join(', ');

      var use = document.createElement('button');
      use.type = 'button';
      use.className = 'ghost-btn small';
      use.textContent = 'Kur';
      use.addEventListener('click', function (ev) {
        ev.stopPropagation();
        scaffoldTemplate(t);
      });

      item.addEventListener('click', function () { selectTemplate(t.id); });

      item.appendChild(head);
      item.appendChild(desc);
      item.appendChild(files);
      item.appendChild(use);
      list.appendChild(item);
    });
    selectTemplate(templatesSel);
  }

  function selectTemplate(id) {
    templatesSel = id || '';
    var items = document.querySelectorAll('#tmpl-list .tmpl-item');
    for (var i = 0; i < items.length; i++) {
      items[i].classList.toggle('active', items[i].getAttribute('data-template') === templatesSel);
    }
  }

  // POST /api/templates/scaffold
  function scaffoldTemplate(t) {
    var tmpl = t && t.id ? t.id : '';
    if (!tmpl) { toast('Sablon secilmedi'); return Promise.resolve(); }
    var name = ($('tmpl-name') ? $('tmpl-name').value : '').trim() || tmpl;
    var folder = ($('tmpl-folder') ? $('tmpl-folder').value : '').trim() || tmpl;
    return apiPost('/api/templates/scaffold', {
      template: tmpl,
      name: name,
      folder: folder
    }).then(function (r) {
      if (!r || !r.ok) { toast((r && r.error) || 'Sablon kurulamadi'); return r; }
      $('tmpl-note').textContent = 'Kuruldu: ' + (r.path || folder);
      toast('Sablon kuruldu: ' + (r.path || folder));
      return r;
    }).catch(function (e) {
      toast('Sablon kurulamadi: ' + e.message);
    });
  }

  // --- Testler ---
  var testJob = { id: '', timer: 0, running: false };

  // Sekme acildiginda son test sonucunu gosterir; YENI calistirma yapmaz.
  function loadLastTest() {
    var box = $('test-summary');
    if (!box) return;
    apiGet('/api/tests/result').then(function (d) {
      if (d && d.done) { renderTestResult(d); return; }
      $('test-note').textContent = 'Henuz test calistirilmadi. Calistirmak icin "Testleri Calistir" tusuna basin.';
    }).catch(function () {
      $('test-note').textContent = 'Son test sonucu alinamadi.';
    });
  }

  // POST /api/tests/run (onay gerekir)
  function runTests() {
    var box = $('test-summary');
    if (!box) return;
    var path = ($('test-path') ? $('test-path').value : '').trim() || '.';
    $('test-note').textContent = 'Calistiriliyor...';
    box.innerHTML = '';
    $('test-output').textContent = '';
    apiPost('/api/tests/run', { path: path }).then(function (r) {
      var card = null;
      if (r && r.approval_card) card = r.approval_card;
      else if (r && r.approval_id) card = { id: r.approval_id };
      if (card) renderCommandCard(card);
      if (r && r.done) { renderTestResult(r); return r; }
      var jobId = '';
      if (r) jobId = r.job_id || r.job || r.test_id || r.approval_id || '';
      if (jobId) pollTestResult(jobId);
      else $('test-note').textContent = (r && r.message) || 'Onay bekleniyor.';
      return r;
    }).catch(function (e) {
      $('test-note').textContent = 'Test calistirilamadi: ' + e.message;
    });
  }

  // GET /api/tests/result?job=<id>
  function pollTestResult(jobId) {
    if (testJob.timer) clearTimeout(testJob.timer);
    testJob.id = jobId;
    testJob.running = true;
    function tick() {
      apiGet('/api/tests/result?job=' + encodeURIComponent(jobId)).then(function (d) {
        if (!d || !d.done) {
          testJob.timer = setTimeout(tick, 1200);
          return;
        }
        testJob.running = false;
        renderTestResult(d);
      }).catch(function (e) {
        testJob.running = false;
        $('test-note').textContent = 'Test sonucu alinamadi: ' + e.message;
      });
    }
    tick();
  }

  function renderTestResult(d) {
    var box = $('test-summary');
    var out = $('test-output');
    if (!box || !d) return;
    box.innerHTML = '';
    var line = document.createElement('div');
    line.className = 'test-sum-line';
    var passed = document.createElement('span');
    passed.className = 'test-sum-pass';
    passed.textContent = (d.passed != null ? d.passed : 0) + ' passed';
    var failed = document.createElement('span');
    failed.className = 'test-sum-fail';
    failed.textContent = (d.failed != null ? d.failed : 0) + ' failed';
    var errors = document.createElement('span');
    errors.className = 'test-sum-err';
    errors.textContent = (d.errors != null ? d.errors : 0) + ' errors';
    var sum = document.createElement('span');
    sum.className = 'test-sum-text';
    sum.textContent = d.summary || '';
    line.appendChild(passed);
    line.appendChild(failed);
    line.appendChild(errors);
    line.appendChild(sum);
    box.appendChild(line);
    if (out) out.textContent = d.output || '(cikti yok)';
    $('test-note').textContent = 'Test bitti.';
  }

  // --- Kod denetleyici ---
  var LINT_KINDS = {
    unused_import: 'Kullanilmayan import',
    missing_import: 'Eksik import',
    circular_import: 'Dongusel import',
    duplicate_import: 'Tekrarli import'
  };

  function lintKindLabel(kind) {
    return LINT_KINDS[kind] || kind || 'Bulgu';
  }

  // GET /api/lint?path=.
  function runLint() {
    var list = $('lint-list');
    if (!list) return;
    var path = ($('lint-path') ? $('lint-path').value : '').trim() || '.';
    $('lint-note').textContent = 'Taraniyor...';
    list.innerHTML = '';
    apiGet('/api/lint?path=' + encodeURIComponent(path)).then(function (d) {
      if (!d || !d.ok) {
        $('lint-note').textContent = (d && d.error) || 'Denetleme basarisiz.';
        return;
      }
      renderLint(d);
    }).catch(function (e) {
      $('lint-note').textContent = 'Denetleme hatasi: ' + e.message;
    });
  }

  function renderLint(d) {
    var list = $('lint-list');
    if (!list) return;
    list.innerHTML = '';
    var issues = (d && d.issues) || [];
    var sum = (d && d.summary) || {};
    $('lint-note').textContent = (sum.files || 0) + ' dosya tarandi, ' + issues.length + ' bulgu';
    if (!issues.length) {
      var ok = document.createElement('div');
      ok.className = 'empty-note';
      ok.textContent = 'Sorun bulunamadi.';
      list.appendChild(ok);
      return;
    }
    issues.forEach(function (it) {
      var row = document.createElement('div');
      row.className = 'lint-row';
      var kind = document.createElement('span');
      kind.className = 'lint-kind';
      kind.setAttribute('data-kind', it.kind || '');
      kind.textContent = lintKindLabel(it.kind);
      var file = document.createElement('span');
      file.className = 'lint-file';
      file.textContent = it.file + ':' + it.line;
      var msg = document.createElement('span');
      msg.className = 'lint-msg';
      msg.textContent = it.msg || '';
      row.appendChild(kind);
      row.appendChild(file);
      row.appendChild(msg);
      list.appendChild(row);
    });
  }

  // --- Yazim denetimi ---
  // POST /api/spellcheck
  function runSpell() {
    var list = $('spell-list');
    if (!list) return;
    var text = ($('spell-text') ? $('spell-text').value : '') || '';
    if (!text.trim()) { $('spell-note').textContent = 'Denetlenecek metin yok'; return; }
    $('spell-note').textContent = 'Denetleniyor...';
    list.innerHTML = '';
    apiPost('/api/spellcheck', { text: text }).then(function (d) {
      if (!d || !d.ok) {
        $('spell-note').textContent = (d && d.error) || 'Yazim denetimi basarisiz.';
        return;
      }
      renderSpell(d);
    }).catch(function (e) {
      $('spell-note').textContent = 'Yazim hatasi: ' + e.message;
    });
  }

  function renderSpell(d) {
    var list = $('spell-list');
    if (!list) return;
    list.innerHTML = '';
    var issues = (d && d.issues) || [];
    $('spell-note').textContent = (d.checked != null ? d.checked : 0) + ' kelime kontrol edildi, ' +
      (d.count != null ? d.count : issues.length) + ' sorun';
    if (!issues.length) {
      var ok = document.createElement('div');
      ok.className = 'empty-note';
      ok.textContent = 'Yazim hatasi bulunamadi.';
      list.appendChild(ok);
      return;
    }
    issues.forEach(function (it) {
      var item = document.createElement('div');
      item.className = 'spell-item';
      var word = document.createElement('span');
      word.className = 'spell-word';
      word.textContent = it.word || '';
      var fix = document.createElement('span');
      fix.className = 'spell-fix';
      fix.textContent = it.suggestion || '';
      var kind = document.createElement('span');
      kind.className = 'spell-kind';
      kind.textContent = it.kind || '';
      item.appendChild(word);
      item.appendChild(fix);
      item.appendChild(kind);
      list.appendChild(item);
    });
  }

  // --- Zamanlayici ---
  var SCHED_ACTIONS = {
    backup_workspace: 'Calisma alani yedegi',
    daily_report: 'Gunluk rapor',
    log_disk: 'Disk logu',
    cleanup_versions: 'Surum temizligi'
  };

  function schedActionLabel(action) {
    return SCHED_ACTIONS[action] || action || '-';
  }

  // GET /api/scheduler
  function loadSchedule() {
    var list = $('sched-list');
    if (!list) return Promise.resolve();
    return apiGet('/api/scheduler').then(function (d) {
      renderSchedule((d && d.items) || []);
    }).catch(function () { renderSchedule([]); });
  }

  function renderSchedule(items) {
    var list = $('sched-list');
    if (!list) return;
    list.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Zamanlanmis gorev yok.';
      list.appendChild(empty);
      return;
    }
    items.forEach(function (s) {
      var row = document.createElement('div');
      row.className = 'sched-item';
      var main = document.createElement('div');
      main.className = 'sched-main';
      var name = document.createElement('span');
      name.className = 'sched-name';
      name.textContent = s.name || s.id;
      var meta = document.createElement('span');
      meta.className = 'sched-meta';
      meta.textContent = schedActionLabel(s.action) + ' - ' + s.interval_min + ' dk' +
        (s.next_run ? ' - sonraki ' + fmtTime(s.next_run) : '');
      main.appendChild(name);
      main.appendChild(meta);
      var on = document.createElement('span');
      on.className = 'sched-on';
      on.textContent = s.enabled ? 'Acik' : 'Kapali';
      var del = document.createElement('button');
      del.type = 'button';
      del.className = 'ghost-btn small danger';
      del.textContent = 'Sil';
      del.addEventListener('click', function () { removeSchedule(s.id); });
      row.appendChild(main);
      row.appendChild(on);
      row.appendChild(del);
      list.appendChild(row);
    });
  }

  // POST /api/scheduler/add
  function addSchedule() {
    var name = ($('sched-name') ? $('sched-name').value : '').trim();
    var action = $('sched-action') ? $('sched-action').value : 'backup_workspace';
    var args = ($('sched-args') ? $('sched-args').value : '').trim();
    var interval = parseInt($('sched-interval') ? $('sched-interval').value : '360', 10);
    if (!name) { toast('Gorev adi gerekli'); return; }
    if (!interval || interval < 1) { toast('Aralik (dakika) gerekli'); return; }
    apiPost('/api/scheduler/add', {
      name: name,
      interval_min: interval,
      action: action,
      args: args
    }).then(function (r) {
      if (!r || !r.ok) { toast((r && r.error) || 'Gorev eklenemedi'); return; }
      toast('Gorev eklendi');
      $('sched-name').value = '';
      loadSchedule();
    }).catch(function (e) {
      toast('Gorev eklenemedi: ' + e.message);
    });
  }

  // POST /api/scheduler/remove
  function removeSchedule(id) {
    apiPost('/api/scheduler/remove', { id: id }).then(function (r) {
      toast(r && r.ok ? 'Gorev silindi' : 'Gorev silinemedi');
      loadSchedule();
    }).catch(function (e) {
      toast('Gorev silinemedi: ' + e.message);
    });
  }

  // --- Surum gecmisi ---
  // GET /api/versions?path=<tam dosya yolu>
  function loadVersions(path) {
    var box = $('ver-list');
    if (!box || !path) return Promise.resolve();
    box.hidden = false;
    box.innerHTML = '';
    return apiGet('/api/versions?path=' + encodeURIComponent(path)).then(function (d) {
      renderVersions((d && d.items) || [], path, d && d.count);
    }).catch(function (e) {
      var err = document.createElement('div');
      err.className = 'empty-note';
      err.textContent = 'Surumler okunamadi: ' + e.message;
      box.appendChild(err);
    });
  }

  function renderVersions(items, path, count) {
    var box = $('ver-list');
    if (!box) return;
    box.innerHTML = '';
    if (!items.length) {
      var empty = document.createElement('div');
      empty.className = 'empty-note';
      empty.textContent = 'Surum bulunamadi.';
      box.appendChild(empty);
      return;
    }
    items.forEach(function (v) {
      var row = document.createElement('div');
      row.className = 'ver-item';
      var id = document.createElement('span');
      id.className = 'ver-id';
      id.textContent = v.id;
      var meta = document.createElement('span');
      meta.className = 'ver-meta';
      meta.textContent = fmtTime(v.ts) + (v.size ? ' - ' + fsFormatSize(v.size) : '');
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'ghost-btn small';
      btn.textContent = 'Geri al';
      btn.addEventListener('click', function () { restoreVersion(path, v.id); });
      row.appendChild(id);
      row.appendChild(meta);
      row.appendChild(btn);
      box.appendChild(row);
    });
    if (count != null) {
      var note = document.createElement('div');
      note.className = 'ver-count';
      note.textContent = count + ' surum';
      box.appendChild(note);
    }
  }

  // POST /api/versions/restore (onay gerekir)
  function restoreVersion(path, version) {
    return apiPost('/api/versions/restore', { path: path, version: version }).then(function (r) {
      var card = null;
      if (r && r.approval_card) card = r.approval_card;
      else if (r && r.approval_id) card = { id: r.approval_id };
      if (card) renderCommandCard(card);
      else toast((r && r.error) || 'Geri alma istegi gonderildi');
      return r;
    }).catch(function (e) {
      toast('Geri alma basarisiz: ' + e.message);
    });
  }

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
    loadProfile();

    // Gercek saat ve konusma ustupu
    saatBaslat();
    ustupYukle();

    // v1.13 arayuz baglantilari: komut paleti, oneri cipleri, gorevler, saglik
    if ($("btn-palette")) $("btn-palette").addEventListener("click", paletAc);
    if ($("palette")) $("palette").addEventListener("click", function (ev) {
      if (ev.target === this) paletKapat();
    });
    if ($("palette-q")) {
      $("palette-q").addEventListener("input", function () { paletCiz(this.value); });
      $("palette-q").addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") { paletKapat(); return; }
        if (ev.key === "ArrowDown") { ev.preventDefault(); paletSecili = Math.min(paletSecili + 1, paletVeri.length - 1); paletIsaretle(); return; }
        if (ev.key === "ArrowUp") { ev.preventDefault(); paletSecili = Math.max(paletSecili - 1, 0); paletIsaretle(); return; }
        if (ev.key === "Enter") { ev.preventDefault(); paletCalistir(paletVeri[paletSecili]); }
      });
    }
    if ($("palette-list")) $("palette-list").addEventListener("click", function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest(".palette-item") : null;
      if (!b) return;
      paletCalistir(paletVeri[parseInt(b.getAttribute("data-i"), 10)]);
    });
    if ($("suggestions")) $("suggestions").addEventListener("click", function (ev) {
      var b = ev.target && ev.target.closest ? ev.target.closest(".sug-chip") : null;
      if (!b) return;
      send(b.getAttribute("data-sug") || b.textContent);
    });
    if ($("btn-todo-add")) $("btn-todo-add").addEventListener("click", function () {
      var v = $("todo-input");
      if (!v || !v.value.trim()) return;
      apiPost("/api/todos", { metin: v.value.trim() }).then(function () {
        v.value = "";
        loadGorevler();
      });
    });
    if ($("todo-list")) $("todo-list").addEventListener("click", function (ev) {
      var t = ev.target && ev.target.closest ? ev.target.closest("[data-todo]") : null;
      if (t) {
        apiPost("/api/todos/tamamla", { kimlik: t.getAttribute("data-todo") }).then(loadGorevler);
        return;
      }
      var d = ev.target && ev.target.closest ? ev.target.closest("[data-todo-del]") : null;
      if (d) apiPost("/api/todos/sil", { kimlik: d.getAttribute("data-todo-del") }).then(loadGorevler);
    });
    if ($("btn-not-add")) $("btn-not-add").addEventListener("click", function () {
      var b = $("not-title");
      var c = $("not-body");
      apiPost("/api/notlar", { baslik: b ? b.value : "", icerik: c ? c.value : "" }).then(function () {
        if (b) b.value = "";
        if (c) c.value = "";
        loadGorevler();
      });
    });
    if ($("btn-saglik-refresh")) $("btn-saglik-refresh").addEventListener("click", loadSaglik);
    document.addEventListener("keydown", function (ev) {
      if ((ev.ctrlKey || ev.metaKey) && (ev.key === "k" || ev.key === "K")) {
        ev.preventDefault();
        paletAc();
      }
    });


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

  // =========================================================
  // v1.13 - Konusma Ani Motoru arayuzu
  // =========================================================
  var paletVeri = [];
  var paletSecili = 0;

  function gosterOneriler(liste) {
    var kutu = $("suggestions");
    if (!kutu) return;
    var liste2 = liste || [];
    if (!liste2.length) { kutu.hidden = true; kutu.innerHTML = ""; return; }
    var html = "";
    for (var i = 0; i < liste2.length; i++) {
      html += "<button type=\"button\" class=\"sug-chip\" data-sug=\"" +
        escapeHtml(liste2[i]) + "\">" + escapeHtml(liste2[i]) + "</button>";
    }
    kutu.innerHTML = html;
    kutu.hidden = false;
  }

  function ilerlemeGoster(metin, gorunur) {
    var bar = $("chat-progress");
    var txt = $("chat-progress-text");
    if (!bar) return;
    bar.hidden = !gorunur;
    if (txt && metin) txt.textContent = metin;
  }

  function paletAc() {
    var p = $("palette");
    if (!p) return;
    p.hidden = false;
    var q = $("palette-q");
    if (q) { q.value = ""; q.focus(); }
    paletCiz("");
  }

  function paletKapat() {
    var p = $("palette");
    if (p) p.hidden = true;
  }

  function paletIsaretle() {
    var items = document.querySelectorAll("#palette-list .palette-item");
    for (var i = 0; i < items.length; i++) {
      items[i].classList.toggle("sel", i === paletSecili);
    }
    if (items[paletSecili]) items[paletSecili].scrollIntoView({ block: "nearest" });
  }

  function paletCiz(q) {
    var kutu = $("palette-list");
    if (!kutu) return;
    apiGet("/api/komut-paleti?q=" + encodeURIComponent(q || "")).then(function (d) {
      if (!d || !d.ok) { kutu.innerHTML = "<div class=\"palette-empty\">Sonuc yok.</div>"; return; }
      paletVeri = d.liste || [];
      if (!paletVeri.length) { kutu.innerHTML = "<div class=\"palette-empty\">Eslesme yok.</div>"; return; }
      var html = "";
      for (var i = 0; i < paletVeri.length; i++) {
        var o = paletVeri[i];
        var etiket = o.tur === "sistem" ? "Sistem" : (o.tur === "sablon" ? "Sablon" : "Arac");
        var alt = o.aciklama || o.not || o.kategori || "";
        html += "<button type=\"button\" class=\"palette-item\" data-i=\"" + i + "\" role=\"option\">" +
          "<span class=\"pi-tur\">" + etiket + "</span>" +
          "<span class=\"pi-ad\">" + escapeHtml(o.ad || o.id || "") + "</span>" +
          "<span class=\"pi-alt\">" + escapeHtml(alt) + "</span></button>";
      }
      kutu.innerHTML = html;
      paletSecili = 0;
      paletIsaretle();
    }).catch(function (e) {
      kutu.innerHTML = "<div class=\"palette-empty\">Hata: " + escapeHtml(e.message) + "</div>";
    });
  }

  function paletCalistir(o) {
    if (!o) return;
    paletKapat();
    if (o.tur === "sistem") {
      send("SYS " + o.id + " calistir: " + (o.ad || o.id));
      return;
    }
    if (o.tur === "sablon") {
      send(o.metin || o.ad);
      return;
    }
    var yol = o.yol || "";
    if (yol === "/api/saglik") {
      showToolTab("saglik");
      toggleDrawer($("tools-drawer"), $("btn-tools"));
      loadSaglik();
    } else if (yol === "/api/systems") {
      showToolTab("systems");
      toggleDrawer($("tools-drawer"), $("btn-tools"));
      loadSystems();
    } else if (yol === "/api/browser") {
      toggleDrawer($("web-drawer"), $("btn-web"));
    } else if (yol === "/api/terminal") {
      toggleDrawer($("term-drawer"), $("btn-term"));
    } else if (yol === "/api/hesap" || yol === "/api/niyet") {
      var h = $("chat-input");
      if (h) h.focus();
    }
  }

  function loadGorevler() {
    apiGet("/api/todos").then(function (d) {
      var kutu = $("todo-list");
      if (!kutu) return;
      if (!d || !d.ok) { kutu.innerHTML = ""; return; }
      var html = "";
      for (var i = 0; i < d.liste.length; i++) {
        var t = d.liste[i];
        html += "<div class=\"todo-item" + (t.durum === "tamamlandi" ? " bitti" : "") + "\">" +
          "<button type=\"button\" class=\"tick\" data-todo=\"" + escapeHtml(String(t.id)) + "\">" +
          (t.durum === "tamamlandi" ? "✓" : "○") + "</button>" +
          "<span class=\"todo-text\">" + escapeHtml(t.metin) + "</span>" +
          "<button type=\"button\" class=\"del\" data-todo-del=\"" + escapeHtml(String(t.id)) + "\">Sil</button>" +
          "</div>";
      }
      if (!html) html = "<div class=\"tool-note\">Liste bos.</div>";
      kutu.innerHTML = html;
    });
    apiGet("/api/notlar").then(function (d) {
      var kutu = $("not-list");
      if (!kutu) return;
      if (!d || !d.ok) { kutu.innerHTML = ""; return; }
      var html = "";
      for (var i = 0; i < d.liste.length; i++) {
        var n = d.liste[i];
        html += "<div class=\"not-item\"><b>" + escapeHtml(n.baslik || "(not)") + "</b>" +
          "<span>" + escapeHtml((n.icerik || "").slice(0, 160)) + "</span></div>";
      }
      if (!html) html = "<div class=\"tool-note\">Not yok.</div>";
      kutu.innerHTML = html;
    });
  }

  function loadSaglik() {
    var kutu = $("health-list");
    var not = $("saglik-note");
    if (not) not.textContent = "kontrol ediliyor…";
    apiGet("/api/saglik").then(function (d) {
      if (!kutu) return;
      if (!d || !d.ok) { kutu.innerHTML = "<div class=\"tool-note\">Rapor alinamadi.</div>"; return; }
      if (not) not.textContent = d.ozet || "";
      var alt = d.alt || {};
      var html = "";
      for (var k in alt) {
        if (!Object.prototype.hasOwnProperty.call(alt, k)) continue;
        var v = alt[k] || {};
        html += "<div class=\"health-row " + (v.ok ? "ok" : "bad") + "\">" +
          "<span class=\"h-dot\"></span><span class=\"h-ad\">" + escapeHtml(k) + "</span>" +
          "<span class=\"h-detay\">" + escapeHtml(v.detay || "") + "</span></div>";
      }
      var on = d.oneri || [];
      if (on.length) {
        html += "<div class=\"health-oneri\">";
        for (var i = 0; i < on.length; i++) {
          html += "<div class=\"h-oneri\"><b>" + escapeHtml(on[i].ad) + "</b> — " +
            escapeHtml(on[i].eylem) + "</div>";
        }
        html += "</div>";
      }
      kutu.innerHTML = html;
    }).catch(function (e) {
      if (not) not.textContent = "Hata: " + e.message;
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
