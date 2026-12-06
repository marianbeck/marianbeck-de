#!/usr/bin/env python3
"""
SAP-HCM-Cheatsheet: Liste in cheatsheet.md pflegen, daraus index.html erzeugen.

Verwendung:
    python3 cheatsheet.py           # cheatsheet.md -> index.html
    python3 cheatsheet.py --check   # nur prüfen, nichts schreiben

Markdown-Format (cheatsheet.md): eine Tabelle, eine Zeile pro Eintrag.
    | Code | Kurzbeschreibung | Tags |
    |---|---|---|
    | PA20 | Stammdaten anzeigen | Transaktionen |
    | RPLICO10 | Lohnkonto (https://...) | Reports, Tabellen |

- Tags sind durch Komma getrennt. Jeder Tag wird zu einer Ansicht (Tab),
  "Alle" zeigt alle Einträge. Ein Eintrag mit zwei Tags erscheint in beiden Tabs.
- Eine URL gehört in die Kurzbeschreibung (keine eigene Spalte). Sie wird
  im HTML automatisch als Link angezeigt.
- Zeilen mit "## " oder "# " sind Überschriften und werden ignoriert.
  Sonstiger Text außerhalb der Tabelle ist ein Fehler (Zeilennummer wird genannt).

Die HTML-Datei wird nur zwischen den Markern <!-- CS:START --> und
<!-- CS:END --> ersetzt. Kopf, Footer und Links bleiben unberührt.
"""
import html
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
MD_PATH = HERE / "cheatsheet.md"
HTML_PATH = HERE / "index.html"
START = "<!-- CS:START -->"
END = "<!-- CS:END -->"
HEADER = ("code", "kurzbeschreibung", "tags")


def slug(text):
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "x"


def esc(text):
    return html.escape(text, quote=True)


URL_RE = re.compile(r"https?://[^\s<>\"'()]+")


def linkify(text):
    """Escapt Text und macht enthaltene http(s)-URLs zu Links."""
    escaped = esc(text)
    return URL_RE.sub(lambda m: '<a href="%s" target="_blank" rel="noopener">%s</a>'
                      % (m.group(0), m.group(0)), escaped)


def parse(md_text):
    """Liefert (entries, errors). entries = [{code, desc, tags: [...]}]"""
    entries, errors = [], []
    for n, raw in enumerate(md_text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("<!--") or s.startswith("#"):
            continue
        if not s.startswith("|"):
            errors.append(f"Zeile {n}: keine Tabellenzeile: {s[:60]}")
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", c) for c in cells):
            continue  # Trennzeile
        if tuple(c.lower() for c in cells) == HEADER:
            continue  # Kopfzeile
        if len(cells) != 3:
            errors.append(f"Zeile {n}: {len(cells)} statt 3 Zellen: {s[:60]}")
            continue
        code, desc, tags_raw = cells
        if not code:
            errors.append(f"Zeile {n}: Code fehlt")
            continue
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
        if not tags:
            errors.append(f"Zeile {n}: Tag fehlt bei {code}")
            continue
        entries.append({"code": code, "desc": desc, "tags": tags})
    if not entries:
        errors.append("Keine Einträge gefunden.")
    return entries, errors


CSS = """<style>
  /* Lokal auf dieser Seite: heller Hintergrund, dunklere Hilfsschrift.
     Alle Farben unten sind mind. 4,5:1 gegen die Hintergrundfarbe bzw. die Tönung. */
  :root{--bg:#F6F6F3;--cs-muted:#55554E}
  html,body{background:#F6F6F3}
  .count, table.cs th{color:var(--cs-muted)}
  table.cs{font-size:1rem}
  table.cs th{font-size:.75rem}
  table.cs td{font-size:1rem}
  table.cs td.code{font-size:1rem}
  .views{display:flex;flex-wrap:wrap;gap:.55rem;margin:0 0 1.2rem}
  .view{font-family:var(--mono);font-size:.78rem;padding:.55rem 1rem;cursor:pointer;
    border:1px solid var(--tc);background:#FFFFFF;color:var(--tc);border-radius:4px}
  .view.active{background:var(--tb);font-weight:bold}
  .view span{margin-left:.45rem;font-weight:normal}
  .pill{display:inline-block;font-family:var(--mono);font-size:.8rem;letter-spacing:.03em;
    padding:.12rem .5rem;margin:0 .3rem .25rem 0;border:1px solid var(--tc);background:var(--tb);
    color:var(--tc);white-space:nowrap;border-radius:3px}
</style>"""

# Farbe pro Tag: (Text/Rand, Tönung). Text auf Tönung >= 4,5:1.
# Unbekannte Tags bekommen automatisch eine Farbe aus FALLBACK.
TAG_COLORS = {
    "Transaktionen": ("#1F5C44", "#E2F1EA"),  # grün
    "Reports":       ("#7A3E0A", "#F7EADB"),  # braun
    "Tabellen":      ("#1E4D8C", "#E3ECF8"),  # blau
    "ABAP":          ("#7A1F57", "#F6E4EF"),  # pflaume
    "HRFORMS":       ("#5E5200", "#F5F0CF"),  # oliv
    "Merkmale":      ("#5B2E8F", "#EEE6F8"),  # violett
}
FALLBACK = [("#333330", "#ECECE8"), ("#0F5A66", "#DFF1F3"), ("#8A2D2D", "#F8E3E3")]
ALL_COLOR = ("#2B4C3F", "#E6EEEA")  # Tab "Alle" in Seitenfarbe

JS = """<script>
(function () {
  var q = document.getElementById('q');
  var count = document.getElementById('c');
  var rows = [].slice.call(document.querySelectorAll('#t tbody tr'));
  var views = [].slice.call(document.querySelectorAll('.view'));
  var view = 'all';
  function inView(r) {
    return view === 'all' || r.getAttribute('data-tags').split(' ').indexOf(view) !== -1;
  }
  function render() {
    var term = q.value.trim().toLowerCase(), shown = 0, possible = 0;
    rows.forEach(function (r) {
      var v = inView(r);
      if (v) possible++;
      var hit = v && (!term || r.textContent.toLowerCase().indexOf(term) !== -1);
      r.classList.toggle('hide', !hit);
      if (hit) shown++;
    });
    views.forEach(function (b) {
      b.classList.toggle('active', b.getAttribute('data-view') === view);
    });
    count.textContent = shown + ' von ' + possible + ' Einträgen';
  }
  views.forEach(function (b) {
    b.addEventListener('click', function () {
      view = b.getAttribute('data-view');
      render();
    });
  });
  q.addEventListener('input', render);
  render();
})();
</script>"""


def render_block(entries):
    # Tags -> Slug und Anzahl; Reihenfolge: häufigste zuerst, dann alphabetisch
    counts = {}
    for e in entries:
        for t in e["tags"]:
            counts[t] = counts.get(t, 0) + 1
    tag_order = sorted(counts, key=lambda t: (-counts[t], t.lower()))
    tag_slug = {t: slug(t) for t in tag_order}
    colors = {}
    fb = 0
    for t in tag_order:
        if t in TAG_COLORS:
            colors[t] = TAG_COLORS[t]
        else:
            colors[t] = FALLBACK[fb % len(FALLBACK)]
            fb += 1

    def style(fg_bg):
        return 'style="--tc:%s;--tb:%s"' % fg_bg

    tabs = ['<button type="button" class="view active" data-view="all" %s>Alle<span>%d</span></button>'
            % (style(ALL_COLOR), len(entries))]
    for t in tag_order:
        tabs.append('<button type="button" class="view" data-view="%s" %s>%s<span>%d</span></button>'
                    % (tag_slug[t], style(colors[t]), esc(t), counts[t]))

    body = []
    for e in entries:
        pills = "".join('<span class="pill" %s>%s</span>' % (style(colors[t]), esc(t)) for t in e["tags"])
        data = " ".join(tag_slug[t] for t in e["tags"])
        body.append('      <tr data-tags="%s"><td class="code">%s</td><td>%s</td><td>%s</td></tr>'
                    % (data, esc(e["code"]), linkify(e["desc"]), pills))

    parts = [
        CSS,
        '  <input class="filter" id="q" type="search" placeholder="Filtern: PA30, Lohnart, Cluster, Buchung …" '
        'autocomplete="off" aria-label="Liste filtern">',
        '  <div class="views">' + "".join(tabs) + "</div>",
        '  <table class="cs" id="t">',
        "    <thead>",
        "      <tr><th>Code</th><th>Kurzbeschreibung</th><th>Tags</th></tr>",
        "    </thead>",
        "    <tbody>",
        *body,
        "    </tbody>",
        "  </table>",
        '  <p class="count" id="c"></p>',
        JS,
    ]
    return "\n".join(parts)


def main():
    check_only = "--check" in sys.argv
    entries, errors = parse(MD_PATH.read_text(encoding="utf-8"))
    for e in errors:
        print("FEHLER:", e)
    if errors:
        print("Abbruch wegen Fehlern. index.html unverändert.")
        return 1
    tags = sorted({t for e in entries for t in e["tags"]})
    print(f"{len(entries)} Einträge, {len(tags)} Tags: {', '.join(tags)}")
    if check_only:
        print("Check OK, nichts geschrieben.")
        return 0

    page = HTML_PATH.read_text(encoding="utf-8")
    if START not in page or END not in page:
        print(f"Marker {START} / {END} fehlen in index.html.")
        return 1
    before, rest = page.split(START, 1)
    _, after = rest.split(END, 1)
    new_page = before + START + "\n" + render_block(entries) + "\n  " + END + after
    HTML_PATH.write_text(new_page, encoding="utf-8")
    print(f"Geschrieben: {HTML_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
