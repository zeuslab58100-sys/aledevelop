#!/usr/bin/env python3
"""Scarica l'archivio ufficiale del Lotto (Brightstar) e crea data/lotto.json
con le statistiche usate dalla web app.

Uso:  python build_data.py               (scarica da internet)
      python build_data.py archivio.zip  (usa un file locale)
"""
import io, json, sys, zipfile, urllib.request, itertools, collections, datetime, os

URL = "https://www.brightstarlottery.it/STORICO_ESTRAZIONI_LOTTO/storico01-oggi.zip"
RUOTE = ["BA", "CA", "FI", "GE", "MI", "NA", "PA", "RM", "TO", "VE", "RN"]
NOMI = {"BA": "Bari", "CA": "Cagliari", "FI": "Firenze", "GE": "Genova", "MI": "Milano",
        "NA": "Napoli", "PA": "Palermo", "RM": "Roma", "TO": "Torino", "VE": "Venezia",
        "RN": "Nazionale"}
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "lotto.json")


def load_text():
    if len(sys.argv) > 1:
        raw = open(sys.argv[1], "rb").read()
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (LottoStat updater)"})
        raw = urllib.request.urlopen(req, timeout=60).read()
    z = zipfile.ZipFile(io.BytesIO(raw))
    return z.read(z.namelist()[0]).decode("latin-1")


def parse(text):
    draws = collections.OrderedDict()  # date -> {ruota: [5 numeri]}
    for line in text.splitlines():
        p = line.strip().split("\t")
        if len(p) != 7 or p[1] not in RUOTE:
            continue
        draws.setdefault(p[0], {})[p[1]] = [int(x) for x in p[2:]]
    return sorted(draws.items())


def stats_for(seq):
    """seq: lista (ordinata) di estrazioni per una ruota, ognuna = lista di 5 numeri."""
    N = len(seq)
    last_idx = [None] * 91
    max_rit = [0] * 91
    for i, nums in enumerate(seq):
        for n in nums:
            gap = i - (last_idx[n] if last_idx[n] is not None else -1) - 1
            max_rit[n] = max(max_rit[n], gap)
            last_idx[n] = i
    rit = [0] * 91
    for n in range(1, 91):
        li = last_idx[n] if last_idx[n] is not None else -1
        rit[n] = N - 1 - li
        max_rit[n] = max(max_rit[n], rit[n])

    def freq(k):
        c = [0] * 91
        for nums in seq[-k:]:
            for n in nums:
                c[n] += 1
        return c[1:]

    # ambi e terni (ultime 1000 estrazioni)
    amb = collections.Counter()
    ter = collections.Counter()
    for nums in seq[-1000:]:
        s = sorted(nums)
        amb.update(itertools.combinations(s, 2))
        ter.update(itertools.combinations(s, 3))
    # ritardo di ogni ambo (su tutto lo storico)
    amb_last = {}
    for i, nums in enumerate(seq):
        for a in itertools.combinations(sorted(nums), 2):
            amb_last[a] = i
    def amb_rit(a):
        return N - 1 - amb_last.get(a, -1)
    top_amb = [[a[0], a[1], c, amb_rit(a)] for a, c in amb.most_common(20)]
    all_pairs = list(itertools.combinations(range(1, 91), 2))
    rit_amb = sorted(all_pairs, key=lambda a: -amb_rit(a))[:20]
    top_rit_amb = [[a[0], a[1], amb_rit(a)] for a in rit_amb]
    top_ter = [[t[0], t[1], t[2], c] for t, c in ter.most_common(15)]
    return {
        "n": N,
        "rit": rit[1:],
        "maxRit": max_rit[1:],
        "f100": freq(100), "f500": freq(500), "f1000": freq(1000),
        "ambiFreq": top_amb, "ambiRit": top_rit_amb, "terniFreq": top_ter,
    }


def backtest(seq, warm=200):
    """Simula: prima di ogni estrazione gioca i k numeri più in ritardo (k=1..5)
    e conta quante volte sarebbero usciti TUTTI. Confronto onesto con il caso."""
    last = [-1] * 91
    hits = [0] * 6
    tests = 0
    for i, nums in enumerate(seq):
        if i >= warm:
            order = sorted(range(1, 91), key=lambda n: (-(i - 1 - last[n]), n))
            s = set(nums)
            tests += 1
            for k in range(1, 6):
                if all(n in s for n in order[:k]):
                    hits[k] += 1
        for n in nums:
            last[n] = i
    return {"prove": tests, "vinte": hits[1:]}


def main():
    draws = parse(load_text())
    out = {
        "dal": draws[0][0], "ultima": draws[-1][0], "totaleEstrazioni": len(draws),
        "nomi": NOMI, "ruote": RUOTE,
        "ultime": [{"data": d, "r": {r: v[r] for r in RUOTE if r in v}} for d, v in draws[-12:]][::-1],
        "stat": {},
    }
    for r in RUOTE:
        seq = [v[r] for d, v in draws if r in v]
        out["stat"][r] = stats_for(seq)
        out["stat"][r]["storia"] = backtest(seq)
    # "Tutte le ruote": un numero esce se compare su almeno una delle 10 ruote (esclusa Nazionale)
    seq_all = [sorted({n for r in RUOTE[:10] if r in v for n in v[r]}) for d, v in draws]
    N = len(seq_all)
    last, mx = [-1] * 91, [0] * 91
    for i, nums in enumerate(seq_all):
        for n in nums:
            mx[n] = max(mx[n], i - last[n] - 1)
            last[n] = i
    rit = [N - 1 - last[n] for n in range(91)]
    out["tutte"] = {"rit": rit[1:], "maxRit": [max(mx[n], rit[n]) for n in range(1, 91)]}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print("OK", out["ultima"], len(draws), "estrazioni ->", OUT)


if __name__ == "__main__":
    main()
