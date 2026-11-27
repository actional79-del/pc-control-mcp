"""Turn a tools/bench.py JSON file into the before/after tables of docs/PERFORMANCE.md (markdown on stdout)."""

import json
import sys

LABELS_AR = {
    "server_info": "server_info",
    "list_directory (46 entries)": "list_directory (46 مدخلًا)",
    "search_files known name, max 1": "search_files باسم معلوم، حد 1",
    "search_files known name, max 8": "search_files باسم معلوم، حد 8",
    "run_powershell [int](2+3)": "run_powershell ‎[int](2+3)‎",
    "screenshot 800": "لقطة 800",
    "screenshot 1600": "لقطة 1600",
    "screenshot preview": "لقطة preview",
}


def cell(d):
    if not d:
        return "—"
    if "error" in d:
        return "error"
    return f"{d['median_ms']:.0f} / {d['p95_ms']:.0f}"


def table(rep, path, ar=False):
    b = rep["builds"]
    names = [x["version"] for x in b]
    head = ("| الطلب | " if ar else "| Request | ") + " | ".join(
        (f"{n} الوسيط / p95 (ms)" if ar else f"{n} median / p95 (ms)") for n in names) + (
        " | الرد KiB |" if ar else " | reply KiB |")
    lines = [head, "|---|" + "---:|" * (len(names) + 1)]
    labels = []
    for x in b:
        for k in x.get(path, {}):
            if k not in labels:
                labels.append(k)
    for k in labels:
        row = [cell(x.get(path, {}).get(k)) for x in b]
        kib = b[-1].get(path, {}).get(k, {}).get("reply_kib", "—")
        lines.append(f"| {LABELS_AR.get(k, k) if ar else k} | " + " | ".join(row) + f" | {kib} |")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rep = json.load(open(sys.argv[1], encoding="utf-8"))
    ar = len(sys.argv) > 2 and sys.argv[2] == "ar"
    for path, title, title_ar in (("http_local", "Local HTTP", "HTTP محلي"), ("stdio", "stdio", "stdio")):
        print(f"**{title_ar if ar else title}** ({rep['samples']} {'عينة' if ar else 'samples'})\n")
        print(table(rep, path, ar) + "\n")
    calc = [(x["version"], x.get("calculator_task")) for x in rep["builds"] if x.get("calculator_task")]
    if calc:
        print("| " + ("البناء | الطلبات | الوسيط (ms) | النتيجة" if ar else "Build | requests | median (ms) | shows")
              + " |\n|---|---:|---:|---|")
        for v, c in calc:
            shows = ", ".join(r.get("shows", "?") for r in c["runs"])
            print(f"| {v} | {c['calls']} | {c['median_ms']} | {shows} |")
        print()
    t = rep.get("tunnel")
    if t and "tunnel" in t:
        print(f"**{'النفق العام' if ar else 'Public tunnel'}** ({t['version']}, {t['mode']})\n")
        print("| " + ("الطلب | الوسيط / p95 (ms) | الرد KiB" if ar else "Request | median / p95 (ms) | reply KiB")
              + " |\n|---|---:|---:|")
        for k, d in t["tunnel"].items():
            print(f"| {LABELS_AR.get(k, k) if ar else k} | {cell(d)} | {d.get('reply_kib', '—')} |")
        print()


if __name__ == "__main__":
    main()
