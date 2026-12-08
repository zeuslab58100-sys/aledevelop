#!/usr/bin/env python3
"""SuperEnalotto Statistiche: aggiorna l'archivio delle estrazioni e crea data/superenalotto.json.

- data/archivio.json  = tutte le estrazioni dal 2010 (6 numeri, Jolly, SuperStar)
- ad ogni esecuzione legge le ultime estrazioni da superenalotto.com e aggiunge quelle nuove
- se il sito non risponde, ricalcola comunque le statistiche dall'archivio

Solo statistiche: nessuna previsione.
"""
import json, os, re, sys, itertools, collections, datetime, urllib.request, html as htmlmod, random

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
ARCH = os.path.join(DATA, "archivio.json")
OUT = os.path.join(DATA, "superenalotto.json")
MESI = {m: i + 1 for i, m in enumerate("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split())}
GIOCO = "superenalotto"
GIORNI_ESTR = (1, 3, 4, 5)  # martedi, giovedi, venerdi, sabato
COSTO = 1.0           # euro per combinazione
COSTO_STAR = 0.5      # SuperStar


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (SuperEnalotto Statistiche updater)",
                                               "Accept-Language": "it-IT,it;q=0.9"})
    return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")


BLOCK = re.compile(r'<div class="boxarchiveDate">\s*(\d+)\s+(\w+)\s+(\d{4})\s*</div>(.*?)(?=<div class="boxarchiveDate">|</body>)', re.S)
JACK = re.compile(r'topBarJackpotValueNumber">\s*([\d.]+)\s*<')
NUM = re.compile(r'<div class="boxArchiveNumber( [^"]*)?">\s*(\d+)')


def parse_page(text):
    out = []
    for g, mese, anno, body in BLOCK.findall(text):
        if mese.lower() not in MESI:
            continue
        nums, jolly, star = [], None, None
        for cls, n in NUM.findall(body):
            cls = cls or ""
            if "Red" in cls:
                jolly = int(n)
            elif "star" in cls:
                star = int(n)
            else:
                nums.append(int(n))
        if len(nums) == 6 and jolly and all(1 <= x <= 90 for x in nums):
            out.append({"d": f"{anno}/{MESI[mese.lower()]:02d}/{int(g):02d}", "n": sorted(nums), "j": jolly, "s": star})
    return out


def update_archive():
    arch = json.load(open(ARCH)) if os.path.exists(ARCH) else []
    have = {x["d"] for x in arch}
    nuove = []
    jackpot = None
    anno = datetime.date.today().year
    for url in ("https://www.superenalotto.com/archivio",
                f"https://www.superenalotto.com/archivio/estrazioni-{anno}"):
        try:
            text = fetch(url)
            m = JACK.search(text)
            if m and jackpot is None:
                jackpot = int(m.group(1).replace(".", ""))
            for x in parse_page(text):
                if x["d"] not in have:
                    have.add(x["d"]); nuove.append(x)
        except Exception as e:  # il sito non risponde: si usa l'archivio
            print("ATTENZIONE: non riesco a leggere", url, "->", e)
    if nuove:
        arch.extend(nuove)
        arch.sort(key=lambda x: x["d"])
        with open(ARCH, "w") as f:
            json.dump(arch, f, separators=(",", ":"))
    print("Nuove estrazioni:", len(nuove), "- Jackpot:", jackpot)
    return arch, jackpot


def ritardi(seqs, N):
    last = [-1] * 91
    mx = [0] * 91
    for i, nums in enumerate(seqs):
        for n in nums:
            mx[n] = max(mx[n], i - last[n] - 1)
            last[n] = i
    rit = [N - 1 - last[n] for n in range(91)]
    return rit[1:], [max(mx[n], rit[n]) for n in range(1, 91)]


def freq(seqs):
    c = [0] * 91
    for nums in seqs:
        for n in nums:
            c[n] += 1
    return c[1:]


def scelte(prima, data):
    """Le giocate statistiche (6 numeri) usando SOLO le estrazioni precedenti."""
    N = len(prima)
    last = [-1] * 91
    for i, x in enumerate(prima):
        for n in x["n"]:
            last[n] = i
    rit = sorted(range(1, 91), key=lambda n: (-(N - 1 - last[n]), n))
    f = collections.Counter(n for x in prima[-100:] for n in x["n"])
    fre = sorted(range(1, 91), key=lambda n: (-f[n], n))
    caso = random.Random("se" + data).sample(range(1, 91), 10)
    # liste di 10 numeri in ordine di classifica: i primi k sono il sistema da k numeri
    return {"R": rit[:10], "F": fre[:10], "C": caso}


# Calendario speciale (chiesto da Alessandro l'08/12/2026): giorni festivi senza estrazione ("salta")
# ed estrazioni straordinarie o di recupero in giorni diversi dal solito ("extra").
# Il file e' calendario-estrazioni.json nella cartella principale del sito.
CAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "calendario-estrazioni.json")


def calendario(gioco):
    try:
        c = json.load(open(CAL)).get(gioco, {})
    except Exception:
        c = {}
    return set(c.get("salta", [])), set(c.get("extra", []))


def prossima_data(ultima):
    salta, extra = calendario(GIOCO)
    d = datetime.date(*map(int, ultima.split("/")))
    for _ in range(60):
        d += datetime.timedelta(days=1)
        s = d.strftime("%Y/%m/%d")
        if s in salta:
            continue
        if d.weekday() in GIORNI_ESTR or s in extra:
            return s


def main():
    arch, jackpot = update_archive()
    jack_agg = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    if not jackpot and os.path.exists(OUT):  # sito non raggiungibile: tengo l'ultimo valore noto
        try:
            old = json.load(open(OUT))
            jackpot, jack_agg = old.get("jackpot"), old.get("jackpotAgg")
        except Exception:
            pass
    if not arch:
        sys.exit("Archivio vuoto")
    N = len(arch)
    seqs = [x["n"] for x in arch]
    rit, mx = ritardi(seqs, N)
    jrit, jmx = ritardi([[x["j"]] for x in arch], N)
    star = [x for x in arch if x.get("s")]
    srit, smx = ritardi([[x["s"]] for x in star], len(star))

    # coppie: frequenza (ultime 1000) e ritardo (tutto lo storico)
    cf = collections.Counter()
    for nums in seqs[-1000:]:
        cf.update(itertools.combinations(nums, 2))
    clast = {}
    for i, nums in enumerate(seqs):
        for c in itertools.combinations(nums, 2):
            clast[c] = i
    crit = lambda c: N - 1 - clast.get(c, -1)
    coppieFreq = [[a, b, k, crit((a, b))] for (a, b), k in cf.most_common(20)]
    coppieRit = [[a, b, crit((a, b))] for a, b in sorted(itertools.combinations(range(1, 91), 2), key=lambda c: -crit(c))[:20]]
    tf = collections.Counter()
    for nums in seqs[-1000:]:
        tf.update(itertools.combinations(nums, 3))
    terzineFreq = [[*t, k] for t, k in tf.most_common(15)]

    # verifica delle giocate: punti (numeri presi su 6) per ogni estrazione, dal 2011
    WARM = 150
    KS = (6, 7, 8, 10)
    punti = {m: {str(k): [0] * (k + 1) for k in KS} for m in "RFC"}
    verifiche = []
    for i in range(WARM, N):
        g = scelte(arch[:i], arch[i]["d"])
        u = set(arch[i]["n"])
        rec = {"d": arch[i]["d"], "n": arch[i]["n"], "j": arch[i]["j"], "s": arch[i].get("s"), "g": {}}
        for m in "RFC":
            for k in KS:
                punti[m][str(k)][sum(1 for n in g[m][:k] if n in u)] += 1
            rec["g"][m] = g[m]
        if i >= N - 12:
            verifiche.append(rec)
    verifiche.reverse()
    nd = prossima_data(arch[-1]["d"])

    out = {
        "dal": arch[0]["d"], "ultima": arch[-1]["d"], "totale": N,
        "costo": COSTO, "costoStar": COSTO_STAR,
        "jackpot": jackpot, "jackpotAgg": jack_agg,
        "ultime": arch[-30:][::-1],
        "rit": rit, "maxRit": mx,
        "fAll": freq(seqs), "f100": freq(seqs[-100:]), "f500": freq(seqs[-500:]), "f1000": freq(seqs[-1000:]),
        "jolly": {"rit": jrit, "maxRit": jmx, "fAll": freq([[x["j"]] for x in arch])},
        "star": {"rit": srit, "maxRit": smx, "fAll": freq([[x["s"]] for x in star]), "n": len(star)},
        "coppieFreq": coppieFreq, "coppieRit": coppieRit, "terzineFreq": terzineFreq,
        "punti": punti, "prove": N - WARM, "verifiche": verifiche,
        "prossima": {"data": nd, "g": scelte(arch, nd)},
        "pari": sum(1 for nums in seqs for n in nums if n % 2 == 0), "somme": [sum(n) for n in seqs[-200:]],
    }
    os.makedirs(DATA, exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print("OK", out["ultima"], N, "estrazioni ->", OUT)


if __name__ == "__main__":
    main()
