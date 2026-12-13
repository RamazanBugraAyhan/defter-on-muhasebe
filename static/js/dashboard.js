/* Genel durum sayfası: tek bir yazılı an — denge denklemi soldan sağa kurulur, sonra grafikler çizilir. */
(function () {
  "use strict";
  var node = document.getElementById("chart-data");
  var reduce = Defter.reduce;

  // 1) Denklem: terimler ve işaretler sırayla belirir, rakamlar sayar
  var terms = document.querySelectorAll(".equation .eq-term, .equation .eq-op");
  if (typeof gsap !== "undefined" && !reduce && terms.length) {
    var tl = gsap.timeline({ defaults: { ease: "power3.out" } });
    tl.from(".equation", { y: 12, autoAlpha: 0, duration: 0.35 })
      .from(terms, { y: 10, autoAlpha: 0, duration: 0.32, stagger: 0.07 }, "-=0.15")
      .from(".eq-result", { backgroundColor: "#5a35c8", duration: 0.6, ease: "power2.out" }, "-=0.1");
  }
  document.querySelectorAll("[data-count]").forEach(function (el, i) { Defter.countUp(el, reduce ? 0 : 0.15 + i * 0.07); });
  document.querySelectorAll(".bar-list .fill").forEach(function (el) {
    var p = parseFloat(String(el.getAttribute("data-w")).replace(",", ".")) || 0;
    el.style.transform = "scaleX(" + p + ")";
    if (typeof gsap !== "undefined" && !reduce) gsap.from(el, { scaleX: 0, duration: 0.8, delay: 0.5, ease: "power3.out" });
  });

  if (!node || typeof Chart === "undefined") return;
  var data = JSON.parse(node.textContent);
  var css = getComputedStyle(document.documentElement);
  var C = { ink: "#15233b", in: "#0f7a52", out: "#b4232f", stamp: "#5a35c8", rule: "#e8ecf1", ink3: "#6b778c", warn: "#a15c00" };
  Chart.defaults.font.family = css.getPropertyValue("--f-body");
  Chart.defaults.color = C.ink3;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.boxHeight = 10;
  Chart.defaults.plugins.tooltip.backgroundColor = C.ink;
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 6;
  var anim = reduce ? false : { duration: 900, easing: "easeOutQuart", delay: function (ctx) { return ctx.type === "data" ? 500 + ctx.dataIndex * 35 : 0; } };
  var money = function (v) { return Defter.money(v) + " ₺"; };
  var compact = new Intl.NumberFormat("tr-TR", { notation: "compact", maximumFractionDigits: 1 });
  var grid = { color: C.rule, drawTicks: false }, noGrid = { display: false };

  var m = data.monthly;
  new Chart(document.getElementById("monthlyChart"), {
    data: {
      labels: m.labels,
      datasets: [
        { type: "bar", label: "Satış", data: m.sales, backgroundColor: C.in, borderRadius: 3, barPercentage: 0.75, categoryPercentage: 0.7, order: 2 },
        { type: "bar", label: "Alış + masraf", data: m.purchases.map(function (v, i) { return v + m.expenses[i]; }), backgroundColor: "#d7a3a8", borderRadius: 3, barPercentage: 0.75, categoryPercentage: 0.7, order: 2 },
        { type: "line", label: "Kâr", data: m.profit, borderColor: C.stamp, backgroundColor: C.stamp, borderWidth: 2.5, tension: 0.35, pointRadius: 0, pointHoverRadius: 5, order: 1 }
      ]
    },
    options: {
      animation: anim, interaction: { mode: "index", intersect: false },
      scales: { x: { grid: noGrid, border: { display: false } }, y: { grid: grid, border: { display: false }, ticks: { padding: 8, callback: function (v) { return compact.format(v); } } } },
      plugins: { legend: { position: "top", align: "end" }, tooltip: { callbacks: { label: function (c) { return " " + c.dataset.label + ": " + money(c.parsed.y); } } } }
    }
  });

  new Chart(document.getElementById("cashChart"), {
    type: "line",
    data: { labels: m.labels, datasets: [
      { label: "Giren", data: m.cash_in, borderColor: C.in, backgroundColor: "rgba(15,122,82,.10)", fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2 },
      { label: "Çıkan", data: m.cash_out, borderColor: C.out, backgroundColor: "rgba(180,35,47,.06)", fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2 }
    ] },
    options: { animation: anim, interaction: { mode: "index", intersect: false },
      scales: { x: { grid: noGrid, border: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 12 } }, y: { grid: grid, border: { display: false }, ticks: { callback: function (v) { return compact.format(v); } } } },
      plugins: { legend: { position: "top", align: "end" }, tooltip: { callbacks: { label: function (c) { return " " + c.dataset.label + ": " + money(c.parsed.y); } } } } }
  });

  var a = data.aging;
  new Chart(document.getElementById("agingChart"), {
    type: "bar",
    data: { labels: a.labels, datasets: [
      { label: "Alacak", data: a.receivable, backgroundColor: C.in, borderRadius: 3 },
      { label: "Borç", data: a.payable, backgroundColor: C.out, borderRadius: 3 }
    ] },
    options: { indexAxis: "y", animation: anim,
      scales: { x: { grid: grid, border: { display: false }, ticks: { callback: function (v) { return compact.format(v); } } }, y: { grid: noGrid, border: { display: false } } },
      plugins: { legend: { position: "top", align: "end" }, tooltip: { callbacks: { label: function (c) { return " " + c.dataset.label + ": " + money(c.parsed.x); } } } } }
  });
})();
