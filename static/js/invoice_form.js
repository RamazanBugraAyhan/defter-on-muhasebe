/* Fatura formu: kalem ekle/sil, ürün seçince fiyat doldur, canlı toplam. */
(function () {
  "use strict";
  var form = document.getElementById("invoice-form");
  if (!form) return;
  var body = document.getElementById("line-body");
  var tpl = document.getElementById("line-template");
  var total = form.querySelector("#id_lines-TOTAL_FORMS");
  var products = JSON.parse(document.getElementById("product-data").textContent);
  var priceKey = form.getAttribute("data-price-key");
  var reduce = Defter.reduce, hasGsap = typeof gsap !== "undefined";
  var num = function (el) { var v = parseFloat((el && el.value || "").replace(",", ".")); return isNaN(v) ? 0 : v; };
  var r2 = function (v) { return Math.round((v + Number.EPSILON) * 100) / 100; };
  var shown = {};

  function setMoney(id, value) {
    var el = document.getElementById(id);
    var from = shown[id] || 0;
    shown[id] = value;
    if (!hasGsap || reduce) { el.textContent = Defter.money(value); return; }
    var o = { v: from };
    gsap.to(o, { v: value, duration: 0.35, ease: "power2.out", onUpdate: function () { el.textContent = Defter.money(o.v); } });
  }

  function recalc() {
    var sub = 0, disc = 0, vat = 0;
    body.querySelectorAll("tr.line").forEach(function (row) {
      var del = row.querySelector('input[name$="-DELETE"]');
      if (del && del.checked) return;
      var q = num(row.querySelector('input[name$="-quantity"]'));
      var p = num(row.querySelector('input[name$="-unit_price"]'));
      var d = num(row.querySelector('input[name$="-discount_rate"]'));
      var k = num(row.querySelector('input[name$="-vat_rate"]'));
      var gross = r2(q * p), da = r2(gross * d / 100), net = gross - da, va = r2(net * k / 100);
      sub += gross; disc += da; vat += va;
      row.querySelector(".line-total").textContent = Defter.money(net + va);
    });
    setMoney("t-sub", sub); setMoney("t-disc", disc); setMoney("t-vat", vat); setMoney("t-total", sub - disc + vat);
  }

  function bind(row) {
    var sel = row.querySelector('select[name$="-product"]');
    if (sel) sel.addEventListener("change", function () {
      var p = products[sel.value];
      if (!p) return;
      var set = function (suffix, v) { var el = row.querySelector('[name$="-' + suffix + '"]'); if (el) el.value = v; };
      var desc = row.querySelector('[name$="-description"]');
      if (desc && !desc.value) desc.value = p.name;
      set("unit", p.unit); set("unit_price", p[priceKey]); set("vat_rate", p.vat);
      if (!num(row.querySelector('[name$="-quantity"]'))) set("quantity", "1");
      recalc();
      if (hasGsap && !reduce) gsap.fromTo(row.querySelectorAll("input"), { backgroundColor: "#ede8fb" }, { backgroundColor: "#ffffff", duration: 0.6, stagger: 0.03 });
    });
    row.querySelector(".js-del").addEventListener("click", function () {
      var alive = body.querySelectorAll("tr.line:not(.removed)").length;
      if (alive <= 1) return;
      var del = row.querySelector('input[name$="-DELETE"]');
      var finish = function () {
        if (row.dataset.fresh) { row.remove(); renumber(); } else { del.checked = true; row.classList.add("removed"); }
        recalc();
      };
      if (hasGsap && !reduce) gsap.to(row, { autoAlpha: 0, x: -16, duration: 0.18, ease: "power2.in", onComplete: finish });
      else finish();
    });
  }

  function renumber() {
    var rows = body.querySelectorAll("tr.line");
    rows.forEach(function (row, i) {
      row.querySelectorAll("[name^='lines-']").forEach(function (el) {
        el.name = el.name.replace(/lines-\d+-/, "lines-" + i + "-");
        if (el.id) el.id = el.id.replace(/lines-\d+-/, "lines-" + i + "-");
      });
    });
    total.value = rows.length;
  }

  function addLine() {
    var idx = parseInt(total.value, 10);
    var html = tpl.innerHTML.replace(/__prefix__/g, idx);
    var tmp = document.createElement("tbody");
    tmp.innerHTML = html.trim();
    var row = tmp.firstElementChild;
    row.dataset.fresh = "1";
    var q = row.querySelector('[name$="-quantity"]'); if (q && !q.value) q.value = "1";
    body.appendChild(row);
    total.value = idx + 1;
    bind(row);
    if (hasGsap && !reduce) gsap.from(row, { autoAlpha: 0, y: -8, duration: 0.28 });
    var first = row.querySelector("select, input:not([type=hidden])");
    if (first) first.focus();
    recalc();
  }

  body.querySelectorAll("tr.line").forEach(bind);
  document.getElementById("add-line").addEventListener("click", addLine);
  body.addEventListener("input", recalc);
  if (!body.querySelector("tr.line")) addLine();
  recalc();
})();
