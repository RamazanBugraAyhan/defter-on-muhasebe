/* Defter — oturum zaman aşımı. Son işlemden (sunucuya giden istek) itibaren süre sayar;
   klavye/fare kullanımı sırasında oturumu sessizce uzatır, gerçekten boşta kalınca
   son 60 saniyede uyarı gösterir. Açık sekmeler localStorage üzerinden ortak sayar. */
(function () {
  "use strict";
  var dlg = document.getElementById("timeout-dialog");
  if (!dlg) return;
  var IDLE = parseInt(dlg.getAttribute("data-idle"), 10) * 1000;
  var WARN = Math.min(60000, IDLE / 3);
  var KEY = "defter:lastActivity";
  var url = dlg.getAttribute("data-keepalive");
  var loginUrl = dlg.getAttribute("data-login");
  var countEl = document.getElementById("timeout-count");
  var token = dlg.querySelector("input[name=csrfmiddlewaretoken]").value;
  var lastLocal = Date.now(), lastPing = Date.now(), userActive = false, expired = false;

  function getLast() {
    var v = 0; try { v = parseInt(localStorage.getItem(KEY), 10) || 0; } catch (e) {}
    return Math.max(v, lastLocal);
  }
  function setLast(t) { lastLocal = t; try { localStorage.setItem(KEY, String(t)); } catch (e) {} }
  setLast(Date.now()); // bu sayfa yüklendi = sunucu süreyi sıfırladı

  function open() { if (!dlg.open) { if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", ""); dlg.querySelector(".js-keepalive").focus(); } }
  function close() { if (dlg.open) { if (dlg.close) dlg.close(); else dlg.removeAttribute("open"); } }

  function ping() {
    lastPing = Date.now();
    return fetch(url, { method: "POST", credentials: "same-origin",
      headers: { "X-CSRFToken": token, "X-Requested-With": "fetch" } })
      .then(function (r) {
        if (r.status === 401) { goLogin(); return; }
        if (r.ok) { setLast(Date.now()); close(); }
      }).catch(function () {});
  }
  function goLogin() { if (expired) return; expired = true; window.location.href = loginUrl + "&next=" + encodeURIComponent(location.pathname + location.search); }

  // Kullanıcı sayfada bir şeyler yapıyorsa (form dolduruyorsa) oturumu arka planda uzat
  ["keydown", "pointerdown", "wheel", "touchstart"].forEach(function (ev) {
    window.addEventListener(ev, function () { userActive = true; }, { passive: true });
  });

  dlg.querySelector(".js-keepalive").addEventListener("click", function () { userActive = false; ping(); });
  dlg.addEventListener("cancel", function (e) { e.preventDefault(); ping(); }); // Esc = uzat

  setInterval(function () {
    if (expired) return;
    var now = Date.now(), remaining = IDLE - (now - getLast());
    if (userActive && !dlg.open && now - lastPing > 60000) { userActive = false; ping(); return; }
    if (remaining <= 0) {
      // Sunucu tarafı oturumu zaten kapatacak; sayfayı yenileyince giriş ekranına düşer.
      if (remaining <= -2000) { close(); window.location.reload(); expired = true; }
      return;
    }
    if (remaining <= WARN) { countEl.textContent = Math.ceil(remaining / 1000); open(); }
    else close();
  }, 1000);
})();
