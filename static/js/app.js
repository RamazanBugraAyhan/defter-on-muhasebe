/* Defter — ortak arayüz davranışları (GSAP). Hareket kişiliği: kurumsal; imza eğrisi power3.out, süreler 0.12 / 0.24 / 0.48 sn. */
(function () {
  "use strict";
  var hasGsap = typeof gsap !== "undefined";
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.Defter = window.Defter || {};
  Defter.reduce = reduce;
  if (hasGsap) gsap.defaults({ ease: "power3.out", duration: 0.24 });

  // Türkçe para biçimi
  var fmt = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  Defter.money = function (v) { return fmt.format(v).replace("-", "−"); };

  // Sayı sayacı: data-count="1234.56"
  Defter.countUp = function (el, delay) {
    var target = parseFloat(el.getAttribute("data-count"));
    if (isNaN(target)) return;
    if (!hasGsap || reduce) { el.textContent = Defter.money(target); return; }
    var obj = { v: 0 };
    gsap.to(obj, { v: target, duration: 0.9, delay: delay || 0, ease: "power2.out",
      onUpdate: function () { el.textContent = Defter.money(obj.v); } });
  };

  // Bildirimler: sağdan kayarak gelir, 5 sn sonra kendiliğinden kapanır
  function dismiss(t) {
    if (!t || t.dataset.closing) return;
    t.dataset.closing = "1";
    if (hasGsap && !reduce) gsap.to(t, { x: 24, autoAlpha: 0, duration: 0.18, ease: "power2.in", onComplete: function () { t.remove(); } });
    else t.remove();
  }
  var toasts = document.querySelectorAll(".toast");
  if (toasts.length) {
    if (hasGsap && !reduce) gsap.from(toasts, { x: 40, autoAlpha: 0, duration: 0.42, stagger: 0.08, ease: "back.out(1.4)" });
    toasts.forEach(function (t) {
      var btn = t.querySelector(".js-toast-close");
      if (btn) btn.addEventListener("click", function () { dismiss(t); });
      if (!t.classList.contains("toast-error")) setTimeout(function () { dismiss(t); }, 5000);
    });
  }

  // Seçim değişince formu gönder
  document.querySelectorAll(".js-autosubmit").forEach(function (el) {
    el.addEventListener("change", function () { el.form.requestSubmit ? el.form.requestSubmit() : el.form.submit(); });
  });

  // Yazdır düğmesi
  document.querySelectorAll(".js-print").forEach(function (b) { b.addEventListener("click", function () { window.print(); }); });

  // Kaşe: ödeme/iptal damgası basılır gibi iner (kullanıcı eylemi sonrası)
  var stamp = document.querySelector(".stamp[data-animate]");
  if (stamp && hasGsap && !reduce) {
    gsap.fromTo(stamp, { scale: 2.1, autoAlpha: 0, rotation: -4, filter: "blur(6px)" },
      { scale: 1, autoAlpha: 0.78, rotation: -12, filter: "blur(0px)", duration: 0.42, ease: "power4.in", delay: 0.25,
        onComplete: function () {
          gsap.fromTo(stamp.closest(".sheet"), { x: -3 }, { x: 0, duration: 0.3, ease: "elastic.out(1, 0.3)" });
        } });
  }

  // İlerleme çubukları
  document.querySelectorAll("[data-progress]").forEach(function (el) {
    var p = Math.max(0, Math.min(1, parseFloat(el.getAttribute("data-progress")) || 0));
    el.style.transform = "scaleX(" + p + ")";
    if (hasGsap && !reduce) gsap.from(el, { scaleX: 0, duration: 0.7, delay: 0.15, ease: "power3.out" });
  });
})();

/* 'Diğer (kendim yazacağım)' seçilince yazı kutusunu aç */
(function () {
  "use strict";
  function sync(sel) {
    var box = sel.parentNode.querySelector(".creatable-input");
    if (!box) return;
    var on = sel.value === "__new__";
    var wasHidden = box.hidden;
    box.hidden = !on;
    box.required = on;
    if (on && wasHidden) {
      box.focus();
      if (typeof gsap !== "undefined" && !Defter.reduce) gsap.from(box, { y: -6, autoAlpha: 0, duration: 0.24 });
    }
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches && e.target.matches(".creatable select")) sync(e.target);
  });
  document.querySelectorAll(".creatable select").forEach(sync);
})();

/* Tahsilat/ödeme formunda: seçilen cariye ait faturaları göster */
(function () {
  "use strict";
  var contact = document.getElementById("id_contact");
  var invoice = document.getElementById("id_invoice");
  if (!contact || !invoice || !invoice.querySelector("option[data-contact]")) return;
  var amount = document.getElementById("id_amount");
  function filter() {
    var c = contact.value;
    invoice.querySelectorAll("option[data-contact]").forEach(function (o) {
      var show = !c || c === "__new__" ? !c : o.getAttribute("data-contact") === c;
      o.hidden = !show; o.disabled = !show;
    });
    var cur = invoice.selectedOptions[0];
    if (cur && cur.disabled) invoice.value = "";
  }
  contact.addEventListener("change", filter);
  invoice.addEventListener("change", function () {
    var o = invoice.selectedOptions[0];
    if (o && o.getAttribute("data-remaining") && amount && !amount.value) amount.value = o.getAttribute("data-remaining");
    if (o && o.getAttribute("data-contact") && !contact.value) { contact.value = o.getAttribute("data-contact"); filter(); }
  });
  filter();
})();
