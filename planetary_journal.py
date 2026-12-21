#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Planetary memory journal engine v0.3 — fusion: слияние осколков в новом окне."""
import json, sys

QUANTUM = 10
CORE_THRESHOLD = 3 * QUANTUM
SPLIT_COST = 2
FUSION_COST = 2
MIN_SPLIT_W = 2
CONF_THRESHOLD = 0.5
N_DEFAULT = 4
EVENT_TYPES = {"header","marker","confirmation","tick","emission","materialization","split","fusion"}

def level_of(mass):
    return mass // QUANTUM

class Engine:
    def __init__(self):
        self.markers, self.dead, self.emissions = {}, {}, {}
        self.audit, self.mass_in, self.entropy = [], 0.0, 0.0
        self.journal_id, self.header_seen = None, 0
        self.split_parents = {}
        self.stats = {"lines":0,"markers":0,"events":0,"bad_lines":0,"dupe_ids":0,"unknown_skipped":0}

    def log(self, kind, msg): self.audit.append((kind, msg))

    def register_marker(self, ev, lineno):
        mid = ev.get("id")
        if mid in self.markers or mid in self.dead:
            self.stats["dupe_ids"] += 1
            self.log("REJECT", f"строка {lineno}: дубль id {mid} — отклонён (id не переиспользуются)")
            return True
        self.markers[mid] = ev; self.stats["markers"] += 1
        return True

    def apply(self, line, lineno):
        self.stats["lines"] += 1
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            self.stats["bad_lines"] += 1
            self.log("WARN", f"строка {lineno}: битый JSON — пропущена, журнал продолжен")
            return True
        t = ev.get("type", ev.get("kind"))
        # маркер = тело: у него есть status и payload; type — семантический тип, не событие
        if "status" in ev and "payload" in ev and t not in EVENT_TYPES:
            return self.register_marker(ev, lineno)
        if t == "header":
            self.header_seen += 1
            if self.header_seen == 1:
                self.journal_id = ev.get("journal_id", "?")
                self.log("OK", f"заголовок принят: журнал '{self.journal_id}'")
                return True
            self.log("FATAL", f"строка {lineno}: второй заголовок — повреждение, загрузка прервана")
            return False
        self.stats["events"] += 1
        h = {"confirmation":self.ev_confirmation,"tick":self.ev_tick,"emission":self.ev_emission,
             "materialization":self.ev_materialization,"split":self.ev_split,"fusion":self.ev_fusion}.get(t)
        if h is None:
            self.stats["unknown_skipped"] += 1
            self.log("WARN", f"строка {lineno}: неизвестный тип '{t}' — пропущен (forward-compat)")
            return True
        h(ev, lineno)
        return True

    def ev_confirmation(self, ev, ln):
        add = float(ev.get("mass_add", 0))
        for mid in ev.get("refs", []):
            m = self.markers.get(mid)
            if not m or m.get("status") in ("noise","dead"):
                self.log("REJECT", f"строка {ln}: подтверждение {mid} — тело не найдено или мертво"); continue
            st = m.get("status")
            m["cycles"] = m.get("cycles",0) + 1
            m["mass"] = round(m.get("mass",0) + add, 6)
            self.mass_in += add
            m["idle"] = 0
            if st == "ring" and m["cycles"] >= m.get("n", N_DEFAULT) + 1:
                m["status"] = "orbit"
                self.log("TRANSIT", f"{mid}: ring -> orbit (cycles {m['cycles']} >= n+1={m.get('n',N_DEFAULT)+1})")
            if m.get("status") == "orbit":
                m["level"] = level_of(m["mass"])
                if m["mass"] >= CORE_THRESHOLD:
                    m["status"] = "core"; m.pop("level", None)
                    self.log("TRANSIT", f"{mid}: orbit -> CORE COLLAPSE (mass {m['mass']} >= {CORE_THRESHOLD})")

    def ev_tick(self, ev, ln):
        for mid, m in list(self.markers.items()):
            if m.get("status") == "ring":
                m["idle"] = m.get("idle",0) + 1
                if m["idle"] >= m.get("n", N_DEFAULT):
                    m["status"] = "noise"
                    self.dead[mid] = m; del self.markers[mid]
                    self.log("TRANSIT", f"{mid}: ring -> NOISE (idle >= n), тело оставлено в журнале")

    def ev_emission(self, ev, ln):
        tr = ev.get("mass_transfer", {}); parent = tr.get("from")
        amount = float(tr.get("amount",0))
        m = self.markers.get(parent)
        if not m: self.log("REJECT", f"строка {ln}: эмиссия — родитель {parent} не найден"); return
        if m["mass"] < amount:
            self.log("REJECT", f"строка {ln}: эмиссия — у {parent} масса {m['mass']} < {amount}"); return
        lv_before = m.get("level")
        m["mass"] = round(m["mass"] - amount, 6)
        self.entropy += amount
        if m.get("status") == "orbit": m["level"] = level_of(m["mass"])
        self.log("TRANSIT", f"{parent}: эмиссия -{amount} -> энтропия, mass={m['mass']}, level {lv_before}->{m.get('level')}")
        self.emissions[ev["id"]] = ev

    def ev_materialization(self, ev, ln):
        em = self.emissions.get((ev.get("refs") or [None])[0])
        if not em: self.log("REJECT", f"строка {ln}: эмиссия {ev.get('refs')} не найдена в туманности"); return
        if ev.get("trigger",{}).get("same_session_as_emission"):
            self.log("REJECT", f"строка {ln}: материализация ОТКЛОНЕНА — та же сессия, что эмиссия (эхо)"); return
        conf = ev.get("judge",{}).get("confidence",0)
        if conf < CONF_THRESHOLD:
            self.log("HOLD", f"строка {ln}: уверенность {conf} < {CONF_THRESHOLD} — payload остаётся в туманности"); return
        child = ev.get("child")
        self.markers[child] = {"v":1,"id":child,"type":"materialized","status":"ring","cycles":0,
            "idle":0,"n":N_DEFAULT,"mass":0,"refs":[em["id"],em["refs"][0]],"payload":em.get("payload")}
        del self.emissions[em["id"]]
        self.log("BIRTH", f"{child}: коллапс вероятности (judge {conf}), родословная [{em['id']}, {em['refs'][0]}]")

    def ev_split(self, ev, ln):
        tgt = (ev.get("refs") or [None])[0]
        shards = ev.get("shards", []); w = ev.get("w", len(shards))
        m = self.markers.get(tgt)
        if not m: self.log("REJECT", f"строка {ln}: расщепление {tgt} — тело не найдено или мертво"); return
        if m.get("status") != "core":
            self.log("REJECT", f"строка {ln}: расщепление {tgt} ОТКЛОНЕНО — статус '{m.get('status')}', расщеплять можно только в core"); return
        if w < MIN_SPLIT_W:
            self.log("REJECT", f"строка {ln}: расщепление ОТКЛОНЕНО — w={w} < {MIN_SPLIT_W}"); return
        total = m["mass"] - SPLIT_COST*w
        if total <= 0: self.log("REJECT", f"строка {ln}: массы не хватает на цену диссоциации"); return
        per = total // w; remainder = total - per*w
        for sid in shards:
            self.markers[sid] = {"v":1,"id":sid,"type":"shard","status":"ring","cycles":0,"idle":0,
                "n":N_DEFAULT,"mass":per,"refs":[tgt],"payload":m.get("payload")}
            self.split_parents[sid] = tgt
            self.log("BIRTH", f"{sid}: осколок {tgt}, масса {per}, cycles=0 (история не делится)")
        gone = SPLIT_COST*w + remainder
        self.entropy += gone
        self.dead[tgt] = m; del self.markers[tgt]
        self.log("TRANSIT", f"{tgt}: DISSOLVED, в энтропию ушло {gone} (цена {SPLIT_COST}x{w} + остаток {remainder})")

    def ev_fusion(self, ev, ln):
        shards = ev.get("refs", []); child = ev.get("child")
        conf = ev.get("judge",{}).get("confidence",0)
        missing = [s for s in shards if s not in self.markers]
        if missing: self.log("REJECT", f"строка {ln}: слияние ОТКЛОНЕНО — не найдены: {missing}"); return
        parents = set()
        for s in shards:
            p = self.split_parents.get(s)
            if not p:
                self.log("REJECT", f"строка {ln}: слияние ОТКЛОНЕНО — {s} не осколок расщепления"); return
            parents.add(p)
        if len(parents) != 1:
            self.log("REJECT", f"строка {ln}: слияние ОТКЛОНЕНО — осколки разных ядер {parents}"); return
        if ev.get("trigger",{}).get("same_session_as_split"):
            self.log("REJECT", f"строка {ln}: слияние ОТКЛОНЕНО — та же сессия, что расщепление (эхо)"); return
        if conf < CONF_THRESHOLD:
            self.log("HOLD", f"строка {ln}: уверенность {conf} < {CONF_THRESHOLD} — слияние не совершено"); return
        total = sum(self.markers[s]["mass"] for s in shards)
        cost = FUSION_COST * (len(shards)-1)
        newmass = round(total - cost, 6)
        self.entropy += cost
        for s in shards: self.dead[s] = self.markers[s]; del self.markers[s]
        status = "core" if newmass >= CORE_THRESHOLD else "orbit"
        new = {"v":1,"id":child,"type":"fused","status":status,"cycles":0,"idle":0,"n":N_DEFAULT,
               "mass":newmass,"refs":shards+[list(parents)[0]],"payload":ev.get("payload")}
        if status == "orbit": new["level"] = level_of(newmass)
        fdn = ev.get("foundation")
        if fdn: new["foundation_for"] = fdn
        self.markers[child] = new
        self.log("BIRTH", f"{child}: FUSION {len(shards)} осколков: {total}-{cost}={newmass} -> {status.upper()}"
                 + (f"; ФУНДАМЕНТ контекста окна {fdn}" if fdn else ""))

    def balance(self):
        return self.mass_in, sum(m["mass"] for m in self.markers.values()), self.entropy

    def report(self):
        mi, bodies, ent = self.balance()
        print(f"=== ОТЧЁТ === журнал '{self.journal_id}'")
        print(f"живых тел: {len(self.markers)} | мёртвых: {len(self.dead)} | туманность: {len(self.emissions)}")
        for mid, m in sorted(self.markers.items()):
            extra = f" lvl{m['level']}" if m.get("status")=="orbit" else ""
            fdn = f" [ФУНДАМЕНТ окна {m['foundation_for']}]" if m.get("foundation_for") else ""
            print(f"  {mid}: {m['status']}{extra} mass={m['mass']} cycles={m['cycles']} idle={m['idle']}{fdn}")
        ok = abs(mi - (bodies+ent)) < 1e-9
        print(f"БАЛАНС: вход {mi} = тела {bodies} + энтропия {ent} -> {'СХОДИТСЯ' if ok else 'РАСХОЖДЕНИЕ!'}")
        s = self.stats
        print(f"статистика: строки {s['lines']}, маркеры {s['markers']}, события {s['events']}, "
              f"битые {s['bad_lines']}, дубли id {s['dupe_ids']}, неизвестные {s['unknown_skipped']}")
        return ok

def run(path):
    eng = Engine(); alive = True
    for i, line in enumerate(open(path, encoding="utf-8").read().splitlines(), 1):
        if not line.strip(): continue
        alive = eng.apply(line, i)
        if not alive: break
    ok = eng.report()
    print("\n=== АУДИТ ПЕРЕХОДОВ ===")
    for k, msg in eng.audit: print(f"[{k}] {msg}")
    return ok

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "journal.jsonl"
    sys.exit(0 if run(path) else 1)
