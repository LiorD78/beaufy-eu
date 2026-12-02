#!/usr/bin/env python3
"""Doporučené ceny na beaufy.eu z Atlasu (ERP).

Zdroj: Atlas RPC public.beaufy_web_prices() – aktuální DMC (Kč) a naplánované
změny (crm.scheduled_price_changes, valid_from). Pro každý kód APA se použije
cena platná k dnešnímu dni (Europe/Prague).

Na stránkách se mění:
  * <span data-apa="KÓD">CENA</span>
  * "lowPrice"/"highPrice" v JSON-LD podle min/max cen na stránce
  * "Doporučená cena od N Kč" v meta popisech (min cena na stránce)

Použití: python3 update-prices.py [--date YYYY-MM-DD] [--offline]
Výstup: vypíše změny; exit 0. prices.json = poslední stažený snapshot.
"""
import datetime, glob, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

ATLAS_URL = "https://vcjbhkxuctbwmtdphprm.supabase.co/rest/v1/rpc/beaufy_web_prices"
# Publishable (veřejný) klíč – RPC vrací jen veřejné doporučené ceny.
ATLAS_KEY = os.environ.get("ATLAS_PUBLISHABLE_KEY", "sb_publishable_kSn-uWLl0lNX4x-E_xlVeQ_l4x5JH4h")
ROOT = os.path.dirname(os.path.abspath(__file__))
SNAPSHOT = os.path.join(ROOT, "prices.json")


def fetch():
    req = urllib.request.Request(ATLAS_URL, data=b"{}", method="POST", headers={
        "apikey": ATLAS_KEY, "Authorization": f"Bearer {ATLAS_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.load(r)
    if not rows:
        raise RuntimeError("Atlas vrátil prázdný ceník")
    rows.sort(key=lambda x: (x["apa_code"], x["valid_from"]))
    with open(SNAPSHOT, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    return rows


def effective(rows, day):
    best = {}
    for r in rows:
        if r["valid_from"] <= day:
            cur = best.get(r["apa_code"])
            if cur is None or r["valid_from"] >= cur[0]:
                best[r["apa_code"]] = (r["valid_from"], int(round(float(r["dmc_czk"]))))
    return {k: v[1] for k, v in best.items()}


def main():
    args = sys.argv[1:]
    day = datetime.datetime.now(ZoneInfo("Europe/Prague")).date().isoformat()
    if "--date" in args:
        day = args[args.index("--date") + 1]
    if "--offline" in args:
        rows = json.load(open(SNAPSHOT, encoding="utf-8"))
    else:
        rows = fetch()
    prices = effective(rows, day)
    changed = []
    for path in sorted(glob.glob(os.path.join(ROOT, "**", "*.html"), recursive=True)):
        if "/_originals/" in path:
            continue
        s = open(path, encoding="utf-8").read()
        if "data-apa=" not in s:
            continue
        orig = s
        missing = []

        def sub(m):
            apa = m.group(1)
            if apa not in prices:
                missing.append(apa)
                return m.group(0)
            return f'<span data-apa="{apa}">{prices[apa]}</span>'
        s = re.sub(r'<span data-apa="(\d+)">(\d+)</span>', sub, s)
        page = [int(v) for v in re.findall(r'<span data-apa="\d+">(\d+)</span>', s)]
        if page:
            lo, hi = min(page), max(page)
            s = re.sub(r'("lowPrice":\s*")\d+(")', rf'\g<1>{lo}\g<2>', s)
            s = re.sub(r'("highPrice":\s*")\d+(")', rf'\g<1>{hi}\g<2>', s)
            s = re.sub(r'(Doporučená cena od )\d+( Kč)', rf'\g<1>{lo}\g<2>', s)
        if missing:
            print(f"VAROVÁNÍ {os.path.relpath(path, ROOT)}: APA bez ceny v Atlasu: {', '.join(sorted(set(missing)))}")
        if s != orig:
            open(path, "w", encoding="utf-8").write(s)
            changed.append(os.path.relpath(path, ROOT))
    print(f"Ceny k {day}: změněno {len(changed)} stránek" + (": " + ", ".join(changed) if changed else ""))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as fh:
            fh.write(f"changed={'true' if changed else 'false'}\n")
            fh.write(f"pages={' '.join(changed)}\n")


if __name__ == "__main__":
    main()
