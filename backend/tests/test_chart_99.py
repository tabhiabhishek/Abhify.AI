"""9.9 dev.5: "Chart this". Windows reads CSV, TSV, text and Excel files into table rows (/media/chart, nothing stored);
the Web and Windows page draws them as SVG (frontend/chart-ui.js, checked in Node): one y-axis from zero, the fixed
colour order, pies folded into "Other" after 7 slices, a hover title on every mark and the summary as the label."""
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _xlsx(rows: list[list[str]]) -> bytes:
    """A minimal workbook (shared strings, one sheet) like Excel writes."""
    strings, cells = [], []
    for r, row in enumerate(rows, 1):
        cs = []
        for c, v in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if v.replace(".", "", 1).isdigit():
                cs.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                strings.append(v)
                cs.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
        cells.append(f'<row r="{r}">{"".join(cs)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {ns}><sheets><sheet name="Sales" sheetId="1"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>{"".join(cells)}</sheetData></worksheet>')
    return b.getvalue()


def _client():
    from fastapi.testclient import TestClient
    import main
    return TestClient(main.app)


def test_files_become_table_rows(migrated):
    c = _client()
    r = c.post("/media/chart", files={"file": ("sales.xlsx", _xlsx([["Month", "Sales"], ["Jan", "1250"], ["Feb", "1400"]]), "application/octet-stream")}).json()
    assert r == {"name": "sales.xlsx", "sheet": "Sales", "rows": [["Month", "Sales"], ["Jan", "1250"], ["Feb", "1400"]]}
    r = c.post("/media/chart", files={"file": ("t.csv", b"Region,Target\nNorth,40\nSouth,55", "text/csv")}).json()
    assert r["rows"] == [["Region", "Target"], ["North", "40"], ["South", "55"]] and r["sheet"] is None
    r = c.post("/media/chart", files={"file": ("ocr.txt", "Jan 1 ,250\nFeb 1,400".encode("utf-16"), "text/plain")}).json()
    assert r["rows"] == [["Jan", "1,250"], ["Feb", "1,400"]]                       # not split at the thousands comma
    for name, data in (("a.pdf", b"%PDF"), ("e.csv", b""), ("big.txt", b"x" * (10 * 1024 * 1024 + 1)), ("bad.xlsx", b"PK no zip")):
        assert c.post("/media/chart", files={"file": (name, data, "application/octet-stream")}).status_code == 422, name


def test_the_svg_follows_the_drawing_rules():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node isn't installed")
    mods = {k: (ROOT / "frontend" / f).resolve().as_uri() for k, f in (("mc", "media-core.js"), ("ui", "chart-ui.js"))}
    script = f"""globalThis.PLATFORM = 'web';
const mc = await import({json.dumps(mods['mc'])}); const ui = await import({json.dumps(mods['ui'])});
const bar = mc.chartSeries(mc.rowsFromText('Region,Target,Actual\\nNorth,40,38\\nEast,30,-4'));
const line = mc.chartSeries(mc.rowsFromText('Month Sales\\nJan 10\\nFeb 12\\nMar 9'));
const pie = mc.chartSeries(mc.rowsFromText('Item,Amount\\nA,90\\nB,80\\nC,70\\nD,60\\nE,50\\nF,40\\nG,30\\nH,20\\nI,10'), 'pie');
console.log(JSON.stringify({{ bar: ui.chartSvg(bar), barLegend: ui.legendHtml(bar), line: ui.chartSvg(line), lineLegend: ui.legendHtml(line),
  pie: ui.chartSvg(pie), slices: ui.pieSlices(pie), table: ui.tableHtml(bar), step: [ui.niceStep(17), ui.niceStep(2000), ui.niceStep(0)], kinds: [bar.kind, line.kind, pie.kind] }}));"""
    out = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["kinds"] == ["bar", "line", "pie"] and r["step"] == [5, 500, 1]
    assert r["bar"].count('class="cbar hit s1"') == 2 and r["bar"].count('class="cbar hit s2"') == 2            # fixed order by series
    assert 'class="bar ' not in r["bar"]                                                                      # the app's .bar style would flatten it
    assert "<title>East · Actual: -4</title>" in r["bar"] and 'role="img"' in r["bar"] and "aria-label=\"Bar chart" in r["bar"]
    assert "Target" in r["barLegend"] and r["lineLegend"] == ""                                               # a legend only for 2+ series
    assert r["line"].count("<polyline") == 1 and r["line"].count('class="pt hit s1"') == 3
    assert [s["slot"] for s in r["slices"]] == [1, 2, 3, 4, 5, 6, 7, 8] and r["slices"][-1]["label"] == "Other (2)" and r["slices"][-1]["value"] == 30
    assert r["pie"].count("<path") == 8 and "Other (2): 30" in r["pie"]
    assert "<td class=\"num\">-4</td>" in r["table"]
    css = (ROOT / "frontend" / "styles.css").read_text(encoding="utf-8")
    assert css.count("--chart-1:") == 3 and ".chart-svg rect.cbar" in css                                     # dark, light, system light
    sw = (ROOT / "frontend" / "sw.js").read_text(encoding="utf-8")
    assert "'./chart-ui.js'" in sw
