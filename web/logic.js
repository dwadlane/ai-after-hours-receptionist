/* After-Hours Receptionist: browser port of receptionist/logic.py.
 * Same rules file (receptionist/data/rules.json), same flow, no server.
 * tests/js/parity.test.mjs checks it against the Python transcripts. */
(function (root) {
  "use strict";
  var COLLECT = ["issue", "name", "phone", "place"];
  var WS_ODD = /[\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]/g;

  function fill(text, values) {
    Object.keys(values).forEach(function (k) {
      text = text.split("{" + k + "}").join(String(values[k]));
    });
    return text;
  }
  function strip(s) { return s.replace(/^[ \t\n\r\f\v]+|[ \t\n\r\f\v]+$/g, ""); }
  function stripChars(s, chars) {
    var a = 0, b = s.length;
    while (a < b && chars.indexOf(s.charAt(a)) >= 0) a++;
    while (b > a && chars.indexOf(s.charAt(b - 1)) >= 0) b--;
    return s.slice(a, b);
  }
  function norm(text) { return strip((text || "").replace(WS_ODD, " ")); }
  function words(s) { return s.split(/[ \t\n\r\f\v]+/).filter(Boolean); }
  function titleCase(name) {
    return words(name).map(function (w) {
      var out = "", up = true;
      for (var i = 0; i < w.length; i++) {
        var ch = w.charAt(i);
        out += up ? ch.toUpperCase() : ch.toLowerCase();
        up = ch === "-" || ch === "'" || ch === "\u2019";
      }
      return out;
    }).join(" ");
  }
  function digitsOf(s) { return s.replace(/[^0-9]/g, ""); }
  function isUpper(ch) { return ch !== "" && ch === ch.toUpperCase() && ch !== ch.toLowerCase(); }

  function Receptionist(config, rules) {
    this.rules = rules;
    this.cfg = Object.assign({ slots: [] }, config);
    this._rx = {};
    this.stage = null;
    this.done = false;
    this.status = "in_progress";
    this.name = ""; this.nameDeclined = false; this.nameTries = 0;
    this.phone = ""; this.phoneDeclined = false; this.phoneTries = 0; this.phoneMisses = 0;
    this.phoneShort = ""; this.phoneShortAsked = false; this.phoneRetry = false;
    this.address = ""; this.addressDeclined = false; this.placeTries = 0;
    this.issueText = ""; this.issueKinds = []; this.issueDeclined = false; this.issueTries = 0;
    this.urgent = false; this.safety = false;
    this.outcome = "none"; this.slot = "";
    this.unanswered = []; this.notes = [];
    this.picksFailed = 0; this.pickQuestions = 0; this.pickTies = 0;
    this.abuseTurns = 0; this.silentTurns = 0; this.extraTurns = 0;
    this.transcript = [];
  }
  var P = Receptionist.prototype;

  P.rx = function (name, pattern) {
    if (!this._rx[name]) {
      this._rx[name] = new RegExp(pattern !== undefined ? pattern : this.rules.patterns[name], "i");
    }
    return this._rx[name];
  };
  P.rxAll = function (name) { return new RegExp(this.rules.patterns[name], "gi"); };
  P.any = function (name, t) {
    var self = this;
    return this.rules.patterns[name].some(function (src, i) { return self.rx(name + "#" + i, src).test(t); });
  };
  P.anySub = function (name, t) {
    this.rules.patterns[name].forEach(function (src) { t = t.replace(new RegExp(src, "gi"), " "); });
    return t;
  };
  P.msg = function (key, extra) {
    var vals = {
      company: this.cfg.company || "",
      business_hours: this.cfg.business_hours || "",
      service_area: this.cfg.service_area || "",
      callback_promise: this.cfg.callback_promise || "",
      slot_list: this.slotList(),
      name: this.name, phone: this.phone, slot: this.slot
    };
    Object.assign(vals, extra || {});
    return fill(this.rules.messages[key], vals);
  };
  P.slotList = function () {
    return this.cfg.slots.map(function (s, i) { return "option " + (i + 1) + ", " + s; }).join("; ");
  };
  P.say = function (text) { this.transcript.push({ who: "agent", text: text }); return text; };
  P.isQuestion = function (t) { return t.indexOf("?") >= 0 || this.rx("question_start").test(t); };
  P.noteUnanswered = function (entry) { if (this.unanswered.indexOf(entry) < 0) this.unanswered.push(entry); };

  P.start = function () { this.stage = "issue"; return this.say(this.msg("greeting")); };

  P.hangup = function () { if (!this.done) this.finish("ended_early", ""); };

  P.reply = function (text) {
    if (this.stage === null) this.start();
    var t = norm(text);
    if (this.done) return this.say(this.msg("ended"));
    this.transcript.push({ who: "caller", text: t });
    if (!t) {
      this.silentTurns += 1;
      if (this.silentTurns >= 3) return this.say(this.finish("ended_early", this.msg("silence")));
      return this.say(this.msg("empty") + " " + this.prompt());
    }
    this.silentTurns = 0;
    if (this.isSafety(t)) {
      this.safety = true;
      if (COLLECT.indexOf(this.stage) >= 0) this.absorb(t);
      return this.say(this.msg("safety"));
    }
    if ((this.stage === "issue" || this.stage === "name") && !this.issueText && this.rx("wrong_number").test(t)) {
      return this.say(this.finish("ended_early", this.msg("wrong_number")));
    }
    if (COLLECT.indexOf(this.stage) >= 0 && this.isAbuse(t)) {
      this.abuseTurns += 1;
      if (this.abuseTurns >= 3) return this.say(this.finish("ended_early", this.msg("early_end")));
      return this.say(this.msg("abuse") + " " + this.prompt());
    }
    if (this.rx("urgent").test(t.replace(this.rxAll("urgent_negation"), " "))) this.urgent = true;
    if (this.stage !== "extra" && this.rx("goodbye").test(t)) {
      return this.say(this.finish("ended_early", this.msg("early_end")));
    }
    if (COLLECT.indexOf(this.stage) >= 0) return this.say(this.collect(t));
    if (this.stage === "pick") return this.say(this.pick(t));
    return this.say(this.extra(t));
  };

  P.prompt = function () {
    if (this.stage === "pick") return this.offerRetry();
    if (this.stage === "extra") return this.msg("extra");
    return COLLECT.indexOf(this.stage) >= 0 ? this.msg("prompt_" + this.stage) : "";
  };

  P.isSafety = function (t) { return this.any("safety", this.anySub("safety_ignore", t)); };
  P.isAbuse = function (t) { return this.rx("abuse").test(t) && this.classify(t).length === 0 && !/[0-9]/.test(t); };
  P.absorb = function (t) {
    this.phoneRetry = false;
    this.extract(t, []);
    var nxt = this.nextMissing();
    if (nxt) this.stage = nxt;
  };

  P.answerQuestions = function (t, parts) {
    var handled = false, isQ = this.isQuestion(t);
    if (this.rx("price").test(t)) { parts.push(this.msg("price")); this.noteUnanswered("Price: " + t); handled = true; }
    if (this.rx("timing").test(t)) { parts.push(this.msg("timing")); this.noteUnanswered("Timing: " + t); handled = true; }
    if (this.rx("human").test(t)) { parts.push(this.msg("ai_reminder")); handled = true; }
    if (isQ && this.rx("hours").test(t)) { parts.push(this.msg("hours")); handled = true; }
    if (isQ && this.rx("area").test(t)) { parts.push(this.msg("area")); handled = true; }
    if (isQ && !handled) { parts.push(this.msg("unknown")); this.noteUnanswered("Question: " + t); handled = true; }
    return handled;
  };

  P.classify = function (t) {
    var self = this, kinds = this.rules.issue_kinds;
    return Object.keys(kinds).filter(function (k) { return self.rx("kind_" + k, kinds[k].pattern).test(t); });
  };

  P.nameFrom = function (t) {
    var stop = this.rules.name_stopwords, self = this;
    var cue = this.rx("correction").test(t);
    var found = [];
    [["name_strong", false], ["name_weak", true]].forEach(function (pair) {
      var re = self.rxAll(pair[0]), m;
      while ((m = re.exec(t)) !== null) {
        var raw = m[1];
        if (pair[1] && self.stage !== "name" && !isUpper(raw.charAt(0))) continue;
        var kept = [], ws = words(raw);
        for (var j = 0; j < ws.length; j++) {
          if (stop.indexOf(ws[j].toLowerCase()) >= 0) break;
          kept.push(ws[j]);
        }
        if (kept.length) found.push([m.index, titleCase(kept.join(" "))]);
      }
    });
    if (found.length) {
      if (!cue) return found[0][1];
      var best = found[0];
      found.forEach(function (f) { if (f[0] > best[0] || (f[0] === best[0] && f[1] > best[1])) best = f; });
      return best[1];
    }
    if (this.stage === "name" && !this.isQuestion(t)) {
      var plain = strip(t.replace(/[.!,]+$/, ""));
      var okWords = words(plain).every(function (w) { return stop.indexOf(w.toLowerCase()) < 0; });
      if (this.rx("name_fallback").test(plain) && okWords && this.classify(plain).length === 0) return titleCase(plain);
    }
    return "";
  };

  P.phoneChoice = function (t, cue) {
    var re = new RegExp(this.rules.patterns.phone, "g"), m, full = [], short = [];
    while ((m = re.exec(t)) !== null) {
      var raw = m[0], d = digitsOf(raw);
      if (d.length < 7 || d.length > 15) continue;
      var uniq = {};
      d.split("").forEach(function (c) { uniq[c] = true; });
      if (this.rx("phone_shape_reject").test(strip(raw)) || Object.keys(uniq).length < 3) continue;
      (d.length >= 10 ? full : short).push(raw);
    }
    var i = cue ? -1 : 0;
    return [full.length ? full.slice(i)[0] : "", short.length ? short.slice(i)[0] : ""];
  };

  P.setPhone = function (raw, acks) {
    this.phone = stripChars(raw.replace(/\s+/g, " "), " \t\n\r\f\v");
    this.phoneDeclined = false;
    this.phoneShort = "";
    acks.push(this.msg("ack_phone"));
  };

  P.extract = function (t, acks) {
    var isQ = this.isQuestion(t), gotPhone = false, used = "";
    var cue = this.rx("correction").test(t);
    if (!this.phone || cue) {
      var pc = this.phoneChoice(t, cue), full = pc[0], short = pc[1];
      if (full && full.replace(/\s+/g, " ") !== this.phone) {
        this.setPhone(full, acks); gotPhone = true; used = full;
      } else if (full) {
        gotPhone = true; used = full;
      } else if (short && !this.phone) {
        if (this.phoneShortAsked) { this.setPhone(short, acks); gotPhone = true; used = short; }
        else { this.phoneShort = short; this.phoneShortAsked = true; this.phoneRetry = true; used = short; }
      } else if (this.stage === "phone" && !this.phone && this.phoneShort) {
        this.setPhone(this.phoneShort, acks); gotPhone = true;
      }
      if (this.stage === "phone" && !this.phone && !gotPhone && !this.phoneRetry) {
        if (this.rx("phone_decline").test(t)) this.phoneDeclined = true;
        else if (/[0-9]/.test(t)) { this.phoneTries += 1; this.phoneRetry = true; }
        else if (!isQ) this.phoneMisses += 1;
        if (this.phoneTries >= 2 || this.phoneMisses >= 4) this.phoneDeclined = true;
      }
    }
    if (!this.name) {
      var n = this.nameFrom(t);
      if (n) { this.name = n; this.nameDeclined = false; acks.push(this.msg("ack_name")); }
    } else if (cue && COLLECT.indexOf(this.stage) >= 0) {
      var n2 = this.nameFrom(t);
      if (n2 && n2 !== this.name) { this.name = n2; acks.push(this.msg("ack_name")); }
    }
    if (!this.issueText) {
      var rest = strip(t.replace(this.rx("greeting_prefix"), ""));
      var kinds = this.classify(t);
      if (kinds.length) { this.issueText = t; this.issueKinds = kinds; }
      else if (this.stage === "issue" && !isQ && words(rest).length >= 2) { this.issueText = t; this.issueKinds = ["other"]; }
      if (this.issueText) acks.unshift(this.msg(this.urgent ? "ack_issue_urgent" : "ack_issue"));
    }
    if (!this.address) {
      var src = used ? t.split(used).join(" ") : t;
      var s = this.rx("street").exec(src);
      if (s) {
        var tail = s[2], cut = this.rx("address_cut").exec(tail);
        if (cut) tail = tail.slice(0, cut.index);
        this.address = stripChars(strip(s[1] + tail), " ,");
        this.addressDeclined = false;
        acks.push(this.msg("ack_address"));
      } else if (this.stage === "place" && !isQ && !gotPhone && this.rx("letters").test(t)) {
        var cand = stripChars(strip(t.replace(this.rx("address_prefix"), "")), " .");
        if (cand && !this.rx("address_reject").test(cand)) {
          this.address = cand;
          acks.push(this.msg("ack_address"));
        } else {
          this.placeTries += 1;
          if (this.placeTries >= 2) this.addressDeclined = true;
        }
      }
    }
  };

  P.nextMissing = function () {
    if (!this.issueText && !this.issueDeclined) return "issue";
    if (!this.name && !this.nameDeclined) return "name";
    if (!this.phone && !this.phoneDeclined) return "phone";
    if (!this.address && !this.addressDeclined) return "place";
    return null;
  };

  P.collect = function (t) {
    if (this.stage === "issue" && this.rx("greeting_only").test(t)) {
      this.issueTries += 1;
      if (this.issueTries < 3) return this.msg("prompt_issue");
    }
    var before = this.stage, acks = [], parts = [];
    this.phoneRetry = false;
    this.extract(t, acks);
    var handled = this.answerQuestions(t, parts);
    if (before === "name" && !this.name && acks.length === 0 && !handled) {
      this.nameTries += 1;
      if (this.nameTries >= 2) this.nameDeclined = true;
    }
    if (before === "issue" && !this.issueText && !handled) {
      if (!this.rx("greeting_only").test(t)) this.issueTries += 1;
      if (this.issueTries >= 3) this.issueDeclined = true;
    }
    var nxt = this.nextMissing();
    var out = acks.concat(parts);
    if (nxt === null) return out.concat([this.offer()]).join(" ");
    this.stage = nxt;
    if (nxt === "phone" && this.phoneRetry && !handled) out.push(this.msg("prompt_phone_retry"));
    else if (nxt === "issue" && before === "issue" && !handled) out.push(this.msg("prompt_issue_retry"));
    else out.push(this.msg("prompt_" + nxt));
    return out.join(" ");
  };

  P.offer = function () {
    if (this.phoneDeclined && !this.phone) {
      this.outcome = "message_only"; this.stage = "extra";
      return this.msg("no_phone") + " " + this.msg("extra");
    }
    this.stage = "pick";
    return this.msg(this.cfg.slots.length ? "offer_slots" : "offer_callback");
  };
  P.offerRetry = function () { return this.msg(this.cfg.slots.length ? "offer_retry" : "offer_retry_callback"); };

  P.slotWords = function () {
    return this.cfg.slots.map(function (s) {
      var seen = {}, out = [];
      s.toLowerCase().split(/[^a-z0-9]+/).forEach(function (w) {
        if (w.length >= 4 && !seen[w]) { seen[w] = true; out.push(w); }
      });
      return out;
    });
  };

  P.parsePick = function (t) {
    var slots = this.cfg.slots, self = this;
    var low = t.toLowerCase(), slotIdx = null, tie = false;
    if (slots.length) {
      var perSlot = this.slotWords();
      var scores = perSlot.map(function (ws) { return ws.filter(function (w) { return low.indexOf(w) >= 0; }).length; });
      var best = Math.max.apply(null, scores), wordSet = null;
      if (best > 0) {
        wordSet = [];
        scores.forEach(function (sc, i) { if (sc === best) wordSet.push(i); });
      }
      var allWords = {};
      perSlot.forEach(function (ws) { ws.forEach(function (w) { allWords[w] = true; }); });
      var filler = {};
      this.rules.patterns.pick_filler.forEach(function (w) { filler[w] = true; });
      var toks = (low.match(/[a-z0-9]+/g) || []).filter(function (x) { return !filler[x] && !allWords[x]; });
      if (wordSet !== null) toks = toks.filter(function (x) { return x !== "one"; });
      var ords = this.rules.patterns.pick_ordinals.slice(0, slots.length);
      var ordinal = function (tok) {
        for (var i = 0; i < ords.length; i++) if (self.rx("ord" + i, ords[i]).test(tok)) return i;
        return null;
      };
      var ordIdx = null;
      if (toks.length === 1) ordIdx = ordinal(toks[0]);
      else if (toks.length === 2 && toks[1] === "one") ordIdx = ordinal(toks[0]);
      if (wordSet !== null) {
        if (ordIdx !== null && wordSet.indexOf(ordIdx) < 0) tie = true;
        else if (ordIdx !== null) slotIdx = ordIdx;
        else if (wordSet.length === 1) slotIdx = wordSet[0];
        else tie = true;
      } else if (ordIdx !== null) {
        slotIdx = ordIdx;
      }
    }
    var callback = this.rx("pick_callback").test(t), message = this.rx("pick_message").test(t);
    if (slotIdx !== null || tie) {
      if (tie || callback || message) return ["tie", ""];
      return ["slot", slots[slotIdx]];
    }
    if (callback) return ["callback", ""];
    if (message || this.rx("pick_decline").test(t)) return ["message", ""];
    if (!slots.length && this.rx("pick_yes").test(t)) return ["callback", ""];
    return null;
  };

  P.applyPick = function (kind, label) {
    this.outcome = { slot: "slot", callback: "callback", message: "message_only" }[kind];
    this.slot = label;
    this.stage = "extra";
    var done = { slot: "done_slot", callback: "done_callback", message: "done_message" }[kind];
    return this.msg(done) + " " + this.msg("extra");
  };

  P.pick = function (t) {
    var choice = this.parsePick(t), parts = [];
    if (choice === null || choice[0] === "tie") {
      var handled = this.answerQuestions(t, parts);
      if (choice !== null) this.pickTies += 1;
      else if (handled) this.pickQuestions += 1;
      else this.picksFailed += 1;
      if (this.picksFailed >= 2 || this.pickQuestions >= 3 || this.pickTies >= 3) {
        this.outcome = "callback"; this.stage = "extra";
        return parts.concat([this.msg("default_callback"), this.msg("extra")]).join(" ");
      }
      if (choice !== null) return parts.concat([this.msg("offer_tie")]).join(" ");
      return parts.concat([this.offerRetry()]).join(" ");
    }
    return this.applyPick(choice[0], choice[1]);
  };

  P.closes = function (t) {
    return this.rx("no_more").test(t) && words(t).length <= 6 &&
      !this.rx("continuation").test(t) && !this.rx("change_cue").test(t);
  };

  P.extra = function (t) {
    this.extraTurns += 1;
    if (this.closes(t)) return this.finish("complete", this.closeText());
    var parts = [];
    if (this.rx("change_cue").test(t)) {
      var choice = this.parsePick(t);
      if (choice !== null && choice[0] === "tie") return this.msg("offer_tie");
      if (choice !== null && (this.phone || choice[0] === "message")) return this.applyPick(choice[0], choice[1]);
    }
    var handled = false;
    if (!this.phone) {
      var pc = this.phoneChoice(t, false), late = pc[0] || pc[1];
      if (late) { this.setPhone(late, parts); handled = true; }
    }
    handled = this.answerQuestions(t, parts) || handled;
    if (!handled) { this.notes.push(t); parts.push(this.msg("extra_noted")); }
    if (this.extraTurns >= 3) return this.finish("complete", parts.concat([this.closeText()]).join(" "));
    return parts.concat([this.msg("extra")]).join(" ");
  };
  P.closeText = function () { return this.msg(this.name ? "close" : "close_noname"); };
  P.finish = function (status, text) { this.done = true; this.stage = "done"; this.status = status; return text; };

  P.summary = function () {
    var S = this.rules.summary, self = this;
    var kinds = this.issueKinds.map(function (k) {
      return self.rules.issue_kinds[k] ? self.rules.issue_kinds[k].label : self.rules.other_label;
    });
    var follow = [];
    if (this.safety) follow.push(S.follow_safety);
    if (this.urgent) follow.push(S.follow_urgent);
    if (this.outcome === "slot") follow.push(fill(S.follow_slot, { slot: this.slot }));
    else if (this.outcome === "callback") follow.push(fill(S.follow_callback, { callback_promise: this.cfg.callback_promise || "" }));
    else if (this.outcome === "message_only") follow.push(S.follow_message);
    if (!this.phone) follow.push(S.follow_nophone);
    if (this.unanswered.length) follow.push(fill(S.follow_questions, { n: this.unanswered.length }));
    if (!follow.length) follow.push(S.follow_none);
    return {
      company: this.cfg.company || "",
      status: this.status,
      result: S.result[this.status],
      ai_disclosed: true,
      caller_name: this.name,
      phone: this.phone,
      address: this.address,
      issue: this.issueText,
      issue_kinds: kinds,
      urgent: this.urgent,
      safety_flag: this.safety,
      outcome: this.outcome,
      requested_slot: this.outcome === "slot" ? this.slot : "",
      unanswered_questions: this.unanswered.slice(),
      notes: this.notes.slice(),
      follow_up: follow,
      transcript: this.transcript.slice()
    };
  };

  P.summaryText = function () {
    var s = this.summary(), S = this.rules.summary;
    var outLabel = fill(S.outcome[s.outcome], { slot: s.requested_slot });
    var lines = [
      S.title + ": " + s.company,
      "Result: " + s.result,
      "Caller: " + (s.caller_name || "Not given"),
      "Phone: " + (s.phone || "Not given"),
      "Address: " + (s.address || "Not given"),
      "Problem: " + (s.issue || "Not given"),
      "Type: " + (s.issue_kinds.join(", ") || "Not given"),
      "Urgent: " + (s.urgent ? "Yes" : "No"),
      "Safety concern: " + (s.safety_flag ? "Yes" : "No"),
      "What the caller chose: " + outLabel,
      "Questions I could not answer: " + (s.unanswered_questions.join(" | ") || "None"),
      "Extra notes: " + (s.notes.join(" | ") || "None"),
      "Next steps for the Owner:"
    ].concat(s.follow_up.map(function (f) { return "  - " + f; }));
    return lines.join("\n");
  };

  var api = { Receptionist: Receptionist };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.G2Receptionist = api;
})(typeof window !== "undefined" ? window : globalThis);
