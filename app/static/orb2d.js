/* =========================================================
   JarvisOrb2D - WebGL'siz Canvas2D yedek motoru
   OpenGL 3.0 desteklemeyen eski ekran kartlarinda (ornegin
   Sandy Bridge entegre GPU) 3B cekirdek yerine bu 2D motor
   devreye girer. Ayni API: setState/setEnergy/setSpeaking/pulse.
   ========================================================= */
(function () {
  'use strict';

  var PALETTES = {
    idle:      { core: '#150a20', surface: '#1f6feb', accent: '#54d7ff', rim: '#a8ecff', glow: '#2b7fff' },
    listening: { core: '#052a12', surface: '#17b45c', accent: '#86ffb0', rim: '#ccffe0', glow: '#2ee27a' },
    thinking:  { core: '#2a073f', surface: '#7b3ff2', accent: '#ffb547', rim: '#d6b6ff', glow: '#8b5cf6' },
    speaking:  { core: '#3a0a3b', surface: '#e935b8', accent: '#2ee6ff', rim: '#ffb3f2', glow: '#f04bd6' }
  };

  var canvas = null, ctx = null, rafId = 0, alive = false;
  var mode = 'idle', energy = 0, speaking = false, pulseAt = -99;
  var particles = [], waves = [];
  var W = 0, H = 0, DPR = 1, CX = 0, CY = 0, R = 0;
  var last = 0, start = 0;
  var reduceMotion = false;

  function hex(c) {
    c = c.replace('#', '');
    return [parseInt(c.slice(0, 2), 16), parseInt(c.slice(2, 4), 16), parseInt(c.slice(4, 6), 16)];
  }
  function rgba(c, a) {
    var v = hex(c);
    return 'rgba(' + v[0] + ',' + v[1] + ',' + v[2] + ',' + a + ')';
  }
  function rnd(a, b) { return a + Math.random() * (b - a); }

  function buildParticles() {
    particles = [];
    var n = 90;
    for (var i = 0; i < n; i++) {
      particles.push({
        a: Math.random() * Math.PI * 2,
        r: rnd(0.55, 1.45),
        s: rnd(0.05, 0.32) * (Math.random() < 0.5 ? -1 : 1),
        z: rnd(0.25, 1),
        p: rnd(0, 6.28),
        sz: rnd(0.6, 2.1)
      });
    }
  }

  function resize() {
    if (!canvas) return;
    var rect = canvas.getBoundingClientRect();
    // Yazilim-render'da (zayif iGPU) dolgu maliyeti piksel sayisiyla
    // olcekili ve tuvalin arka plan deposu devicePixelRatio ile buyuyor.
    // Yarim cozunurluk = ~4 kat az is; gorsel yumusak oldugu icin fark edilmez.
    DPR = 0.5;
    W = Math.max(1, Math.round(rect.width || window.innerWidth));
    H = Math.max(1, Math.round(rect.height || window.innerHeight));
    canvas.width = Math.round(W * DPR);
    canvas.height = Math.round(H * DPR);
    if (ctx) ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    CX = W / 2; CY = H / 2;
    R = Math.min(W, H) * 0.30;
    buildParticles();
  }

  function onResize() { resize(); }
  function onVisibility() {
    if (document.hidden) {
      if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
    } else if (alive && !rafId) {
      last = performance.now();
      rafId = requestAnimationFrame(frame);
    }
  }

  function draw(now) {
    var t = now / 1000;
    var dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
    last = now;
    var pal = PALETTES[mode] || PALETTES.idle;
    var spin = (mode === 'thinking' ? 2.4 : mode === 'speaking' ? 1.6 : 1.0) * (reduceMotion ? 0.35 : 1);

    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'lighter';

    /* 1) dis hale - genis yumusak isik */
    var halo = ctx.createRadialGradient(CX, CY, R * 0.55, CX, CY, R * 2.25);
    var haloA = 0.22 + 0.26 * energy + (mode === 'thinking' ? 0.08 : 0);
    halo.addColorStop(0, rgba(pal.glow, haloA));
    halo.addColorStop(0.55, rgba(pal.glow, haloA * 0.28));
    halo.addColorStop(1, rgba(pal.glow, 0));
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, W, H);

    /* 2) cekirdek kure - isik ve hacim */
    var breath = 1 + 0.025 * Math.sin(t * 1.5) + 0.07 * energy + (speaking ? 0.05 * Math.sin(t * 9) : 0);
    var rr = R * breath;
    var g = ctx.createRadialGradient(CX - rr * 0.32, CY - rr * 0.38, rr * 0.04, CX, CY, rr);
    g.addColorStop(0.00, rgba(pal.rim, 0.95));
    g.addColorStop(0.18, rgba(pal.accent, 0.70));
    g.addColorStop(0.48, rgba(pal.surface, 0.62));
    g.addColorStop(0.82, rgba(pal.core, 0.92));
    g.addColorStop(1.00, rgba(pal.core, 0.10));
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(CX, CY, rr, 0, Math.PI * 2); ctx.fill();

    /* 3) kure tel kafesi - 3B hissi */
    ctx.lineWidth = 1;
    for (var i = 0; i < 3; i++) {
      var ang = t * 0.35 * spin + i * (Math.PI / 3);
      ctx.save();
      ctx.translate(CX, CY);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.ellipse(0, 0, rr * 0.98, rr * 0.98 * (0.20 + 0.13 * i), 0, 0, Math.PI * 2);
      ctx.strokeStyle = rgba(pal.accent, 0.16 + 0.05 * energy);
      ctx.stroke();
      ctx.restore();
    }

    /* 4) egik ekvator halkasi */
    ctx.save();
    ctx.translate(CX, CY);
    ctx.rotate(-0.42);
    ctx.beginPath();
    ctx.ellipse(0, 0, rr * 1.32, rr * 0.36, 0, 0, Math.PI * 2);
    ctx.strokeStyle = rgba(pal.rim, 0.40 + 0.25 * energy);
    ctx.lineWidth = 1.6;
    ctx.stroke();
    ctx.restore();

    /* 5) enerji yaylari - konusmada/calisirken hizlanir */
    var arcs = 5;
    for (var k = 0; k < arcs; k++) {
      var a0 = t * (0.5 + 0.7 * spin) + (k / arcs) * Math.PI * 2;
      var len = 0.5 + 0.35 * Math.sin(t * 2.2 + k);
      ctx.beginPath();
      ctx.arc(CX, CY, rr * (0.88 + 0.1 * (k % 2)), a0, a0 + len);
      ctx.strokeStyle = rgba(pal.accent, 0.34 + 0.3 * energy);
      ctx.lineWidth = 1.2 + 1.8 * energy;
      ctx.stroke();
    }

    /* 6) parcacik alani */
    for (var p = 0; p < particles.length; p++) {
      var q = particles[p];
      q.a += q.s * dt * spin;
      var rad = rr * q.r;
      var x = CX + Math.cos(q.a) * rad;
      var y = CY + Math.sin(q.a) * rad * (0.55 + 0.35 * Math.sin(q.p + t * 0.6));
      var depth = (Math.sin(q.a) + 1) / 2;
      var alpha = (0.10 + 0.45 * depth) * (0.45 + 0.55 * energy) * q.z;
      ctx.fillStyle = rgba(depth > 0.55 ? pal.rim : pal.accent, alpha);
      ctx.beginPath();
      ctx.arc(x, y, q.sz * (0.6 + depth), 0, Math.PI * 2);
      ctx.fill();
    }

    /* 7) dinlerken yayilan halkalar */
    if (mode === 'listening' || mode === 'speaking') {
      var period = mode === 'listening' ? 1.5 : 0.9;
      var ph = (t % period) / period;
      ctx.beginPath();
      ctx.arc(CX, CY, rr * (1.05 + ph * 1.25), 0, Math.PI * 2);
      ctx.strokeStyle = rgba(pal.rim, 0.32 * (1 - ph));
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    /* 8) konusma modunda disa dogru titreşim */
    if (speaking && energy > 0.02) {
      ctx.beginPath();
      ctx.arc(CX, CY, rr * (1.04 + 0.10 * energy * Math.sin(t * 16)), 0, Math.PI * 2);
      ctx.strokeStyle = rgba(pal.accent, 0.5 * energy);
      ctx.lineWidth = 2.4 * energy + 0.6;
      ctx.stroke();
    }

    /* 9) nabiz efekti */
    var since = (now / 1000) - pulseAt;
    if (since >= 0 && since < 0.9) {
      var pp = since / 0.9;
      ctx.beginPath();
      ctx.arc(CX, CY, rr * (1 + pp * 0.85), 0, Math.PI * 2);
      ctx.strokeStyle = rgba(pal.rim, 0.5 * (1 - pp));
      ctx.lineWidth = 2;
      ctx.stroke();
    }

    ctx.globalCompositeOperation = 'source-over';
  }

  function frame(now) {
    rafId = 0;
    if (!alive) return;
    draw(now);
    rafId = requestAnimationFrame(frame);
  }

  function init(cv) {
    try {
      canvas = cv || document.getElementById('orb-canvas');
      if (!canvas) return false;
      ctx = canvas.getContext('2d');
      if (!ctx) return false;
      reduceMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
      resize();
      window.addEventListener('resize', onResize);
      document.addEventListener('visibilitychange', onVisibility);
      alive = true;
      last = performance.now();
      start = last;
      rafId = requestAnimationFrame(frame);
      return true;
    } catch (e) {
      alive = false;
      return false;
    }
  }

  window.JarvisOrb2D = {
    init: init,
    setState: function (m) { if (PALETTES[m]) mode = m; },
    setEnergy: function (v) { energy = Math.max(0, Math.min(1, v || 0)); },
    setSpeaking: function (b) { speaking = !!b; },
    pulse: function () { pulseAt = performance.now() / 1000; },
    getState: function () { return mode; },
    isReady: function () { return alive; },
    dispose: function () {
      alive = false;
      if (rafId) cancelAnimationFrame(rafId);
      rafId = 0;
      window.removeEventListener('resize', onResize);
      document.removeEventListener('visibilitychange', onVisibility);
    }
  };
})();