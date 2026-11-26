(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var bot, busy = false, timers = [];

  /* ---- display settings ---- */
  function save(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  var sizes = ["sm", "md", "lg", "xl"];
  function curSize() { return root.getAttribute("data-size") || "md"; }
  function setSize(d) {
    var i = Math.max(0, Math.min(sizes.length - 1, sizes.indexOf(curSize()) + d));
    root.setAttribute("data-size", sizes[i]); save("g2-size", sizes[i]);
  }
  function isDark() {
    var t = root.getAttribute("data-theme");
    if (t) return t === "dark";
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function paintTheme() { var d = isDark(); $("theme").textContent = d ? "Light" : "Dark"; $("theme").setAttribute("aria-pressed", String(d)); }
  $("size-up").onclick = function () { setSize(1); };
  $("size-down").onclick = function () { setSize(-1); };
  $("theme").onclick = function () { var n = isDark() ? "light" : "dark"; root.setAttribute("data-theme", n); save("g2-theme", n); paintTheme(); };
  paintTheme();

  /* ---- conversation ---- */
  function bubble(who, text) {
    var d = document.createElement("div");
    d.className = "msg " + who;
    var l = document.createElement("span");
    l.className = "who"; l.textContent = who === "agent" ? "Receptionist (AI)" : "Caller (you)";
    var p = document.createElement("p"); p.textContent = text;
    d.appendChild(l); d.appendChild(p);
    $("log").appendChild(d);
    $("log").scrollTop = $("log").scrollHeight;
    return d;
  }
  function fact(dt, dd, cls) {
    var a = document.createElement("dt"); a.textContent = dt;
    var b = document.createElement("dd"); b.textContent = dd; if (cls) b.className = cls;
    return [a, b];
  }
  function list(el, items) {
    el.textContent = "";
    items.forEach(function (t) { var li = document.createElement("li"); li.textContent = t; el.appendChild(li); });
  }
  function renderSummary() {
    var s = bot.summary(), f = $("facts"), R = window.G2_RULES.summary;
    f.textContent = "";
    var rows = [
      fact("Caller", s.caller_name || "Not given yet", s.caller_name ? "" : "empty"),
      fact("Phone", s.phone || "Not given yet", s.phone ? "" : "empty"),
      fact("Address", s.address || "Not given yet", s.address ? "" : "empty"),
      fact("Problem", s.issue || "Not given yet", s.issue ? "" : "empty"),
      fact("Type", s.issue_kinds.join(", ") || "Not given yet", s.issue_kinds.length ? "" : "empty"),
      fact("Urgent", s.urgent ? "Yes, flagged by the caller" : "No", s.urgent ? "leak" : ""),
      fact("Safety concern", s.safety_flag ? "Yes. Check on the caller first" : "No", s.safety_flag ? "leak" : ""),
      fact("Caller chose", R.outcome[s.outcome].replace("{slot}", s.requested_slot), s.outcome === "none" ? "empty" : "")
    ];
    rows.forEach(function (r) { f.appendChild(r[0]); f.appendChild(r[1]); });
    list($("next"), s.follow_up);
    $("open-q").hidden = !s.unanswered_questions.length;
    list($("open-list"), s.unanswered_questions);
    var st = $("state");
    st.textContent = bot.done ? s.result : "In progress";
    st.className = "state" + (bot.done ? " final" : "");
  }
  function setBusy(b) { busy = b; $("send").disabled = b; }

  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    bubble("caller", text);
    setBusy(true);
    var finish = function () {
      var out = bot.reply(text);
      bubble("agent", out);
      renderSummary();
      $("log").scrollTop = $("log").scrollHeight;
      setBusy(false);
      if (bot.done) { $("input").disabled = true; $("send").disabled = true; $("input").placeholder = "Call ended. Press Start over."; }
      else $("input").focus();
    };
    if (reduce) finish(); else timers.push(setTimeout(finish, 450));
  }
  function reset() {
    timers.forEach(clearTimeout); timers = [];
    bot = new G2Receptionist.Receptionist(window.G2_CONFIG, window.G2_RULES);
    $("log").textContent = "";
    $("input").disabled = false; $("send").disabled = false; $("input").value = "";
    $("input").placeholder = "Type what the caller says";
    busy = false;
    bubble("agent", bot.start());
    renderSummary();
    $("company").textContent = window.G2_CONFIG.company;
  }

  $("form").addEventListener("submit", function (e) { e.preventDefault(); var v = $("input").value; $("input").value = ""; send(v); });
  $("chips").addEventListener("click", function (e) { var b = e.target.closest(".chip"); if (b) send(b.getAttribute("data-say")); });
  $("restart").onclick = reset;

  var script = ["Hi, my garage door spring snapped and my car is stuck inside", "How much will that cost?", "I'm Dave Miller", "555 014 2233", "12 Oak Street, Ridgeline", "Can you come tonight?", "2", "No thanks"];
  $("play").onclick = function () {
    reset();
    var i = 0;
    (function step() {
      if (i >= script.length) return;
      send(script[i++]);
      timers.push(setTimeout(step, reduce ? 0 : 1700));
    })();
  };
  // Allow tests to skip the pacing.
  window.__g2 = { script: script };

  reset();
})();
