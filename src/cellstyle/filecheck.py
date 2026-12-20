"""Check a saved figure file (PDF or SVG) from any tool, R or Python, at the size it will be printed."""
import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# Nature: https://www.nature.com/nature/for-authors/final-submission (text 5-7 pt, panel letters 8 pt bold,
# lines 0.25-1 pt, 300 dpi images, 89/183 mm); 170 mm height as in core/layout.py.
JOURNALS = {'nature': {'widths_mm': (89, 183), 'max_height_mm': 170, 'min_pt': 5, 'max_pt': 7, 'panel_pt': 8}}
MIN_PT, MIN_STROKE_PT, MIN_PPI, MM = 5, .25, 300, 25.4 / 72
LIMITS = ['Scientific meaning, colours and data marks are not judged; only text, fonts, lines, images and size.',
          'Text drawn as outlines or pixels cannot be read, so its size and overlap are not checked.']


def _scale(width_mm, height_mm, journal, target_mm, notes):
    if target_mm:
        return target_mm / width_mm
    spec = JOURNALS.get(journal)
    if spec and width_mm > max(spec['widths_mm']) + .5:
        notes.append(f'Checked as if shrunk to {max(spec["widths_mm"])} mm wide, the widest {journal} column.')
        return max(spec['widths_mm']) / width_mm
    return 1


def _strings(chars):
    """Join glyphs into runs of text: same font and size, same direction, each glyph starting where the last ended."""
    runs = []
    for ch in chars:
        a, b, c, d, e, f = ch['matrix']
        nu, nv = math.hypot(a, b), math.hypot(c, d)
        if not ch['text'].strip() or nu == 0 or nv == 0:
            continue
        u, v = (a / nu, b / nu), (c / nv, d / nv)
        length = ch['adv'] * nu
        w, h = ch['x1'] - ch['x0'], ch['bottom'] - ch['top']
        height = (w - length * abs(u[0])) / abs(v[0]) if abs(v[0]) > abs(v[1]) else (h - length * abs(u[1])) / abs(v[1])
        height = max(height, 0)
        last = runs[-1] if runs else None
        if last and last['font'] == ch['fontname'] and abs(last['height'] - height) < .05 * height + .01 and \
                abs(last['u'][0] - u[0]) + abs(last['u'][1] - u[1]) < .02:
            gap = (e - last['end'][0]) * u[0] + (f - last['end'][1]) * u[1]
            side = abs(-(e - last['end'][0]) * u[1] + (f - last['end'][1]) * u[0])
            if -.3 * height < gap < 1.2 * height and side < .3 * height:
                last['text'] += (' ' if gap > .2 * height else '') + ch['text']
                last['end'] = (e + length * u[0], f + length * u[1])
                last['length'] = (last['end'][0] - last['start'][0]) * u[0] + (last['end'][1] - last['start'][1]) * u[1]
                continue
        runs.append({'text': ch['text'], 'font': ch['fontname'], 'height': height, 'u': u, 'v': (-u[1], u[0]),
                     'start': (e, f), 'end': (e + length * u[0], f + length * u[1]), 'length': length,
                     'color': ch.get('non_stroking_color')})
    return runs


def _corners(run, shrink=.15):
    (x, y), (ux, uy), (vx, vy) = run['start'], run['u'], run['v']
    h, inset = run['height'], run['height'] * shrink
    lo, hi = -.2 * h + inset, .75 * h - inset
    return [(x + ux * s + vx * t, y + uy * s + vy * t) for s, t in
            ((inset, lo), (run['length'] - inset, lo), (run['length'] - inset, hi), (inset, hi))]


def _overlap(p, q):
    for poly in (p, q):
        for i in range(4):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % 4]
            n = (y1 - y2, x2 - x1)
            a = [n[0] * x + n[1] * y for x, y in p]
            b = [n[0] * x + n[1] * y for x, y in q]
            if max(a) <= min(b) or max(b) <= min(a):
                return False
    return True


def _family(font):
    name = font.split('+')[-1].split(',')[0]
    return re.sub(r'(?i)[-_ ]?(bold|italic|oblique|regular|roman|mt|ps|semibold|light|medium|black|condensed|narrow)+$', '', name.split('-')[0])


def _check_text(runs, page_box, scale, spec, warn, fonts):
    if not runs:
        return
    _check_sizes([(r['height'] * scale, r['text']) for r in runs], spec, warn, fonts)
    boxes = [_corners(r) for r in runs]
    pairs = [(runs[i], runs[j]) for i in range(len(runs)) for j in range(i + 1, len(runs)) if _overlap(boxes[i], boxes[j])]
    if pairs:
        shown = '; '.join(f'"{a["text"][:25]}" and "{b["text"][:25]}"' for a, b in pairs[:3])
        warn('TEXT_OVERLAP', f'{len(pairs)} pair(s) of text overlap: {shown}.')
    x0, y0, x1, y1 = page_box
    outside = [r for r, box in zip(runs, boxes) if any(not (x0 - .5 <= x <= x1 + .5 and y0 - .5 <= y <= y1 + .5) for x, y in box)]
    if outside:
        warn('TEXT_OUTSIDE_PAGE', f'{len(outside)} text item(s) run off the edge and will be cut: '
             + ', '.join(f'"{r["text"][:25]}"' for r in outside[:3]) + '.')
    families = sorted({_family(r['font']) for r in runs})
    fonts['families'] = families
    if len(families) > 2:
        warn('MIXED_FONTS', f'Text uses {len(families)} typefaces ({", ".join(families)}). Use one sans-serif typeface.')


def _check_sizes(items, spec, warn, fonts):
    small = [i for i in items if i[0] < spec['min_pt'] - .05]
    if small:
        pt, text = min(small)
        warn('TEXT_TOO_SMALL', f'{len(small)} text item(s) print below {spec["min_pt"]} pt, smallest {pt:.1f} pt '
             f'("{text[:30]}"). Make the text larger or the figure smaller.')
    if spec.get('max_pt'):
        big = [i for i in items if i[0] > spec['max_pt'] + .05 and not (len(i[1]) <= 2 and i[0] <= spec['panel_pt'] + .05)]
        if big:
            pt, text = max(big)
            warn('TEXT_TOO_LARGE', f'{len(big)} text item(s) print above {spec["max_pt"]} pt, largest {pt:.1f} pt '
                 f'("{text[:30]}"). Only panel letters may be {spec["panel_pt"]} pt.')
    if items:
        fonts['text_pt'] = [round(min(items)[0], 1), round(max(items)[0], 1)]


def _check_pdf(path, report, journal, width_mm, spec, warn):
    try:
        import pdfplumber
    except ImportError as exc:
        raise ImportError('Checking PDF files needs pdfplumber: pip install "cellstyle[export]"') from exc
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages) != 1:
            report['coverage']['limitations'].append(f'Only page 1 of {len(pdf.pages)} was checked.')
        page = pdf.pages[0]
        x0, y0, x1, y1 = map(float, page.page_obj.cropbox or page.page_obj.mediabox)
        unit = float(page.page_obj.attrs.get('UserUnit', 1) or 1)
        w, h = (x1 - x0) * MM * unit, (y1 - y0) * MM * unit
        if int(page.page_obj.attrs.get('Rotate', 0) or 0) % 180:
            w, h = h, w
        report['size_mm'] = [round(w, 1), round(h, 1)]
        scale = _scale(w, h, journal, width_mm, report['notes'])
        report['print_scale'] = round(scale, 3)
        scale *= unit
        fonts, embedded = report['fonts'], {}
        for obj in _fonts(page):
            embedded[obj['name']] = obj
        bad = sorted(n for n, o in embedded.items() if not o['embedded'] and not o['type3'])
        if bad:
            warn('FONT_NOT_EMBEDDED', f'Fonts not embedded: {", ".join(bad)}. The printer will swap them. In R save with '
                 'cairo_pdf() or ggsave(device = cairo_pdf); in matplotlib set pdf.fonttype = 42.')
        if any(o['type3'] for o in embedded.values()):
            warn('TYPE3_FONT', 'Text is stored as Type 3 glyphs that journals reject and editors cannot edit. '
                 'In matplotlib set pdf.fonttype = 42 (cellstyle themes do this).')
        fonts['embedded'] = sorted(n for n, o in embedded.items() if o['embedded'])
        runs = _strings(page.chars)
        if not runs:
            report['notes'].append('No readable text found. If the figure has labels, they were saved as outlines or pixels; '
                                   'editors need live text.')
            report['status_floor'] = 'PARTIAL'
        _check_text(runs, _shown_box(page.page_obj), scale, spec, warn, fonts)
        thin = [o for o in page.lines + page.curves + page.rects if o.get('stroke') and o.get('linewidth') is not None
                and o['linewidth'] * scale < MIN_STROKE_PT - 1e-6
                and not (o.get('fill') and str(o.get('stroking_color')) == str(o.get('non_stroking_color')))]
        if thin:
            least = min(o['linewidth'] for o in thin) * scale
            warn('LINE_TOO_THIN', f'{len(thin)} line(s) print thinner than {MIN_STROKE_PT} pt (thinnest {least:.2f} pt) and may vanish in print.')
        for im in page.images:
            sw, sh = im.get('srcsize') or (0, 0)
            ww, hh = (im['x1'] - im['x0']) * scale / 72, (im['bottom'] - im['top']) * scale / 72
            if int(page.page_obj.attrs.get('Rotate', 0) or 0) % 180:
                ww, hh = hh, ww
            ppi = min(sw / ww, sh / hh) if ww > 0 and hh > 0 and sw and sh else None
            if ppi is not None and ppi < MIN_PPI - 1:
                warn('LOW_RESOLUTION_IMAGE', f'An embedded image prints at {ppi:.0f} ppi (needs {MIN_PPI}). '
                     'Raise dpi when saving, e.g. ggsave(dpi = 600) or savefig(dpi = 600).')
        report['coverage']['checked'] += ['font embedding', 'text size at print size', 'text overlap', 'text off the page',
                                          'typefaces', 'line widths', 'image resolution']


def _shown_box(page):
    """The crop box in the coordinates pdfplumber gives glyphs: raw PDF space, turned with the page's /Rotate."""
    mx0, my0, mx1, my1 = map(float, page.mediabox)
    x0, y0, x1, y1 = map(float, page.cropbox or page.mediabox)
    turn = {0: lambda x, y: (x, y), 90: lambda x, y: (y - my0, mx1 - x),
            180: lambda x, y: (mx1 - x, my1 - y), 270: lambda x, y: (my1 - y, x - mx0)}[int(page.attrs.get('Rotate', 0) or 0) % 360]
    xs, ys = zip(*(turn(x, y) for x in (x0, x1) for y in (y0, y1)))
    return min(xs), min(ys), max(xs), max(ys)


def _fonts(page):
    out, seen = [], set()

    def walk(resources):
        from pdfminer.pdftypes import resolve1
        resources = resolve1(resources) or {}
        for ref in (resolve1(resources.get('Font')) or {}).values():
            font = resolve1(ref)
            name = str(font.get('BaseFont', font.get('Name', '?'))).strip("/'")
            if name in seen:
                continue
            seen.add(name)
            sub = resolve1(font.get('Subtype'))
            type3 = getattr(sub, 'name', str(sub)) == 'Type3'
            actual = resolve1(font['DescendantFonts'])[0] if 'DescendantFonts' in font else font
            desc = resolve1(resolve1(actual).get('FontDescriptor')) or {}
            out.append({'name': name.split('+')[-1], 'type3': type3,
                        'embedded': any(k in desc for k in ('FontFile', 'FontFile2', 'FontFile3'))})
        for ref in (resolve1(resources.get('XObject')) or {}).values():
            x = resolve1(ref)
            if hasattr(x, 'attrs') and 'Resources' in x.attrs:
                walk(x.attrs['Resources'])
    walk(page.page_obj.resources)
    return out


def _svg_mm(value):
    m = re.fullmatch(r'\s*([0-9.eE+-]+)\s*(mm|cm|in|pt|px)?\s*', value or '')
    return float(m[1]) * {'mm': 1, 'cm': 10, 'in': 25.4, 'pt': MM, 'px': MM * .75, None: MM * .75}[m[2]] if m else None


def _local_scale(node, factor, viewport=True):
    """Multiply in the scaling of a node's transform, or of a nested svg viewport; None when it cannot be known."""
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', node.get('transform', '')):
        v = [float(x) for x in re.split(r'[\s,]+', args.strip()) if x]
        if name == 'scale':
            if len(v) > 1 and not math.isclose(abs(v[0]), abs(v[1]), rel_tol=1e-3):
                return None
            factor *= abs(v[0])
        elif name == 'matrix':
            a, b, c, d = v[:4]
            if not (math.isclose(a * a + b * b, c * c + d * d, rel_tol=1e-3) and abs(a * c + b * d) <= 1e-3 * (a * a + b * b)):
                return None
            factor *= math.hypot(a, b)
        elif name.startswith('skew'):
            return None
    if viewport and node.tag.endswith('}svg') and node.get('viewBox'):
        size = [re.fullmatch(r'\s*([\d.]+)\s*(px)?\s*', node.get(k) or '') for k in ('width', 'height')]
        if None in size:
            return None
        fit = _fit(float(size[0][1]), float(size[1][1]), node)
        return None if fit is None else factor * fit
    return factor


def _fit(width, height, node):
    """How much an svg viewport scales its viewBox (preserveAspectRatio meet/slice); None when it stretches unevenly."""
    box = [float(x) for x in re.split(r'[\s,]+', node.get('viewBox').strip())]
    sx, sy = width / box[2], height / box[3]
    aspect = (node.get('preserveAspectRatio') or '').split()
    if abs(sx - sy) <= 1e-3 * max(sx, sy):
        return sx
    if aspect[:1] == ['none']:
        return None
    return max(sx, sy) if aspect[-1:] == ['slice'] else min(sx, sy)


def _font_shorthand(value):
    """(size, family) from a CSS font shorthand: the first token with a length unit, then the family."""
    tokens = re.findall(r"'[^']*'|\"[^\"]*\"|[^\s'\"]+", value)
    for i, token in enumerate(tokens):
        if token[0] in '\'"':
            return None
        m = re.fullmatch(r'([\d.]+(?:px|pt|mm|em|rem|%))(?:/\S+)?', token)
        if m and i + 1 < len(tokens):
            return m[1], ' '.join(tokens[i + 1:])
    return None


def _check_svg(path, report, journal, width_mm, spec, warn):
    root = ET.parse(path).getroot()
    ns = '{http://www.w3.org/2000/svg}'
    w, h = _svg_mm(root.get('width')), _svg_mm(root.get('height'))
    box = [float(x) for x in re.split(r'[\s,]+', root.get('viewBox', '').strip())] if root.get('viewBox') else None
    if box:
        if w is None and h is None:
            w, h = box[2] * MM * .75, box[3] * MM * .75
        elif h is None:
            h = w * box[3] / box[2]
        elif w is None:
            w = h * box[2] / box[3]
    if w is None or h is None:
        report['size_mm'], report['print_scale'] = None, 1
        report['notes'].append('The SVG gives no physical size or viewBox, so printed sizes cannot be worked out.')
        report['status_floor'] = 'PARTIAL'
        return
    report['size_mm'] = [round(w, 1), round(h, 1)]
    scale = _scale(w, h, journal, width_mm, report['notes'])
    report['print_scale'] = round(scale, 3)
    pt_per_unit = _fit(w / MM, h / MM, root) if box else .75
    texts = root.findall(f'.//{ns}text')
    report['coverage']['limitations'].append('In SVG files text overlap and lines are not measured; open the PDF version for that.')
    if not texts and not any(re.match(r'text_\d', e.get('id', '')) for e in root.iter()):
        report['notes'].append('No text found. If the figure has labels, they were saved as outlines.')
        report['status_floor'] = 'PARTIAL'
        return
    if not texts:
        warn('NO_LIVE_TEXT', 'No live text: labels were saved as outlines. Editors need live text; in matplotlib set '
             'svg.fonttype = "none"; svglite keeps text live.')
        report['status_floor'] = 'PARTIAL'
        return
    parents = {c: p for p in root.iter() for c in p}
    sizes, families, unresolved = [], set(), 0
    pieces = [(e, piece) for label in root.iter(f'{ns}text') for e in label.iter()
              for piece in [e.text, *(c.tail for c in e)] if (piece or '').strip()]
    for t, piece in pieces:
        size, family, factor, node, hidden, visibility = None, None, 1.0, t, False, None
        while node is not None:
            inline_size = inline_family = None
            pairs = [(k.strip(), v.strip()) for k, v in (kv.split(':', 1) for kv in (node.get('style') or '').split(';') if ':' in kv)]
            declared = dict(pairs)
            if any('!important' in v for k, v in pairs if k.startswith('font')):
                factor = None
            hidden = hidden or (declared.get('display') or node.get('display')) == 'none'
            visibility = visibility or declared.get('visibility') or node.get('visibility')
            for key, value in pairs:
                short = _font_shorthand(value) if key == 'font' else None
                if key == 'font-size' or short:
                    inline_size = short[0] if short else value
                if key == 'font-family' or short:
                    inline_family = short[1] if short else value
            size = size or inline_size or node.get('font-size')
            family = family or inline_family or node.get('font-family')
            if node.tag in (f'{ns}defs', f'{ns}symbol'):
                factor = None
            if factor is not None:
                factor = _local_scale(node, factor, viewport=node is not root)
            node = parents.get(node)
        if hidden or visibility in ('hidden', 'collapse'):
            continue
        m = re.fullmatch(r'\s*([\d.]+)\s*(px|pt|mm)?\s*', size or '')
        if m is None or factor is None or pt_per_unit is None:
            unresolved += 1
            continue
        user = float(m[1]) * {None: 1, 'px': 1, 'pt': 4 / 3, 'mm': 96 / 25.4}[m[2]] * factor
        sizes.append((user * pt_per_unit * scale, piece.strip()))
        if family:
            families.add(family.split(',')[0].strip(" '\""))
    if any('font' in (e.text or '') for e in root.iter(f'{ns}style')):
        report['notes'].append('A stylesheet inside the SVG sets fonts, which may override the sizes measured here; check them by eye.')
        report['status_floor'] = 'PARTIAL'
    if unresolved:
        report['notes'].append(f'The printed size of {unresolved} text item(s) could not be worked out (relative units, uneven scaling or '
                               'text reused through <use>); check them by eye.')
        report['status_floor'] = 'PARTIAL'
    _check_sizes(sizes, spec, warn, report['fonts'])
    report['fonts']['families'] = sorted(families)
    if len(families) > 2:
        warn('MIXED_FONTS', f'Text uses {len(families)} typefaces ({", ".join(sorted(families))}). Use one sans-serif typeface.')
    report['coverage']['checked'] += ['live text', 'text size at print size', 'typefaces']


def check_file(path, *, journal=None, width_mm=None, min_pt=None):
    """Check a saved figure (PDF or SVG, made by any program) the way a journal's production team would. Returns a
    JSON-ready report: status PASS, WARN or PARTIAL, and diagnostics that each carry a code and how to fix it.
    width_mm is the printed width when it differs from the saved width; journal='nature' adds its size rules.
    """
    path = Path(path)
    if journal is not None and journal not in JOURNALS:
        raise ValueError(f'journal must be one of {sorted(JOURNALS)}')
    spec = dict(JOURNALS.get(journal, {'min_pt': MIN_PT}))
    if min_pt is not None:
        spec['min_pt'] = min_pt
    report = {'schema': 'cellstyle-file-check-1', 'file': str(path), 'status': 'PASS', 'diagnostics': [], 'notes': [],
              'fonts': {}, 'coverage': {'checked': [], 'limitations': list(LIMITS)}}

    def warn(code, message):
        report['diagnostics'].append({'code': code, 'message': message})
    kind = path.suffix.lower()
    if kind == '.pdf':
        _check_pdf(path, report, journal, width_mm, spec, warn)
    elif kind == '.svg':
        _check_svg(path, report, journal, width_mm, spec, warn)
    else:
        raise ValueError('check_file reads .pdf or .svg files; save raster figures as PDF to check them')
    if journal and report['size_mm']:
        sj, (w, h), s = JOURNALS[journal], report['size_mm'], report['print_scale']
        if not any(abs(w * s - x) <= 1 for x in sj['widths_mm']):
            warn('WRONG_WIDTH', f'{"Prints" if width_mm else "Saved"} {w * s:.0f} mm wide; {journal} columns are '
                 f'{" or ".join(map(str, sj["widths_mm"]))} mm. Save at that width so text prints at the size you chose.')
        if h * s > sj['max_height_mm'] + .5:
            warn('TOO_TALL', f'Prints {h * s:.0f} mm tall; {journal} allows {sj["max_height_mm"]} mm.')
    if report['diagnostics']:
        report['status'] = 'WARN'
    elif report.pop('status_floor', None):
        report['status'] = 'PARTIAL'
    report.pop('status_floor', None)
    return report


def check_files(paths, **kwargs):
    """check_file for every figure of a manuscript, plus whether they share typefaces and text sizes."""
    reports = [check_file(p, **kwargs) for p in paths]
    families = {r['file']: tuple(r['fonts'].get('families', ())) for r in reports}
    diagnostics = []
    if len({frozenset(re.sub(r'[\s_-]', '', x).lower() for x in f) for f in families.values() if f}) > 1:
        diagnostics.append({'code': 'FONTS_DIFFER_ACROSS_FILES', 'message': 'Figures use different typefaces: ' +
                            '; '.join(f'{Path(k).name}: {", ".join(v)}' for k, v in families.items() if v) + '.'})
    smallest = {r['file']: r['fonts']['text_pt'][0] for r in reports if r['fonts'].get('text_pt')}
    if smallest and max(smallest.values()) - min(smallest.values()) > 1.5:
        diagnostics.append({'code': 'TEXT_SIZE_DIFFERS_ACROSS_FILES', 'message': 'Smallest printed text differs between figures: ' +
                            ', '.join(f'{Path(k).name} {v} pt' for k, v in smallest.items()) + '.'})
    status = 'WARN' if diagnostics or any(r['status'] == 'WARN' for r in reports) else \
        'PARTIAL' if any(r['status'] == 'PARTIAL' for r in reports) else 'PASS'
    return {'schema': 'cellstyle-files-check-1', 'status': status, 'diagnostics': diagnostics, 'files': reports}


def main(argv=None):
    p = argparse.ArgumentParser(prog='cellstyle-check', description='Check saved figures (PDF or SVG) from any program.')
    p.add_argument('files', nargs='+')
    p.add_argument('--journal', choices=sorted(JOURNALS))
    p.add_argument('--width-mm', type=float)
    p.add_argument('--min-pt', type=float)
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    result = check_files(a.files, journal=a.journal, width_mm=a.width_mm, min_pt=a.min_pt)
    if a.json:
        print(json.dumps(result, indent=1))
    else:
        for r in result['files']:
            size = f'  {r["size_mm"][0]:.0f} x {r["size_mm"][1]:.0f} mm' if r['size_mm'] else ''
            print(f'{r["status"]:7} {r["file"]}{size}')
            for note in r['notes']:
                print(f'        note: {note}')
            for d in r['diagnostics']:
                print(f'        {d["code"]}: {d["message"]}')
        for d in result['diagnostics']:
            print(f'{d["code"]}: {d["message"]}')
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
