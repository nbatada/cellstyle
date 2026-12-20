import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pytest
import cellstyle as cs

pytest.importorskip('pdfplumber')
NAMES = ['CD4 naive T cells', 'CD8 effector memory', 'Classical monocytes', 'NK bright']


def codes(report):
    return {d['code'] for d in report['diagnostics']}


def save(tmp_path, name, draw, **rc):
    with plt.rc_context({'pdf.fonttype': 42, 'svg.fonttype': 'none', 'font.size': 7, **rc}):
        fig, ax = plt.subplots(figsize=(89 / 25.4, 60 / 25.4), layout='constrained')
        draw(fig, ax)
        path = tmp_path / name
        fig.savefig(path, dpi=600)
        plt.close(fig)
    return path


def test_clean_figure_passes(tmp_path):
    path = save(tmp_path, 'ok.pdf', lambda f, a: (a.bar(['CD4 T', 'CD8 T'], [1, 2]), a.set_ylabel('Cells (%)')))
    report = cs.check_file(path)
    assert report['status'] == 'PASS', report['diagnostics']
    assert report['size_mm'] == [89.0, 60.0] and report['fonts']['text_pt'] == [7.0, 7.0]


def test_type3_overlap_small_and_off_page(tmp_path):
    def draw(f, a):
        a.bar(NAMES, [1, 2, 3, 4])
        a.set_ylabel('tiny', fontsize=3)
        f.text(.98, .5, 'cut off at the edge')
    report = cs.check_file(save(tmp_path, 'bad.pdf', draw, **{'pdf.fonttype': 3}))
    assert {'TYPE3_FONT', 'TEXT_OVERLAP', 'TEXT_TOO_SMALL', 'TEXT_OUTSIDE_PAGE'} <= codes(report)


def test_rotated_labels_are_measured_along_their_direction(tmp_path):
    def draw(f, a):
        a.bar(NAMES, [1, 2, 3, 4])
        a.tick_params(axis='x', labelrotation=45)
    report = cs.check_file(save(tmp_path, 'rot.pdf', draw))
    assert 'TEXT_OVERLAP' not in codes(report) and report['fonts']['text_pt'] == [7.0, 7.0]


def test_low_resolution_raster(tmp_path):
    rng = np.random.default_rng(0)
    path = tmp_path / 'raster.pdf'
    with plt.rc_context({'pdf.fonttype': 42}):
        fig, ax = plt.subplots(figsize=(3, 2))
        ax.scatter(rng.normal(size=500), rng.normal(size=500), s=1, rasterized=True)
        fig.savefig(path, dpi=72)
    assert 'LOW_RESOLUTION_IMAGE' in codes(cs.check_file(path))


def test_print_width_scales_text_and_journal_rules(tmp_path):
    path = save(tmp_path, 'wide.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    assert 'TEXT_TOO_SMALL' in codes(cs.check_file(path, width_mm=50))
    report = cs.check_file(path, journal='nature')
    assert report['status'] == 'PASS', report['diagnostics']
    big = save(tmp_path, 'big.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]), **{'font.size': 9})
    assert 'TEXT_TOO_LARGE' in codes(cs.check_file(big, journal='nature'))
    with pytest.raises(ValueError):
        cs.check_file(path, journal='unknown')


def test_svg_live_text_and_outlines(tmp_path):
    live = save(tmp_path, 'live.svg', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    assert cs.check_file(live)['status'] == 'PASS'
    outlined = save(tmp_path, 'path.svg', lambda f, a: a.bar(['A', 'B'], [1, 2]), **{'svg.fonttype': 'path'})
    assert 'NO_LIVE_TEXT' in codes(cs.check_file(outlined))


def test_no_text_is_partial(tmp_path):
    path = save(tmp_path, 'blank.pdf', lambda f, a: (a.scatter([0, 1], [0, 1]), a.set_axis_off()))
    assert cs.check_file(path)['status'] == 'PARTIAL'


def test_several_files_must_agree(tmp_path):
    a = save(tmp_path, 'a.pdf', lambda f, ax: ax.bar(['A', 'B'], [1, 2]))
    b = save(tmp_path, 'b.pdf', lambda f, ax: ax.bar(['A', 'B'], [1, 2]), **{'font.size': 10, 'font.family': 'DejaVu Serif'})
    report = cs.check_files([a, b])
    assert {'FONTS_DIFFER_ACROSS_FILES', 'TEXT_SIZE_DIFFERS_ACROSS_FILES'} <= codes(report)


def test_command_line(tmp_path, capsys):
    from cellstyle.filecheck import main
    path = save(tmp_path, 'ok.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    assert main([str(path)]) == 0
    assert 'PASS' in capsys.readouterr().out


def svg(tmp_path, body, width='89mm', view='0 0 336.38 226.77', name='t.svg'):
    path = tmp_path / name
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="60mm"' + (f' viewBox="{view}"' if view else '')
    path.write_text(f'{head}>{body}</svg>')
    return path


def test_svg_units_transforms_and_shorthand(tmp_path):
    # viewBox in CSS px: 1 user unit = 0.75 pt, so font-size 8 (px) prints at 6 pt and 6pt prints at 6 pt.
    assert cs.check_file(svg(tmp_path, '<text font-size="8">a label</text><text style="font-size:6pt">b label</text>'))['fonts']['text_pt'] == [6.0, 6.0]
    halved = svg(tmp_path, '<g transform="translate(5 5) scale(0.5)"><text font-size="8">tiny</text></g>')
    assert 'TEXT_TOO_SMALL' in codes(cs.check_file(halved))
    short = svg(tmp_path, '<text style="font: 3px \'DejaVu Sans\'">tiny</text>')
    report = cs.check_file(short)
    assert 'TEXT_TOO_SMALL' in codes(report) and report['fonts']['families'] == ['DejaVu Sans']
    assert cs.check_file(svg(tmp_path, '<text font-size="6px">no viewBox</text>', width='336px', view=None))['fonts']['text_pt'] == [4.5, 4.5]
    nested = svg(tmp_path, '<svg width="126" height="85" viewBox="0 0 252 170"><text font-size="8">nested</text></svg>')
    assert cs.check_file(nested)['fonts']['text_pt'] == [3.0, 3.0]
    relative = svg(tmp_path, '<text font-size="1em">relative</text>')
    assert cs.check_file(relative)['status'] == 'PARTIAL'


def test_svg_journal_maximum(tmp_path):
    big = svg(tmp_path, '<text font-size="16">much too big</text><text font-size="10.6">a</text>')
    report = cs.check_file(big, journal='nature')
    assert 'TEXT_TOO_LARGE' in codes(report) and '1 text item' in next(d['message'] for d in report['diagnostics'] if d['code'] == 'TEXT_TOO_LARGE')


def test_svg_aspect_ratio_and_tail_text(tmp_path):
    squeezed = svg(tmp_path, '<text font-size="8">squeezed</text>', view='0 0 336.38 453.54')
    assert cs.check_file(squeezed)['fonts']['text_pt'] == [3.0, 3.0]
    stretched = tmp_path / 's.svg'
    stretched.write_text(squeezed.read_text().replace('viewBox', 'preserveAspectRatio="none" viewBox'))
    assert cs.check_file(stretched)['status'] == 'PARTIAL'
    tail = svg(tmp_path, '<text font-size="4"><tspan font-size="8">safe</tspan> tiny label</text>')
    report = cs.check_file(tail)
    assert 'TEXT_TOO_SMALL' in codes(report) and report['fonts']['text_pt'] == [3.0, 6.0]


def test_svg_cases_that_cannot_be_measured(tmp_path):
    uneven = svg(tmp_path, '<g transform="scale(2,0.5)"><text font-size="8">squashed</text></g>')
    assert cs.check_file(uneven)['status'] == 'PARTIAL'
    sheared = svg(tmp_path, '<g transform="matrix(1 0 0.5 1 0 0)"><text font-size="8">sheared</text></g>')
    assert cs.check_file(sheared)['status'] == 'PARTIAL'
    turned = svg(tmp_path, '<g transform="matrix(0 1 -1 0 0 0)"><text font-size="8">turned</text></g>')
    assert cs.check_file(turned)['fonts']['text_pt'] == [6.0, 6.0]
    styled = svg(tmp_path, '<style>text { font-size: 3px; }</style><text font-size="8">label</text>')
    assert cs.check_file(styled)['status'] == 'PARTIAL'
    width_only = tmp_path / 'w.svg'
    width_only.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="89mm" viewBox="0 0 336.38 226.77">'
                          '<text font-size="8">label</text></svg>')
    report = cs.check_file(width_only, journal='nature')
    assert report['size_mm'] == [89.0, 60.0] and report['status'] == 'PASS'
    bare = tmp_path / 'bare.svg'
    bare.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text font-size="8">label</text></svg>')
    assert cs.check_files([bare, width_only])['files'][0]['status'] == 'PARTIAL'


def test_svg_inline_shorthand_wins_and_reused_text_is_unmeasured(tmp_path):
    report = cs.check_file(svg(tmp_path, '<text font-size="8" style="font: 3px Arial">small label</text>'))
    assert 'TEXT_TOO_SMALL' in codes(report) and report['fonts']['families'] == ['Arial']
    reused = svg(tmp_path, '<defs><text id="l" font-size="8">label</text></defs><use href="#l" transform="scale(0.5)"/>')
    assert cs.check_file(reused)['status'] == 'PARTIAL'


def test_text_on_path_and_font_names_across_formats(tmp_path):
    curved = svg(tmp_path, '<defs><path id="c" d="M0 0 L100 0"/></defs><text font-size="3"><textPath href="#c">tiny label</textPath></text>')
    assert 'TEXT_TOO_SMALL' in codes(cs.check_file(curved))
    linked = svg(tmp_path, '<text font-size="3"><a href="https://example.org">tiny label</a></text>')
    assert 'TEXT_TOO_SMALL' in codes(cs.check_file(linked))
    pdf = save(tmp_path, 'dv.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]), **{'font.family': 'DejaVu Sans'})
    live = save(tmp_path, 'dv.svg', lambda f, a: a.bar(['A', 'B'], [1, 2]), **{'font.family': 'DejaVu Sans'})
    assert 'FONTS_DIFFER_ACROSS_FILES' not in codes(cs.check_files([pdf, live]))


def test_root_fonts_and_printed_width_against_journal(tmp_path):
    path = tmp_path / 'root.svg'
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="89mm" height="60mm" viewBox="0 0 336.38 226.77" '
                    'font-size="3" font-family="Arial"><text>tiny label</text></svg>')
    report = cs.check_file(path)
    assert 'TEXT_TOO_SMALL' in codes(report) and report['fonts']['families'] == ['Arial']
    ok = svg(tmp_path, '<text font-size="8">label</text>')
    assert 'WRONG_WIDTH' in codes(cs.check_file(ok, journal='nature', width_mm=100))
    assert cs.check_file(ok, journal='nature', width_mm=89)['status'] == 'PASS'


def test_hidden_svg_text_and_cropped_pdf(tmp_path):
    hidden = svg(tmp_path, '<g style="display:none"><text font-size="3">hidden</text></g>'
                           '<g visibility="hidden"><text font-size="3">invisible</text><text font-size="3" visibility="visible">shown</text></g>'
                           '<text font-size="8">visible label</text>')
    assert cs.check_file(hidden)['fonts']['text_pt'] == [2.2, 6.0]
    path = save(tmp_path, 'crop.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject
    reader, writer = PdfReader(path), PdfWriter()
    page = reader.pages[0]
    page.mediabox = RectangleObject([0, 0, float(page.mediabox.width) * 2, float(page.mediabox.height)])
    page.cropbox = RectangleObject([0, 0, float(page.mediabox.width) / 2, float(page.mediabox.height)])
    writer.add_page(page)
    cropped = tmp_path / 'cropped.pdf'
    with open(cropped, 'wb') as fh:
        writer.write(fh)
    report = cs.check_file(cropped, width_mm=89)
    assert report['size_mm'][0] == 89.0 and report['fonts']['text_pt'] == [7.0, 7.0]


def test_font_shorthand_with_numbers_in_family_and_rotated_pdf(tmp_path):
    report = cs.check_file(svg(tmp_path, '<text style="font: bold 3px \'DIN 1451 Mittelschrift\'">tiny label</text>'))
    assert report['fonts']['text_pt'] == [2.2, 2.2] and report['fonts']['families'] == ['DIN 1451 Mittelschrift']
    path = save(tmp_path, 'r.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    writer.add_page(PdfReader(path).pages[0].rotate(90))
    rotated = tmp_path / 'rotated.pdf'
    with open(rotated, 'wb') as fh:
        writer.write(fh)
    report = cs.check_file(rotated, width_mm=60)
    assert report['size_mm'] == [60.0, 89.0] and report['fonts']['text_pt'] == [7.0, 7.0]


def test_root_transform_counts(tmp_path):
    path = tmp_path / 'rt.svg'
    path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="89mm" height="60mm" viewBox="0 0 336.38 226.77" '
                    'transform="scale(0.5)"><text font-size="8">label</text></svg>')
    assert cs.check_file(path)['fonts']['text_pt'] == [3.0, 3.0]


def test_inline_declarations_in_source_order_and_rotated_bounds(tmp_path):
    report = cs.check_file(svg(tmp_path, '<text style="font-size:8px; font:8px Arial; font-size:3px">tiny label</text>'))
    assert report['fonts']['text_pt'] == [2.2, 2.2]
    important = svg(tmp_path, '<text style="font-size:3px !important; font-size:8px">tiny label</text>')
    assert cs.check_file(important)['status'] == 'PARTIAL'
    with plt.rc_context({'pdf.fonttype': 42, 'font.size': 7}):
        fig, ax = plt.subplots(figsize=(4, 2), layout='constrained')
        ax.bar(['A', 'B'], [1, 2])
        path = tmp_path / 'flat.pdf'
        fig.savefig(path)
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    writer.add_page(PdfReader(path).pages[0].rotate(90))
    rotated = tmp_path / 'turned.pdf'
    with open(rotated, 'wb') as fh:
        writer.write(fh)
    assert cs.check_file(path)['status'] == 'PASS' and cs.check_file(rotated)['status'] == 'PASS'


def test_user_unit_and_turned_images(tmp_path):
    path = save(tmp_path, 'u.pdf', lambda f, a: a.bar(['A', 'B'], [1, 2]))
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import FloatObject, NameObject
    page = PdfReader(path).pages[0]
    page[NameObject('/UserUnit')] = FloatObject(2)
    writer = PdfWriter()
    writer.add_page(page)
    doubled = tmp_path / 'doubled.pdf'
    with open(doubled, 'wb') as fh:
        writer.write(fh)
    report = cs.check_file(doubled)
    assert report['size_mm'] == [178.0, 120.0] and report['fonts']['text_pt'] == [14.0, 14.0]
    rng = np.random.default_rng(0)
    with plt.rc_context({'pdf.fonttype': 42}):
        fig = plt.figure(figsize=(1, 2))
        fig.figimage(rng.random((600, 300)), resize=False)
        tall = tmp_path / 'tall.pdf'
        fig.savefig(tall, dpi=300)
    writer = PdfWriter()
    writer.add_page(PdfReader(tall).pages[0].rotate(90))
    turned = tmp_path / 'tall90.pdf'
    with open(turned, 'wb') as fh:
        writer.write(fh)
    assert 'LOW_RESOLUTION_IMAGE' not in codes(cs.check_file(tall)) | codes(cs.check_file(turned))
    with plt.rc_context({'pdf.fonttype': 42}):
        fig = plt.figure(figsize=(2, 1))
        fig.add_axes([0, 0, 1, 1]).imshow(rng.random((600, 300)), aspect='auto', interpolation='nearest')
        fig.axes[0].set_axis_off()
        squashed = tmp_path / 'squashed.pdf'
        fig.savefig(squashed, dpi=150)
    assert 'LOW_RESOLUTION_IMAGE' in codes(cs.check_file(squashed))
