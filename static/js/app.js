(function () {
  "use strict";
  var root = document.documentElement;

  // ---- light / dark toggle (choice remembered in localStorage) ----
  function setTheme(t) {
    root.setAttribute("data-bs-theme", t);
    try { localStorage.setItem("dlms-theme", t); } catch (e) {}
    document.querySelectorAll("[data-theme-toggle] i").forEach(function (i) {
      i.className = "bi " + (t === "dark" ? "bi-sun" : "bi-moon-stars");
    });
    document.dispatchEvent(new CustomEvent("themechange", { detail: t }));
  }
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-theme-toggle]");
    if (btn) setTheme(root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark");

    var toggle = e.target.closest("[data-sidebar-toggle]");
    var sb = document.getElementById("sidebar"), bd = document.getElementById("sidebarBackdrop");
    if (toggle && sb) { sb.classList.toggle("open"); bd.classList.toggle("show"); }
    else if (e.target === bd && sb) { sb.classList.remove("open"); bd.classList.remove("show"); }
  });
  setTheme(root.getAttribute("data-bs-theme") || "light");

  // ---- confirm dialogs on destructive forms ----
  document.addEventListener("submit", function (e) {
    var msg = e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  // ---- prevent double submits ----
  document.addEventListener("submit", function (e) {
    var f = e.target;
    if (e.defaultPrevented || f.hasAttribute("data-allow-resubmit")) return;
    setTimeout(function () {
      f.querySelectorAll("button[type=submit]").forEach(function (b) { b.disabled = true; });
    }, 0);
  });

  // ---- auto-dismiss success alerts ----
  setTimeout(function () {
    document.querySelectorAll(".alert-success[data-autoclose]").forEach(function (a) {
      if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(a).close();
    });
  }, 6000);

  // ---- quiz countdown: server owns the deadline; this is only a display + convenience auto-submit ----
  var timer = document.getElementById("quizTimer");
  if (timer) {
    var deadline = new Date(timer.dataset.deadline).getTime();
    var offset = Date.now() - new Date(timer.dataset.now).getTime(); // correct for client clock skew
    var form = document.getElementById("quizForm");
    var tick = function () {
      var left = Math.max(0, Math.round((deadline - (Date.now() - offset)) / 1000));
      var m = Math.floor(left / 60), s = left % 60;
      timer.textContent = m + ":" + (s < 10 ? "0" : "") + s;
      if (left <= 60) timer.classList.add("text-danger");
      if (left === 0) { clearInterval(iv); window.__quizSubmitting = true; form.submit(); }
    };
    var iv = setInterval(tick, 1000); tick();
  }
  var quizForm = document.getElementById("quizForm");
  if (quizForm) {
    quizForm.addEventListener("submit", function () { window.__quizSubmitting = true; });
    window.addEventListener("beforeunload", function (e) { if (!window.__quizSubmitting) { e.preventDefault(); e.returnValue = ""; } });
    var answered = function () {
      var n = new Set(Array.from(quizForm.querySelectorAll("input[type=radio]:checked")).map(function (r) { return r.name; })).size;
      var el = document.getElementById("answeredCount"); if (el) el.textContent = n;
    };
    quizForm.addEventListener("change", answered); answered();
  }

  // ---- question editor: switch between MCQ and True/False ----
  var qtype = document.getElementById("id_question_type");
  if (qtype) {
    var mcq = document.getElementById("mcqOptions"), tf = document.getElementById("tfOptions"), correct = document.getElementById("id_correct");
    var sync = function () {
      var isTf = qtype.value === "tf";
      mcq.classList.toggle("d-none", isTf); tf.classList.toggle("d-none", !isTf);
      var cur = correct.value;
      if (isTf && cur !== "true" && cur !== "false") { correct.value = "true"; }
      if (!isTf && (cur === "true" || cur === "false")) { correct.value = "1"; }
      document.querySelectorAll("input[name=correct_radio]").forEach(function (r) { r.checked = (r.value === correct.value) && !r.closest(".d-none"); });
    };
    document.querySelectorAll("input[name=correct_radio]").forEach(function (r) {
      r.addEventListener("change", function () { correct.value = r.value; });
    });
    qtype.addEventListener("change", sync); sync();
  }
})();
