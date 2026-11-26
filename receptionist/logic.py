"""Conversation logic for the After-Hours Receptionist.

Plain Python, standard library only. No voice, no network, no keys.
The wording and the patterns live in data/rules.json, which the browser
demo (web/logic.js) reads too, so both versions behave the same.

Matching is ASCII-only for \\w, \\b, \\d and \\s (re.ASCII), and names use an explicit
letter range, so the browser version (web/logic.js) behaves the same on non-ASCII input.

Hard rules this module enforces:
  * It says it is an AI assistant in the first message.
  * It never states a price, and never promises a visit time. It can only
    offer slots that the business passes in through config["slots"], and it
    words them as requests the team still has to confirm.
  * Anything it cannot answer is written down for the Owner, not guessed.
"""
import json
import re
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
COLLECT = ("issue", "name", "phone", "place")


def load_rules():
    return json.loads((DATA_DIR / "rules.json").read_text(encoding="utf-8"))


def load_sample_config():
    return json.loads((DATA_DIR / "sample_config.json").read_text(encoding="utf-8"))


def fill(text, **values):
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


WS_ODD = re.compile("[\x1c-\x1f\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]")
WS_CHARS = " \t\n\r\f\v"


def strip(s):
    return s.strip(WS_CHARS)


def norm(text):
    """Odd Unicode spaces become plain spaces, so \\s means the same here and in the browser."""
    return strip(WS_ODD.sub(" ", text or ""))


def words(s):
    return [w for w in re.split("[ \t\n\r\f\v]+", s) if w]


def title_case(name):
    out = []
    for w in words(name):
        chars, up = [], True
        for ch in w:
            chars.append(ch.upper() if up else ch.lower())
            up = ch in "-'\u2019"
        out.append("".join(chars))
    return " ".join(out)


def digits_of(s):
    return re.sub("[^0-9]", "", s)


class Receptionist:
    def __init__(self, config=None, rules=None):
        self.rules = rules or load_rules()
        self.cfg = dict(load_sample_config() if config is None else config)
        self.cfg.setdefault("slots", [])
        self._rx_cache = {}
        self.stage = None  # issue, name, phone, place, pick, extra, done
        self.done = False
        self.status = "in_progress"
        self.name = ""
        self.name_declined = False
        self.name_tries = 0
        self.phone = ""
        self.phone_declined = False
        self.phone_tries = 0
        self.phone_misses = 0
        self.phone_short = ""
        self.phone_short_asked = False
        self.phone_retry = False
        self.address = ""
        self.address_declined = False
        self.place_tries = 0
        self.issue_text = ""
        self.issue_kinds = []
        self.issue_declined = False
        self.issue_tries = 0
        self.urgent = False
        self.safety = False
        self.outcome = "none"
        self.slot = ""
        self.unanswered = []
        self.notes = []
        self.picks_failed = 0
        self.pick_questions = 0
        self.pick_ties = 0
        self.abuse_turns = 0
        self.silent_turns = 0
        self.extra_turns = 0
        self.transcript = []

    # ---------- helpers ----------
    def _rx(self, name, pattern=None):
        key = name
        if key not in self._rx_cache:
            src = pattern if pattern is not None else self.rules["patterns"][name]
            self._rx_cache[key] = re.compile(src, re.I | re.A)
        return self._rx_cache[key]

    def _any(self, name, t):
        return any(self._rx("%s#%d" % (name, i), src).search(t) for i, src in enumerate(self.rules["patterns"][name]))

    def _msg(self, key, **extra):
        vals = {
            "company": self.cfg.get("company", ""),
            "business_hours": self.cfg.get("business_hours", ""),
            "service_area": self.cfg.get("service_area", ""),
            "callback_promise": self.cfg.get("callback_promise", ""),
            "slot_list": self._slot_list(),
            "name": self.name,
            "phone": self.phone,
            "slot": self.slot,
        }
        vals.update(extra)
        return fill(self.rules["messages"][key], **vals)

    def _slot_list(self):
        return "; ".join("option %d, %s" % (i + 1, s) for i, s in enumerate(self.cfg["slots"]))

    def _say(self, text):
        self.transcript.append({"who": "agent", "text": text})
        return text

    def _is_question(self, t):
        return "?" in t or bool(self._rx("question_start").search(t))

    def _note_unanswered(self, entry):
        if entry not in self.unanswered:
            self.unanswered.append(entry)

    # ---------- public API ----------
    def start(self):
        self.stage = "issue"
        return self._say(self._msg("greeting"))

    def hangup(self):
        """The caller dropped off. Keeps what was collected and marks the call ended."""
        if not self.done:
            self._finish("ended_early", "")

    def reply(self, text):
        if self.stage is None:
            self.start()
        t = norm(text)
        if self.done:
            return self._say(self._msg("ended"))
        self.transcript.append({"who": "caller", "text": t})
        if not t:
            self.silent_turns += 1
            if self.silent_turns >= 3:
                return self._say(self._finish("ended_early", self._msg("silence")))
            return self._say(self._msg("empty") + " " + self._prompt())
        self.silent_turns = 0
        if self._is_safety(t):
            self.safety = True
            if self.stage in COLLECT:
                self._absorb(t)
            return self._say(self._msg("safety"))
        if self.stage in ("issue", "name") and not self.issue_text and self._rx("wrong_number").search(t):
            return self._say(self._finish("ended_early", self._msg("wrong_number")))
        if self.stage in COLLECT and self._is_abuse(t):
            self.abuse_turns += 1
            if self.abuse_turns >= 3:
                return self._say(self._finish("ended_early", self._msg("early_end")))
            return self._say(self._msg("abuse") + " " + self._prompt())
        if self._rx("urgent").search(self._rx("urgent_negation").sub(" ", t)):
            self.urgent = True
        if self.stage != "extra" and self._rx("goodbye").search(t):
            return self._say(self._finish("ended_early", self._msg("early_end")))
        if self.stage in COLLECT:
            return self._say(self._collect(t))
        if self.stage == "pick":
            return self._say(self._pick(t))
        return self._say(self._extra(t))

    def _prompt(self):
        if self.stage == "pick":
            return self._offer_retry()
        if self.stage == "extra":
            return self._msg("extra")
        return self._msg("prompt_" + self.stage) if self.stage in COLLECT else ""

    def _is_safety(self, t):
        cleaned = self._any_sub("safety_ignore", t)
        return self._any("safety", cleaned)

    def _any_sub(self, name, t):
        for i, src in enumerate(self.rules["patterns"][name]):
            t = self._rx("%s#%d" % (name, i), src).sub(" ", t)
        return t

    def _is_abuse(self, t):
        return bool(self._rx("abuse").search(t)) and not self._classify(t) and not re.search("[0-9]", t)

    def _absorb(self, t):
        """A safety turn still carries details. Keep them, then carry on from where the call is."""
        self.phone_retry = False
        self._extract(t, [])
        nxt = self._next_missing()
        if nxt:
            self.stage = nxt

    # ---------- questions ----------
    def _answer_questions(self, t, parts):
        handled = False
        is_q = self._is_question(t)
        if self._rx("price").search(t):
            parts.append(self._msg("price"))
            self._note_unanswered("Price: " + t)
            handled = True
        if self._rx("timing").search(t):
            parts.append(self._msg("timing"))
            self._note_unanswered("Timing: " + t)
            handled = True
        if self._rx("human").search(t):
            parts.append(self._msg("ai_reminder"))
            handled = True
        if is_q and self._rx("hours").search(t):
            parts.append(self._msg("hours"))
            handled = True
        if is_q and self._rx("area").search(t):
            parts.append(self._msg("area"))
            handled = True
        if is_q and not handled:
            parts.append(self._msg("unknown"))
            self._note_unanswered("Question: " + t)
            handled = True
        return handled

    # ---------- collecting details ----------
    def _classify(self, t):
        return [k for k, v in self.rules["issue_kinds"].items() if self._rx("kind_" + k, v["pattern"]).search(t)]

    def _name_from(self, t):
        stop = set(self.rules["name_stopwords"])
        cue = bool(self._rx("correction").search(t))
        found = []
        for key, needs_upper in (("name_strong", False), ("name_weak", True)):
            for m in self._rx(key).finditer(t):
                raw = m.group(1)
                if needs_upper and self.stage != "name" and not raw[:1].isupper():
                    continue
                kept = []
                for w in words(raw):
                    if w.lower() in stop:
                        break
                    kept.append(w)
                if kept:
                    found.append((m.start(), title_case(" ".join(kept))))
        if found:
            return max(found)[1] if cue else found[0][1]
        if self.stage == "name" and not self._is_question(t):
            plain = strip(re.sub("[.!,]+$", "", t))
            if (
                self._rx("name_fallback").search(plain)
                and not any(w.lower() in stop for w in words(plain))
                and not self._classify(plain)
            ):
                return title_case(plain)
        return ""

    def _phone_choice(self, t, cue):
        """Returns (full, short): the chosen number with 10 or more digits, and one with 7 to 9."""
        full, short = [], []
        for m in re.finditer(self.rules["patterns"]["phone"], t, re.A):
            raw = m.group(0)
            d = digits_of(raw)
            if not 7 <= len(d) <= 15:
                continue
            if self._rx("phone_shape_reject").search(strip(raw)) or len(set(d)) < 3:
                continue
            (full if len(d) >= 10 else short).append(raw)
        index = -1 if cue else 0
        return (full[index] if full else ""), (short[index] if short else "")

    def _set_phone(self, raw, acks):
        self.phone = re.sub(r"\s+", " ", raw, flags=re.A).strip(WS_CHARS)
        self.phone_declined = False
        self.phone_short = ""
        acks.append(self._msg("ack_phone"))

    def _extract(self, t, acks):
        is_q = self._is_question(t)
        cue = bool(self._rx("correction").search(t))
        got_phone = False
        used = ""
        if not self.phone or cue:
            full, short = self._phone_choice(t, cue)
            if full and re.sub(r"\s+", " ", full, flags=re.A) != self.phone:
                self._set_phone(full, acks)
                got_phone, used = True, full
            elif full:
                got_phone, used = True, full
            elif short and not self.phone:
                if self.phone_short_asked:
                    self._set_phone(short, acks)
                    got_phone, used = True, short
                else:
                    self.phone_short, self.phone_short_asked = short, True
                    self.phone_retry = True
                    used = short
            elif self.stage == "phone" and not self.phone and self.phone_short:
                self._set_phone(self.phone_short, acks)
                got_phone = True
            if self.stage == "phone" and not self.phone and not got_phone and not self.phone_retry:
                if self._rx("phone_decline").search(t):
                    self.phone_declined = True
                elif re.search("[0-9]", t):
                    self.phone_tries += 1
                    self.phone_retry = True
                elif not is_q:
                    self.phone_misses += 1
                if self.phone_tries >= 2 or self.phone_misses >= 4:
                    self.phone_declined = True
        if not self.name:
            n = self._name_from(t)
            if n:
                self.name = n
                self.name_declined = False
                acks.append(self._msg("ack_name"))
        elif cue and self.stage in COLLECT:
            n = self._name_from(t)
            if n and n != self.name:
                self.name = n
                acks.append(self._msg("ack_name"))
        if not self.issue_text:
            rest = self._rx("greeting_prefix").sub("", t).strip(WS_CHARS)
            kinds = self._classify(t)
            if kinds:
                self.issue_text, self.issue_kinds = t, kinds
            elif self.stage == "issue" and not is_q and len(words(rest)) >= 2:
                self.issue_text, self.issue_kinds = t, ["other"]
            if self.issue_text:
                acks.insert(0, self._msg("ack_issue_urgent" if self.urgent else "ack_issue"))
        if not self.address:
            addr_src = t.replace(used, " ") if used else t
            s = self._rx("street").search(addr_src)
            if s:
                tail = s.group(2)
                cut = self._rx("address_cut").search(tail)
                if cut:
                    tail = tail[: cut.start()]
                self.address = strip(s.group(1) + tail).strip(" ,")
                self.address_declined = False
                acks.append(self._msg("ack_address"))
            elif self.stage == "place" and not is_q and not got_phone and self._rx("letters").search(t):
                cand = strip(self._rx("address_prefix").sub("", t)).strip(" .")
                if cand and not self._rx("address_reject").search(cand):
                    self.address = cand
                    acks.append(self._msg("ack_address"))
                else:
                    self.place_tries += 1
                    if self.place_tries >= 2:
                        self.address_declined = True

    def _next_missing(self):
        if not self.issue_text and not self.issue_declined:
            return "issue"
        if not self.name and not self.name_declined:
            return "name"
        if not self.phone and not self.phone_declined:
            return "phone"
        if not self.address and not self.address_declined:
            return "place"
        return None

    def _collect(self, t):
        if self.stage == "issue" and self._rx("greeting_only").search(t):
            self.issue_tries += 1
            if self.issue_tries < 3:
                return self._msg("prompt_issue")
        before = self.stage
        acks, parts = [], []
        self.phone_retry = False
        self._extract(t, acks)
        handled = self._answer_questions(t, parts)
        if before == "name" and not self.name and not acks and not handled:
            self.name_tries += 1
            if self.name_tries >= 2:
                self.name_declined = True
        if before == "issue" and not self.issue_text and not handled:
            if not self._rx("greeting_only").search(t):
                self.issue_tries += 1
            if self.issue_tries >= 3:
                self.issue_declined = True
        nxt = self._next_missing()
        out = acks + parts
        if nxt is None:
            return " ".join(out + [self._offer()])
        self.stage = nxt
        if nxt == "phone" and self.phone_retry and not handled:
            out.append(self._msg("prompt_phone_retry"))
        elif nxt == "issue" and before == "issue" and not handled:
            out.append(self._msg("prompt_issue_retry"))
        else:
            out.append(self._msg("prompt_" + nxt))
        return " ".join(out)

    # ---------- offer and pick ----------
    def _offer(self):
        if self.phone_declined and not self.phone:
            self.outcome = "message_only"
            self.stage = "extra"
            return self._msg("no_phone") + " " + self._msg("extra")
        self.stage = "pick"
        return self._msg("offer_slots" if self.cfg["slots"] else "offer_callback")

    def _offer_retry(self):
        return self._msg("offer_retry" if self.cfg["slots"] else "offer_retry_callback")

    def _slot_words(self):
        out = []
        for s in self.cfg["slots"]:
            out.append({w for w in re.split("[^a-z0-9]+", s.lower()) if len(w) >= 4})
        return out

    def _parse_pick(self, t):
        """Returns ('slot', label), ('callback', ''), ('message', ''), ('tie', '') or None.

        A bare number or ordinal only counts when it is the whole answer ("2", "the second one",
        "option 3"). Day and part-of-day words win over numbers. If the signals disagree, it is a tie
        and the caller is asked again, so a stray digit never books a slot."""
        slots = self.cfg["slots"]
        low = t.lower()
        slot_idx = None
        tie = False
        if slots:
            per_slot = self._slot_words()
            scores = [sum(1 for w in ws if w in low) for ws in per_slot]
            best = max(scores)
            word_set = [i for i, sc in enumerate(scores) if sc == best] if best > 0 else None
            all_words = set().union(*per_slot)
            filler = set(self.rules["patterns"]["pick_filler"])
            toks = [x for x in re.findall("[a-z0-9]+", low) if x not in filler and x not in all_words]
            if word_set is not None:
                toks = [x for x in toks if x != "one"]
            ord_idx = None
            ords = self.rules["patterns"]["pick_ordinals"][: len(slots)]

            def ordinal(tok):
                for i, rx in enumerate(ords):
                    if self._rx("ord%d" % i, rx).search(tok):
                        return i
                return None

            if len(toks) == 1:
                ord_idx = ordinal(toks[0])
            elif len(toks) == 2 and toks[1] == "one":
                ord_idx = ordinal(toks[0])
            if word_set is not None:
                if ord_idx is not None and ord_idx not in word_set:
                    tie = True
                elif ord_idx is not None:
                    slot_idx = ord_idx
                elif len(word_set) == 1:
                    slot_idx = word_set[0]
                else:
                    tie = True
            elif ord_idx is not None:
                slot_idx = ord_idx
        callback = bool(self._rx("pick_callback").search(t))
        message = bool(self._rx("pick_message").search(t))
        if slot_idx is not None or tie:
            if tie or callback or message:
                return ("tie", "")
            return ("slot", slots[slot_idx])
        if callback:
            return ("callback", "")
        if message or self._rx("pick_decline").search(t):
            return ("message", "")
        if not slots and self._rx("pick_yes").search(t):
            return ("callback", "")
        return None

    def _apply_pick(self, kind, label):
        self.outcome = {"slot": "slot", "callback": "callback", "message": "message_only"}[kind]
        self.slot = label
        self.stage = "extra"
        done = {"slot": "done_slot", "callback": "done_callback", "message": "done_message"}[kind]
        return self._msg(done) + " " + self._msg("extra")

    def _pick(self, t):
        choice = self._parse_pick(t)
        parts = []
        if choice is None or choice[0] == "tie":
            handled = self._answer_questions(t, parts)
            if choice is not None:
                self.pick_ties += 1
            elif handled:
                self.pick_questions += 1
            else:
                self.picks_failed += 1
            if self.picks_failed >= 2 or self.pick_questions >= 3 or self.pick_ties >= 3:
                self.outcome = "callback"
                self.stage = "extra"
                return " ".join(parts + [self._msg("default_callback"), self._msg("extra")])
            if choice is not None:
                return " ".join(parts + [self._msg("offer_tie")])
            return " ".join(parts + [self._offer_retry()])
        return self._apply_pick(*choice)

    # ---------- wrap up ----------
    def _closes(self, t):
        return (
            bool(self._rx("no_more").search(t))
            and len(words(t)) <= 6
            and not self._rx("continuation").search(t)
            and not self._rx("change_cue").search(t)
        )

    def _extra(self, t):
        self.extra_turns += 1
        if self._closes(t):
            return self._finish("complete", self._close_text())
        parts = []
        if self._rx("change_cue").search(t):
            choice = self._parse_pick(t)
            if choice is not None and choice[0] == "tie":
                return " ".join([self._msg("offer_tie")])
            if choice is not None and (self.phone or choice[0] == "message"):
                return self._apply_pick(*choice)
        handled = False
        if not self.phone:
            full, short = self._phone_choice(t, False)
            late = full or short
            if late:
                self._set_phone(late, parts)
                handled = True
        handled = self._answer_questions(t, parts) or handled
        if not handled:
            self.notes.append(t)
            parts.append(self._msg("extra_noted"))
        if self.extra_turns >= 3:
            return self._finish("complete", " ".join(parts + [self._close_text()]))
        return " ".join(parts + [self._msg("extra")])

    def _close_text(self):
        return self._msg("close" if self.name else "close_noname")

    def _finish(self, status, text):
        self.done = True
        self.stage = "done"
        self.status = status
        return text

    # ---------- summary for the Owner ----------
    def summary(self):
        S = self.rules["summary"]
        kinds = [self.rules["issue_kinds"][k]["label"] if k in self.rules["issue_kinds"] else self.rules["other_label"] for k in self.issue_kinds]
        follow = []
        if self.safety:
            follow.append(S["follow_safety"])
        if self.urgent:
            follow.append(S["follow_urgent"])
        if self.outcome == "slot":
            follow.append(fill(S["follow_slot"], slot=self.slot))
        elif self.outcome == "callback":
            follow.append(fill(S["follow_callback"], callback_promise=self.cfg.get("callback_promise", "")))
        elif self.outcome == "message_only":
            follow.append(S["follow_message"])
        if not self.phone:
            follow.append(S["follow_nophone"])
        if self.unanswered:
            follow.append(fill(S["follow_questions"], n=len(self.unanswered)))
        if not follow:
            follow.append(S["follow_none"])
        return {
            "company": self.cfg.get("company", ""),
            "status": self.status,
            "result": S["result"][self.status],
            "ai_disclosed": True,
            "caller_name": self.name,
            "phone": self.phone,
            "address": self.address,
            "issue": self.issue_text,
            "issue_kinds": kinds,
            "urgent": self.urgent,
            "safety_flag": self.safety,
            "outcome": self.outcome,
            "requested_slot": self.slot if self.outcome == "slot" else "",
            "unanswered_questions": list(self.unanswered),
            "notes": list(self.notes),
            "follow_up": follow,
            "transcript": list(self.transcript),
        }

    def summary_text(self):
        s = self.summary()
        S = self.rules["summary"]
        out_label = fill(S["outcome"][s["outcome"]], slot=s["requested_slot"])
        lines = [
            S["title"] + ": " + s["company"],
            "Result: " + s["result"],
            "Caller: " + (s["caller_name"] or "Not given"),
            "Phone: " + (s["phone"] or "Not given"),
            "Address: " + (s["address"] or "Not given"),
            "Problem: " + (s["issue"] or "Not given"),
            "Type: " + (", ".join(s["issue_kinds"]) or "Not given"),
            "Urgent: " + ("Yes" if s["urgent"] else "No"),
            "Safety concern: " + ("Yes" if s["safety_flag"] else "No"),
            "What the caller chose: " + out_label,
            "Questions I could not answer: " + (" | ".join(s["unanswered_questions"]) or "None"),
            "Extra notes: " + (" | ".join(s["notes"]) or "None"),
            "Next steps for the Owner:",
        ] + ["  - " + f for f in s["follow_up"]]
        return "\n".join(lines)
