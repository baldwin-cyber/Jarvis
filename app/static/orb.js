/* =========================================================
   JarvisOrb — three.js tabanlı 3B çekirdek
   Özel ShaderMaterial ile organik yüzey bozulması (simplex fbm),
   fresnel kenar parlaması, iç kırmızı/iridescent geçiş,
   akan enerji çizgileri, additive kabuk katmanları ve parçacık alanı.
   Dış API: window.JarvisOrb
   ========================================================= */

(function () {
  'use strict';

  var THREE = window.THREE;
  var canvas = document.getElementById('orb-canvas');

  // Motor secimi: '2d' = hizli (varsayilan), '3d' = kaliteli ama agir.
  // Zayif iGPU'da 3B cekirdek fragment shader'i tek basina ~%260 CPU
  // yiyor ve LLM'i felak ediyor; bu yuzden varsayilan 2D.
  var ENGINE_PREF = (function () {
    try { return localStorage.getItem('jarvis.orb') || 'off'; } catch (e) { return 'off'; }
  })();
  if (ENGINE_PREF === 'off') {
    // Animasyonlu cekirdek kapali: bu makinede canvas render'i tek basina
    // ~%250 CPU yiyor ve LLM'i felak ediyor. Ust bardaki dugmeyle acilir.
    window.JarvisOrb = {
      setState: function () {}, setEnergy: function () {}, setSpeaking: function () {},
      pulse: function () {}, dispose: function () {}, isReady: function () { return true; },
      getState: function () { return 'idle'; }
    };
    return;
  }
  if (ENGINE_PREF !== '3d') THREE = null;

  // three.js yoksa veya WebGL yoksa Canvas2D yedek motoruna gec
  if (!THREE || !canvas) {
    if (window.JarvisOrb2D && window.JarvisOrb2D.init(canvas)) {
      window.JarvisOrb = window.JarvisOrb2D;
      return;
    }
    var fb = document.getElementById('stage-fallback');
    if (fb) fb.hidden = false;
    window.JarvisOrb = {
      setState: function () {}, setEnergy: function () {}, setSpeaking: function () {},
      pulse: function () {}, dispose: function () {}
    };
    return;
  }

  // Renk yönetimini kapatıyoruz: shader çıktısı doğrudan ekrana (sRGB) yazılacak
  THREE.ColorManagement.enabled = false;

  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var motionScale = reduceMotion ? 0.35 : 1.0;

  // ---------------- Paletler (her mod belirgin şekilde farklı) ----------------
  var PALETTES = {
    idle:      { core: 0x2b0612, surface: 0x1f6feb, accent: 0x54d7ff, rim: 0xa8ecff },
    listening: { core: 0x04240f, surface: 0x17b45c, accent: 0x86ffb0, rim: 0xccffe0 },
    thinking:  { core: 0x240538, surface: 0x7b3ff2, accent: 0xffb547, rim: 0xd6b6ff },
    speaking:  { core: 0x330734, surface: 0xe935b8, accent: 0x2ee6ff, rim: 0xffb3f2 }
  };

  // Moda göre yüzey/sahne parametreleri
  var STATE_PARAMS = {
    idle:      { amp: 0.055, freq: 1.55, speed: 0.16, rot: 0.055, ring: 0.0, particles: 0.35, bloom: 0.55 },
    listening: { amp: 0.075, freq: 2.10, speed: 0.34, rot: 0.100, ring: 1.0, particles: 0.75, bloom: 0.75 },
    thinking:  { amp: 0.110, freq: 3.30, speed: 0.90, rot: 0.290, ring: 0.0, particles: 1.00, bloom: 0.95 },
    speaking:  { amp: 0.085, freq: 2.40, speed: 0.46, rot: 0.140, ring: 0.0, particles: 0.90, bloom: 0.90 }
  };

  // ---------------- GLSL: 3B simplex gürültü (Ashima) ----------------
  var NOISE_GLSL = [
    'vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}',
    'vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}',
    'vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}',
    'vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}',
    'float snoise(vec3 v){',
    '  const vec2 C=vec2(1.0/6.0,1.0/3.0);',
    '  const vec4 D=vec4(0.0,0.5,1.0,2.0);',
    '  vec3 i=floor(v+dot(v,C.yyy));',
    '  vec3 x0=v-i+dot(i,C.xxx);',
    '  vec3 g=step(x0.yzx,x0.xyz);',
    '  vec3 l=1.0-g;',
    '  vec3 i1=min(g.xyz,l.zxy);',
    '  vec3 i2=max(g.xyz,l.zxy);',
    '  vec3 x1=x0-i1+C.xxx;',
    '  vec3 x2=x0-i2+C.yyy;',
    '  vec3 x3=x0-D.yyy;',
    '  i=mod289(i);',
    '  vec4 p=permute(permute(permute(',
    '      i.z+vec4(0.0,i1.z,i2.z,1.0))+',
    '      i.y+vec4(0.0,i1.y,i2.y,1.0))+',
    '      i.x+vec4(0.0,i1.x,i2.x,1.0));',
    '  float n_=0.142857142857;',
    '  vec3 ns=n_*D.wyz-D.xzx;',
    '  vec4 j=p-49.0*floor(p*ns.z*ns.z);',
    '  vec4 x_=floor(j*ns.z);',
    '  vec4 y_=floor(j-7.0*x_);',
    '  vec4 x=x_*ns.x+ns.yyyy;',
    '  vec4 y=y_*ns.x+ns.yyyy;',
    '  vec4 h=1.0-abs(x)-abs(y);',
    '  vec4 b0=vec4(x.xy,y.xy);',
    '  vec4 b1=vec4(x.zw,y.zw);',
    '  vec4 s0=floor(b0)*2.0+1.0;',
    '  vec4 s1=floor(b1)*2.0+1.0;',
    '  vec4 sh=-step(h,vec4(0.0));',
    '  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;',
    '  vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;',
    '  vec3 p0=vec3(a0.xy,h.x);',
    '  vec3 p1=vec3(a0.zw,h.y);',
    '  vec3 p2=vec3(a1.xy,h.z);',
    '  vec3 p3=vec3(a1.zw,h.w);',
    '  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));',
    '  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;',
    '  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);',
    '  m=m*m;',
    '  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));',
    '}'
  ].join('\n');

  // ---------------- Ana çekirdek materyali ----------------
  var CORE_VERT = [
    'uniform float uTime;',
    'uniform float uAmp;',
    'uniform float uFreq;',
    'uniform float uSpeed;',
    'uniform float uEnergy;',
    'uniform float uSpeaking;',
    'uniform float uPulse;',
    'uniform float uPulseT;',
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    'varying float vNoise;',
    'varying vec3 vObj;',
    NOISE_GLSL,
    'float fbm(vec3 p){',
    '  float f=0.0; float a=0.5;',
    '  for(int i=0;i<2;i++){ f+=a*snoise(p); p=p*2.02+vec3(11.3,7.1,5.7); a*=0.5; }',
    '  return f;',
    '}',
    'float field(vec3 p, float t){',
    '  float n=fbm(p*uFreq+vec3(0.0,0.0,t*uSpeed));',
    '  n+=0.5*snoise(p*uFreq*2.7-vec3(t*uSpeed*1.4));',
    '  return n;',
    '}',
    'void main(){',
    '  vec3 n=normalize(position);',
    '  float t=uTime;',
    '  // dışa doğru yayılan nabız dalgası',
    '  float axis=dot(n,vec3(0.0,1.0,0.0));',
    '  float band=exp(-pow((axis-(uPulseT*2.6-1.3))*5.0,2.0));',
    '  float pulseWave=band*(1.0-uPulseT)*uPulse;',
    '  float amp=uAmp*(1.0+0.4*uEnergy)*(1.0+0.9*uPulse)+pulseWave*0.10;',
    '  float d0=field(n,t);',
    '  vec3 tang=normalize(cross(n,vec3(0.0,1.0,0.0)+vec3(0.0001)));',
    '  vec3 bit=normalize(cross(n,tang));',
    '  float e=0.035;',
    '  vec3 nt=normalize(n+tang*e);',
    '  vec3 nb=normalize(n+bit*e);',
    '  float d1=field(nt,t);',
    '  float d2=field(nb,t);',
    '  // konuşma sırasında dolaşan dalga',
    '  float wave=sin(dot(n,vec3(3.1,2.3,1.7))*5.0-uTime*6.0)*uSpeaking*0.035;',
    '  float disp=d0*amp+wave+pulseWave*0.16;',
    '  vec3 p=n*(1.0+disp);',
    '  vec3 p1=nt*(1.0+d1*amp+wave);',
    '  vec3 p2=nb*(1.0+d2*amp+wave);',
    '  vec3 nrm=normalize(cross(p1-p,p2-p));',
    '  vObj=position;',
    '  vNoise=d0;',
    '  vec4 mv=modelViewMatrix*vec4(p,1.0);',
    '  vNormalW=normalize(normalMatrix*nrm);',
    '  vViewDir=normalize(-mv.xyz);',
    '  gl_Position=projectionMatrix*mv;',
    '}'
  ].join('\n');

  var CORE_FRAG = [
    'uniform vec3 uCore;',
    'uniform vec3 uSurface;',
    'uniform vec3 uAccent;',
    'uniform vec3 uRim;',
    'uniform float uTime;',
    'uniform float uEnergy;',
    'uniform float uSpeaking;',
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    'varying float vNoise;',
    'varying vec3 vObj;',
    'void main(){',
    '  vec3 N=normalize(vNormalW);',
    '  vec3 V=normalize(vViewDir);',
    '  float ndv=clamp(dot(N,V),0.0,1.0);',
    '  float fres=pow(1.0-ndv,2.4);',
    // iridescent (kuşak) paleti
    '  float irid=0.5+0.5*sin(vNoise*2.4+fres*5.0+uTime*0.7);',
    '  vec3 iridCol=0.5+0.5*cos(6.28318*(vec3(0.0,0.33,0.67)+irid*0.55+uTime*0.04));',
    // iç kırmızı -> yüzey rengi geçişi
    '  vec3 base=mix(uCore,uSurface,smoothstep(-0.25,0.80,fres));',
    '  base=mix(base,iridCol*uSurface*1.7,0.40*fres);',
    // akan enerji çizgileri
    '  float lines=smoothstep(0.55,0.96,abs(sin(vNoise*5.5+uTime*1.7+vNoise*3.0)));',
    '  float amp=lines*(0.22+0.78*uEnergy);',
    '  vec3 col=base+uAccent*amp*0.95;',
    // fresnel kenar parlaması
    '  col+=uRim*fres*(0.55+0.85*uEnergy);',
    // merkezde iç kırmızı parlaklık
    '  col+=uCore*1.35*pow(ndv,3.0);',
    // konuşma halkalarının parlaması
    '  col+=uAccent*uSpeaking*0.28*pow(ndv,1.5);',
    '  gl_FragColor=vec4(col,1.0);',
    '}'
  ].join('\n');

  // ---------------- Kabuk (rim glow) materyali ----------------
  var SHELL_VERT = [
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    'void main(){',
    '  vec4 mv=modelViewMatrix*vec4(position,1.0);',
    '  vNormalW=normalize(normalMatrix*normal);',
    '  vViewDir=normalize(-mv.xyz);',
    '  gl_Position=projectionMatrix*mv;',
    '}'
  ].join('\n');

  var SHELL_FRAG = [
    'uniform vec3 uColor;',
    'uniform float uPower;',
    'uniform float uIntensity;',
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    'void main(){',
    '  vec3 N=normalize(vNormalW);',
    '  vec3 V=normalize(vViewDir);',
    '  float f=pow(1.0-clamp(dot(N,V),0.0,1.0),uPower);',
    '  gl_FragColor=vec4(uColor*f*uIntensity,f);',
    '}'
  ].join('\n');

  // ---------------- Kırık kabuk (çatlak kırılma) materyali ----------------
  var CRACK_VERT = [
    'varying vec3 vObj;',
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    'void main(){',
    '  vObj=position;',
    '  vec4 mv=modelViewMatrix*vec4(position,1.0);',
    '  vNormalW=normalize(normalMatrix*normal);',
    '  vViewDir=normalize(-mv.xyz);',
    '  gl_Position=projectionMatrix*mv;',
    '}'
  ].join('\n');

  var CRACK_FRAG = [
    'uniform vec3 uColor;',
    'uniform float uTime;',
    'uniform float uIntensity;',
    'varying vec3 vObj;',
    'varying vec3 vNormalW;',
    'varying vec3 vViewDir;',
    NOISE_GLSL,
    'void main(){',
    '  vec3 N=normalize(vNormalW);',
    '  vec3 V=normalize(vViewDir);',
    '  float f=pow(1.0-clamp(dot(N,V),0.0,1.0),2.0);',
    '  float c=snoise(vObj*5.5+vec3(0.0,uTime*0.35,uTime*0.2));',
    '  float crack=smoothstep(0.055,0.0,abs(c));',
    '  float a=crack*(0.35+0.65*f)*uIntensity;',
    '  if(a<0.004) discard;',
    '  gl_FragColor=vec4(uColor*a,a);',
    '}'
  ].join('\n');

  // ---------------- Halka (listening) materyali ----------------
  var RING_VERT = [
    'varying vec2 vUv;',
    'void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }'
  ].join('\n');

  var RING_FRAG = [
    'uniform vec3 uColor;',
    'uniform float uTime;',
    'uniform float uRing;',
    'uniform float uEnergy;',
    'varying vec2 vUv;',
    'void main(){',
    '  vec2 p=(vUv-0.5)*2.0;',
    '  float r=length(p);',
    '  float rings=0.0;',
    '  for(int i=0;i<2;i++){',
    '    float ph=fract(uTime*0.5+float(i)*0.3333);',
    '    float rr=ph*1.25;',
    '    rings+=smoothstep(0.055,0.0,abs(r-rr))*(1.0-ph);',
    '  }',
    '  float a=rings*uRing*(0.30+0.70*uEnergy)*smoothstep(1.05,0.10,r);',
    '  if(a<0.003) discard;',
    '  gl_FragColor=vec4(uColor*a,a);',
    '}'
  ].join('\n');

  // ---------------- Çekirdek parıltı (bloom hissi) ----------------
  var GLOW_FRAG = [
    'uniform vec3 uColor;',
    'uniform float uIntensity;',
    'varying vec2 vUv;',
    'void main(){',
    '  vec2 p=(vUv-0.5)*2.0;',
    '  float r=length(p);',
    '  float a=smoothstep(0.85,0.0,r)*uIntensity;',
    '  a*=a;',
    '  if(a<0.002) discard;',
    '  gl_FragColor=vec4(uColor*a,a);',
    '}'
  ].join('\n');

  // ---------------- Parçacık alanı ----------------
  var PARTICLE_VERT = [
    'attribute float aSeed;',
    'attribute float aScale;',
    'attribute float aSpeed;',
    'uniform float uTime;',
    'uniform float uEnergy;',
    'uniform float uSize;',
    'uniform float uMotion;',
    'varying float vSeed;',
    'varying float vFade;',
    'void main(){',
    '  vec3 p=position;',
    '  float ang=uTime*aSpeed*uMotion*(0.25+uEnergy*0.9)+aSeed*6.283;',
    '  float c=cos(ang), s=sin(ang);',
    '  p=vec3(p.x*c-p.z*s,p.y,p.x*s+p.z*c);',
    '  float wob=sin(uTime*1.6*aSpeed+aSeed*20.0)*0.06*(0.4+uEnergy);',
    '  p+=normalize(p)*wob;',
    '  vec4 mv=modelViewMatrix*vec4(p,1.0);',
    '  gl_PointSize=aScale*uSize*(1.0+uEnergy*0.9)*(300.0/max(0.1,-mv.z));',
    '  gl_PointSize=clamp(gl_PointSize,1.0,26.0);',
    '  vSeed=aSeed;',
    '  vFade=clamp(0.35+uEnergy*0.9,0.0,1.6);',
    '  gl_Position=projectionMatrix*mv;',
    '}'
  ].join('\n');

  var PARTICLE_FRAG = [
    'uniform vec3 uColorA;',
    'uniform vec3 uColorB;',
    'varying float vSeed;',
    'varying float vFade;',
    'void main(){',
    '  vec2 c=gl_PointCoord-0.5;',
    '  float d=length(c);',
    '  if(d>0.5) discard;',
    '  float a=smoothstep(0.5,0.0,d)*vFade;',
    '  vec3 col=mix(uColorA,uColorB,vSeed);',
    '  gl_FragColor=vec4(col*a,a);',
    '}'
  ].join('\n');

  // =========================================================
  // Sahne kurulumu
  // =========================================================
  var renderer, scene, camera, orbGroup;
  var coreMesh, shellA, shellB, glowPlane, ringPlane, points;
  var coreMat, shellAMat, shellBMat, glowMat, ringMat, pointMat;
  var clock, running = true, rafId = 0, disposed = false;
var lastFrameMs = 0;
// Performans olcumu: kare basina render maliyeti. Cok yuksekse (yazilim
// render / zayif GPU) otomatik olarak 2D yedek motoruna gecilir.
var perfCost = [];
var perfDone = false;
var switched2D = false;
var resScale = 1;
var lastRafMs = 0;

  var state = 'idle';
  var energy = 0;
  var speaking = false;
  var pulseAmount = 0;
  var pulseProgress = 1;

  // Hedef/ani değerler (yumuşak geçiş için)
  var cur = { amp: 0.055, freq: 1.55, speed: 0.16, rot: 0.055, ring: 0, particles: 0.35, bloom: 0.55 };
  var tgt = { amp: 0.055, freq: 1.55, speed: 0.16, rot: 0.055, ring: 0, particles: 0.35, bloom: 0.55 };

  var cCore = new THREE.Color(PALETTES.idle.core);
  var cSurface = new THREE.Color(PALETTES.idle.surface);
  var cAccent = new THREE.Color(PALETTES.idle.accent);
  var cRim = new THREE.Color(PALETTES.idle.rim);
  var tCore = cCore.clone();
  var tSurface = cSurface.clone();
  var tAccent = cAccent.clone();
  var tRim = cRim.clone();

  var DENSITY = 280;
  var DETAIL = 48;

  function init() {
    try {
      renderer = new THREE.WebGLRenderer({
        canvas: canvas,
        antialias: false,
        alpha: false,
        powerPreference: 'high-performance'
      });
    } catch (e) {
      if (window.JarvisOrb2D && window.JarvisOrb2D.init(canvas)) {
        window.JarvisOrb = window.JarvisOrb2D;
        return true;
      }
      var fb = document.getElementById('stage-fallback');
      if (fb) fb.hidden = false;
      return false;
    }
    if (!renderer.getContext()) {
      if (window.JarvisOrb2D && window.JarvisOrb2D.init(canvas)) {
        window.JarvisOrb = window.JarvisOrb2D;
        return true;
      }
      var fb2 = document.getElementById('stage-fallback');
      if (fb2) fb2.hidden = false;
      return false;
    }

    // Yazilim render (SwiftShader / llvmpipe) tespiti: bu durumda 3B
    // cekirdek CPU'yu tamamen yer ve LLM yavaslar -> dogrudan 2D'ye gec.
    try {
      var gl = renderer.getContext();
      var dbg = gl && gl.getExtension('WEBGL_debug_renderer_info');
      var rs = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL)
                   : (gl ? gl.getParameter(gl.RENDERER) : '');
      if (/swiftshader|llvmpipe|software|basic render|microsoft basic/i.test(String(rs))) {
        switchTo2D();
        return true;
      }
    } catch (e3) { /* tespit yapilamazsa devam */ }

    renderer.setClearColor(0x05070d, 1);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1) * 0.55);

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.set(0, 0, 3.25);

    orbGroup = new THREE.Group();
    scene.add(orbGroup);

    // Ana çekirdek
    coreMat = new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 }, uAmp: { value: cur.amp }, uFreq: { value: cur.freq },
        uSpeed: { value: cur.speed }, uEnergy: { value: 0 }, uSpeaking: { value: 0 },
        uPulse: { value: 0 }, uPulseT: { value: 1 },
        uCore: { value: cCore }, uSurface: { value: cSurface },
        uAccent: { value: cAccent }, uRim: { value: cRim }
      },
      vertexShader: CORE_VERT,
      fragmentShader: CORE_FRAG
    });
    coreMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(1, DETAIL), coreMat);
    orbGroup.add(coreMesh);

    // Dış kırılma kabuğu 1 — fresnel halka
    shellAMat = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: cRim }, uPower: { value: 2.6 }, uIntensity: { value: 0.9 }
      },
      vertexShader: SHELL_VERT,
      fragmentShader: SHELL_FRAG,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.FrontSide
    });
    shellA = new THREE.Mesh(new THREE.IcosahedronGeometry(1.09, 24), shellAMat);
    orbGroup.add(shellA);

    // Dış kırılma kabuğu 2 — kırık/yırtık cam dokusu
    shellBMat = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: cAccent }, uTime: { value: 0 }, uIntensity: { value: 0.75 }
      },
      vertexShader: CRACK_VERT,
      fragmentShader: CRACK_FRAG,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.FrontSide
    });
    shellB = new THREE.Mesh(new THREE.IcosahedronGeometry(1.16, 20), shellBMat);
    orbGroup.add(shellB);

    // Çekirdek parıltı (bloom hissi, additive)
    glowMat = new THREE.ShaderMaterial({
      uniforms: { uColor: { value: cSurface }, uIntensity: { value: 0.5 } },
      vertexShader: RING_VERT,
      fragmentShader: GLOW_FRAG,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      depthTest: false
    });
    glowPlane = new THREE.Mesh(new THREE.PlaneGeometry(6.5, 6.5), glowMat);
    glowPlane.position.z = -0.85;
    glowPlane.renderOrder = -2;
    orbGroup.add(glowPlane);

    // Dinleme halkaları (çekirdeğin arkasında)
    ringMat = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: cAccent }, uTime: { value: 0 }, uRing: { value: 0 }, uEnergy: { value: 0 }
      },
      vertexShader: RING_VERT,
      fragmentShader: RING_FRAG,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      depthTest: false
    });
    ringPlane = new THREE.Mesh(new THREE.PlaneGeometry(7.5, 7.5), ringMat);
    ringPlane.position.z = -1.2;
    ringPlane.renderOrder = -3;
    orbGroup.add(ringPlane);

    // Parçacık alanı
    var pg = new THREE.BufferGeometry();
    var pos = new Float32Array(DENSITY * 3);
    var seed = new Float32Array(DENSITY);
    var scale = new Float32Array(DENSITY);
    var speed = new Float32Array(DENSITY);
    for (var i = 0; i < DENSITY; i++) {
      // küre yüzeyinde rastgele nokta (rastgele uygulanmış fibonacci benzeri dağılım)
      var u = Math.random() * 2 - 1;
      var th = Math.random() * Math.PI * 2;
      var s = Math.sqrt(1 - u * u);
      var rad = 1.45 + Math.random() * 1.55;
      pos[i * 3] = s * Math.cos(th) * rad;
      pos[i * 3 + 1] = u * rad;
      pos[i * 3 + 2] = s * Math.sin(th) * rad;
      seed[i] = Math.random();
      scale[i] = 1.2 + Math.random() * 3.4;
      speed[i] = 0.08 + Math.random() * 0.42;
    }
    pg.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    pg.setAttribute('aSeed', new THREE.BufferAttribute(seed, 1));
    pg.setAttribute('aScale', new THREE.BufferAttribute(scale, 1));
    pg.setAttribute('aSpeed', new THREE.BufferAttribute(speed, 1));

    pointMat = new THREE.ShaderMaterial({
      uniforms: {
        uTime: { value: 0 }, uEnergy: { value: 0 }, uSize: { value: 1 },
        uMotion: { value: 1 },
        uColorA: { value: cAccent }, uColorB: { value: cRim }
      },
      vertexShader: PARTICLE_VERT,
      fragmentShader: PARTICLE_FRAG,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false
    });
    points = new THREE.Points(pg, pointMat);
    orbGroup.add(points);

    clock = new THREE.Clock();
    resize();
    window.addEventListener('resize', resize);
    if (window.ResizeObserver) {
      try {
        var ro = new ResizeObserver(resize);
        ro.observe(canvas.parentNode || canvas);
        orbGroup.__ro = ro;
      } catch (e2) { /* gözlemci yoksa resize dinleyicisi yeterli */ }
    }
    document.addEventListener('visibilitychange', onVisibility);
    loop();
    return true;
  }

  function resize() {
    if (!renderer) return;
    var parent = canvas.parentNode;
    var w = (parent ? parent.clientWidth : window.innerWidth) || 1;
    var h = (parent ? parent.clientHeight : window.innerHeight) || 1;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    // Zayif iGPU'da fragment shader maliyeti piksel sayisiyla olcekili
    // dur. Cekirdegi DUSUK cozunurlukte cizip CSS ile buyutuyoruz:
    // 1280x700 yerine ~560x310 piksel = ~5 kat daha az fragment isi.
    // Orb yumuusak/parlak oldugu icin buyutme fark edilmiyor.
    var MAX_W = 560, MAX_H = 340;
    var scale = Math.min(1, MAX_W / w, MAX_H / h);
    var rw = Math.max(200, Math.round(w * scale));
    var rh = Math.max(140, Math.round(h * scale));
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1) * resScale);
    renderer.setSize(rw, rh, false);
    canvas.style.width = '100%';
    canvas.style.height = '100%';
  }

  function onVisibility() {
    running = !document.hidden;
    if (running) {
      clock.getDelta();
      loop();
    }
  }

  function lerp(a, b, t) { return a + (b - a) * t; }

  function switchTo2D() {
    if (switched2D) return;
    switched2D = true;
    try { dispose(); } catch (e) { /* yoksay */ }
    var old = document.getElementById('orb-canvas');
    var nc = document.createElement('canvas');
    nc.id = 'orb-canvas';
    if (old && old.parentNode) old.parentNode.replaceChild(nc, old);
    if (window.JarvisOrb2D && window.JarvisOrb2D.init(nc)) {
      window.JarvisOrb2D.setState(state);
    }
  }

  function measurePerf(cost) {
    if (perfDone) return;
    perfCost.push(cost);
    if (perfCost.length < 20) return;
    var sum = 0;
    for (var i = 0; i < perfCost.length; i++) sum += perfCost[i];
    var avg = sum / perfCost.length;
    perfDone = true;
    if (avg > 34) {
      // Kare basina 26 ms'den pahali: 3B cekirdek bu makinede yazilim
      // render'a dustugu icin 2D yedek motora gec (CPU'yu LLM'e birakir).
      switchTo2D();
    } else if (avg > 11) {
      // Orta seviye: cozunurlugu dusur, boylece fragment isi azalir.
      resScale = 0.7;
      if (renderer) {
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1) * resScale);
        resize();
      }
    }
  }

  function loop() {
    if (disposed) return;
    rafId = window.requestAnimationFrame(loop);
    if (!running) return;

    var now = (window.performance && performance.now) ? performance.now() : Date.now();
    var dt = Math.min(clock.getDelta(), 0.05);

    // Gercek kare araligi (compositor/GPU yuku olcumu)
    if (lastRafMs) measurePerf(now - lastRafMs);
    lastRafMs = now;

    // FPS kapagi: zayif iGPU'da 60 fps cok pahali (her kare fragment shader).
    // Konusurken 40, aksi halde 28 fps yeterli ve goruntu ayni kalir.
    var fps = (state === 'speaking' || state === 'thinking' || state === 'listening') ? 26 : 16;
    if (now - lastFrameMs < 1000 / fps) return;
    lastFrameMs = now;

    var t = clock.elapsedTime;

    // Yumuşak parametre geçişleri
    var k = 1 - Math.pow(0.001, dt * (reduceMotion ? 0.6 : 1.4));
    cur.amp = lerp(cur.amp, tgt.amp, k);
    cur.freq = lerp(cur.freq, tgt.freq, k);
    cur.speed = lerp(cur.speed, tgt.speed, k);
    cur.rot = lerp(cur.rot, tgt.rot, k);
    cur.ring = lerp(cur.ring, tgt.ring, k);
    cur.particles = lerp(cur.particles, tgt.particles, k);
    cur.bloom = lerp(cur.bloom, tgt.bloom, k);

    cCore.lerp(tCore, k);
    cSurface.lerp(tSurface, k);
    cAccent.lerp(tAccent, k);
    cRim.lerp(tRim, k);

    // Nabız ilerlemesi
    if (pulseAmount > 0) {
      pulseProgress += dt * 1.25;
      if (pulseProgress >= 1) { pulseProgress = 1; pulseAmount = 0; }
    }

    // Boşta yavaş "nefes alma"
    var breathe = 1 + Math.sin(t * 0.7) * 0.06 * (state === 'idle' ? 1 : 0.25);

    coreMat.uniforms.uTime.value = t * motionScale;
    coreMat.uniforms.uAmp.value = cur.amp * breathe;
    coreMat.uniforms.uFreq.value = cur.freq;
    coreMat.uniforms.uSpeed.value = cur.speed * motionScale;
    coreMat.uniforms.uEnergy.value = energy;
    coreMat.uniforms.uSpeaking.value = speaking ? 1 : 0;
    coreMat.uniforms.uPulse.value = pulseAmount;
    coreMat.uniforms.uPulseT.value = pulseProgress;
    coreMat.uniforms.uCore.value.copy(cCore);
    coreMat.uniforms.uSurface.value.copy(cSurface);
    coreMat.uniforms.uAccent.value.copy(cAccent);
    coreMat.uniforms.uRim.value.copy(cRim);

    shellAMat.uniforms.uColor.value.copy(cRim);
    shellAMat.uniforms.uIntensity.value = 0.55 + 0.75 * energy + 0.35 * cur.bloom;

    shellBMat.uniforms.uColor.value.copy(cAccent);
    shellBMat.uniforms.uTime.value = t * motionScale;
    shellBMat.uniforms.uIntensity.value = 0.35 + 0.7 * energy;

    glowMat.uniforms.uColor.value.copy(cSurface);
    glowMat.uniforms.uIntensity.value = cur.bloom * (0.45 + 0.5 * energy);

    ringMat.uniforms.uColor.value.copy(cAccent);
    ringMat.uniforms.uTime.value = t * motionScale;
    ringMat.uniforms.uRing.value = cur.ring;
    ringMat.uniforms.uEnergy.value = energy;

    pointMat.uniforms.uTime.value = t * motionScale;
    pointMat.uniforms.uEnergy.value = energy;
    pointMat.uniforms.uSize.value = 0.75 + 0.55 * cur.particles;
    pointMat.uniforms.uMotion.value = motionScale * (0.5 + 0.9 * cur.particles);
    pointMat.uniforms.uColorA.value.copy(cAccent);
    pointMat.uniforms.uColorB.value.copy(cRim);

    // Dönüş
    orbGroup.rotation.y += dt * cur.rot * motionScale;
    orbGroup.rotation.x = Math.sin(t * 0.25) * 0.10 * motionScale;

    var _t0 = (window.performance && performance.now) ? performance.now() : Date.now();
    renderer.render(scene, camera);
    measurePerf(((window.performance && performance.now) ? performance.now() : Date.now()) - _t0);
  }

  // =========================================================
  // Dış API
  // =========================================================
  function setState(mode) {
    if (!PALETTES[mode]) mode = 'idle';
    state = mode;
    var p = STATE_PARAMS[mode];
    var pal = PALETTES[mode];
    tgt.amp = p.amp; tgt.freq = p.freq; tgt.speed = p.speed;
    tgt.rot = p.rot; tgt.ring = p.ring; tgt.particles = p.particles; tgt.bloom = p.bloom;
    tCore.setHex(pal.core);
    tSurface.setHex(pal.surface);
    tAccent.setHex(pal.accent);
    tRim.setHex(pal.rim);
    if (mode === 'speaking') speaking = true;
    if (mode !== 'speaking' && !speaking) { /* speaking değişmedi */ }
    return state;
  }

  function setEnergy(v) {
    var n = Number(v);
    if (!isFinite(n)) n = 0;
    energy = Math.max(0, Math.min(1, n));
    return energy;
  }

  function setSpeaking(flag) {
    speaking = !!flag;
    return speaking;
  }

  function pulse() {
    pulseAmount = 1;
    pulseProgress = 0;
  }

  function dispose() {
    disposed = true;
    running = false;
    if (rafId) window.cancelAnimationFrame(rafId);
    window.removeEventListener('resize', resize);
    document.removeEventListener('visibilitychange', onVisibility);
    if (orbGroup && orbGroup.__ro && orbGroup.__ro.disconnect) orbGroup.__ro.disconnect();
    var list = [coreMesh, shellA, shellB, glowPlane, ringPlane, points];
    for (var i = 0; i < list.length; i++) {
      var m = list[i];
      if (!m) continue;
      if (m.geometry && m.geometry.dispose) m.geometry.dispose();
      if (m.material && m.material.dispose) m.material.dispose();
    }
    if (renderer) {
      renderer.dispose();
      renderer = null;
    }
  }

  // 2D yedek motora gecildiginde de ayni facade korunsun (app.js tek referans tutar)
  window.JarvisOrb = {
    setState: function (m) {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { window.JarvisOrb2D.setState(m); return; }
      return setState(m);
    },
    setEnergy: function (v) {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { window.JarvisOrb2D.setEnergy(v); return; }
      return setEnergy(v);
    },
    setSpeaking: function (b) {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { window.JarvisOrb2D.setSpeaking(b); return; }
      return setSpeaking(b);
    },
    pulse: function () {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { window.JarvisOrb2D.pulse(); return; }
      return pulse();
    },
    dispose: function () {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { window.JarvisOrb2D.dispose(); return; }
      return dispose();
    },
    getState: function () {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { return window.JarvisOrb2D.getState(); }
      return state;
    },
    isReady: function () {
      if (window.JarvisOrb2D && window.JarvisOrb2D.isReady()) { return true; }
      return !!renderer;
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
