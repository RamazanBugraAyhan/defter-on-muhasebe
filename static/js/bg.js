/* Defter — arka plan: kayan muhasebe kayıtları, log satırları ve formüller.
   Tek canvas; şeritler bir kez çizilip kaydırılır (hafif). Sekme gizliyken durur,
   "hareketi azalt" açıksa tek kare çizilip bırakılır. */
(function () {
  "use strict";
  var cv = document.querySelector(".bg-formulas");
  if (!cv || !cv.getContext) return;
  // Konumu buradan da ver: CSS eski/önbellekte kalsa bile arka plan sayfayı itmesin.
  var st = cv.style;
  st.position = "fixed"; st.top = "0"; st.left = "0"; st.width = "100%"; st.height = "100%";
  st.zIndex = "-1"; st.pointerEvents = "none";
  cv.hidden = false;
  var ctx = cv.getContext("2d");
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var INK = "21,35,59", STAMP = "90,53,200", IN = "14,122,82", OUT = "176,32,44";

  var LOGS = [
    "[09:14:02] YEVMİYE #1042  120 ALICILAR  B 24.000,00  |  600 YURT İÇİ SATIŞLAR  A 20.000,00  |  391 HESAPLANAN KDV  A 4.000,00",
    "[09:14:07] audit  user=muhasebe  action=fatura.olustur  no=SF2026000051  tutar=11.690,40 ₺  ip=192.168.1.24",
    "[09:15:31] TAHSİLAT  102 BANKALAR  B 11.690,40  |  120 ALICILAR  A 11.690,40  →  durum=ÖDENDİ",
    "[09:16:44] KDV  matrah=58.450,00  oran=%20  hesaplanan=11.690,00  indirilecek=3.456,00  ödenecek=8.234,00",
    "[09:18:10] YEVMİYE #1043  153 TİCARİ MALLAR  B 14.400,00  |  191 İNDİRİLECEK KDV  B 2.880,00  |  320 SATICILAR  A 17.280,00",
    "[09:20:55] mizan  borç_toplam=2.481.904,22  alacak_toplam=2.481.904,22  fark=0,00  ✓ dengede",
    "[09:22:03] yaşlandırma  0-30g=184.434,00  31-60g=55.500,00  61-90g=36.948,00  90g+=19.525,20",
    "[09:23:47] ÖDEME  320 SATICILAR  B 17.280,00  |  100 KASA  A 17.280,00",
    "[09:25:12] virman  kaynak=Ziraat TL  hedef=Merkez Kasa  tutar=25.000,00 ₺  ref=VR-0099",
    "[09:26:30] dönem=2026-12  gelir=1.881.663,50  gider=1.153.511,50  net_kâr=728.152,00  marj=%38,7",
    "[09:27:58] YEVMİYE #1044  770 GENEL YÖNETİM GİD.  B 3.750,00  |  191 İND. KDV  B 750,00  |  102 BANKALAR  A 4.500,00",
    "[09:29:41] e-Fatura  ETTN=7f3c-91ab-4e2d-b0c8  durum=KABUL  gib_yanıt=1300"
  ];
  var FORMULAS = [
    "KDV = Matrah × %20", "Net = Kasa + Alacak − Borç", "Varlık = Kaynak", "Σ Borç = Σ Alacak",
    "Kâr = Gelir − Gider", "Marj = Kâr ÷ Satış", "Tevkifat = KDV × 5/10", "FV = PV · (1 + r)ⁿ",
    "Cari Oran = DV ÷ KVYK", "Vade = Fatura Tarihi + n gün", "Δ Stok = Giriş − Çıkış",
    "NBD = Σ Cₜ ÷ (1 + i)ᵗ", "Brüt = Net ÷ (1 + KDV)", "İskonto = Liste × (1 − d)",
    "Devir Hızı = Satış ÷ Ort. Alacak", "∫ nakit akışı dt", "Amortisman = Maliyet ÷ Ömür"
  ];

  var W = 0, H = 0, dpr = 1, lanes = [], floats = [], last = 0, running = true;
  function rand(a, b) { return a + Math.random() * (b - a); }
  function pick(a) { return a[Math.floor(Math.random() * a.length)]; }
  function shuffled(a) { return a.slice().sort(function () { return Math.random() - 0.5; }); }

  // Log şeridi: metni bir kez offscreen canvas'a çiz, sonra kaydır
  function makeLane(y, i) {
    var size = i % 3 === 0 ? 13 : 11.5;
    var text = shuffled(LOGS).join("      ·      ") + "      ·      ";
    var off = document.createElement("canvas"), o = off.getContext("2d");
    var font = "400 " + size + "px JBMono, ui-monospace, monospace";
    o.font = font;
    var tw = Math.ceil(o.measureText(text).width);
    off.width = tw * dpr; off.height = Math.ceil(size * 1.6) * dpr;
    o.scale(dpr, dpr); o.font = font; o.textBaseline = "top";
    var tint = i % 5 === 2 ? STAMP : INK;
    o.fillStyle = "rgba(" + tint + ",1)";
    o.fillText(text, 0, 2);
    return { img: off, w: tw, h: off.height / dpr, y: y, x: rand(0, tw),
             speed: rand(10, 34) * (i % 2 ? 1 : -1), alpha: rand(0.05, 0.09) };
  }

  function makeFloat() {
    var size = rand(16, 34), a = rand(0, Math.PI * 2), sp = rand(6, 18);
    var r = Math.random();
    return { text: pick(FORMULAS), size: size, x: rand(0, W), y: rand(0, H),
             vx: Math.cos(a) * sp, vy: Math.sin(a) * sp,
             color: r < 0.55 ? INK : r < 0.85 ? STAMP : (r < 0.93 ? IN : OUT),
             alpha: rand(0.05, 0.1), italic: Math.random() < 0.5 };
  }

  function build() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = window.innerWidth; H = window.innerHeight;
    cv.width = W * dpr; cv.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    lanes = [];
    for (var y = 18, i = 0; y < H; y += rand(34, 58), i++) lanes.push(makeLane(y, i));
    var n = Math.round(Math.min(22, Math.max(9, (W * H) / 70000)));
    floats = []; for (var k = 0; k < n; k++) floats.push(makeFloat());
  }

  function draw(dt) {
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < lanes.length; i++) {
      var L = lanes[i];
      L.x = (L.x + L.speed * dt) % L.w; if (L.x < 0) L.x += L.w;
      ctx.globalAlpha = L.alpha;
      for (var x = L.x - L.w; x < W; x += L.w) ctx.drawImage(L.img, x, L.y, L.w, L.h);
    }
    ctx.textBaseline = "middle";
    for (var j = 0; j < floats.length; j++) {
      var f = floats[j];
      f.x += f.vx * dt; f.y += f.vy * dt;
      ctx.font = (f.italic ? "italic " : "") + "500 " + f.size + "px Bricolage, Georgia, serif";
      var w = ctx.measureText(f.text).width;
      if (f.x > W + 20) f.x = -w - 20; else if (f.x < -w - 20) f.x = W + 20;
      if (f.y > H + 30) f.y = -30; else if (f.y < -30) f.y = H + 30;
      ctx.globalAlpha = f.alpha;
      ctx.fillStyle = "rgb(" + f.color + ")";
      ctx.fillText(f.text, f.x, f.y);
    }
    ctx.globalAlpha = 1;
  }

  function frame(t) {
    if (!running) return;
    var dt = last ? Math.min((t - last) / 1000, 0.05) : 0.016; last = t;
    draw(dt);
    requestAnimationFrame(frame);
  }

  function start() {
    build();
    if (reduce) { draw(0); return; }
    document.addEventListener("visibilitychange", function () {
      running = !document.hidden;
      if (running) { last = 0; requestAnimationFrame(frame); }
    });
    requestAnimationFrame(frame);
  }
  var t; window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(function () { build(); if (reduce) draw(0); }, 200); });
  (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve()).then(function () {
    // Canvas için yazı tiplerini önceden yükle
    if (document.fonts && document.fonts.load) {
      return Promise.all([document.fonts.load("13px JBMono"), document.fonts.load("italic 500 20px Bricolage"), document.fonts.load("500 20px Bricolage")]).catch(function () {});
    }
  }).then(start);
})();
