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
        f.tight_layout()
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
