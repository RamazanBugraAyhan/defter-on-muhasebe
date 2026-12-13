/* Şifre alanının altındaki kuralları yazarken işaretler; hata varsa ilk hatalı alana götürür.
   Asıl kontrol sunucuda yapılır, bu yalnızca kullanıcıya önceden yol gösterir. */
(function () {
  var COMMON = ["12345678", "123456789", "1234567890", "password", "qwerty", "qwerty123", "1q2w3e4r", "11111111", "00000000", "parola", "sifre"];

  document.querySelectorAll("[data-pw-rules]").forEach(function (list) {
    var input = list.parentElement.querySelector("input[type=password]");
    if (!input) return;
    var form = input.form;
    function field(name) { var el = form && form.querySelector("[name=" + name + "]"); return el ? el.value.toLowerCase() : ""; }

    function check() {
      var pw = input.value, low = pw.toLowerCase();
      list.querySelectorAll("li").forEach(function (li) {
        var ok;
        switch (li.dataset.rule) {
          case "MinimumLengthValidator": ok = pw.length >= +li.dataset.min; break;
          case "NumericPasswordValidator": ok = !/^\d+$/.test(pw); break;
          case "CommonPasswordValidator": ok = COMMON.indexOf(low) === -1; break;
          case "UserAttributeSimilarityValidator":
            var u = field("username"), e = field("email").split("@")[0];
            ok = !((u.length > 2 && low.indexOf(u) !== -1) || (e.length > 2 && low.indexOf(e) !== -1));
            break;
        }
        li.classList.toggle("ok", !!pw && ok);
        li.classList.toggle("bad", !!pw && !ok);
      });
    }
    input.addEventListener("input", check);
  });

  var firstError = document.querySelector(".field.has-error input, .field.has-error select");
  if (firstError) {
    firstError.focus({ preventScroll: true });
    firstError.closest(".field").scrollIntoView({ block: "center", behavior: "smooth" });
  }
})();
