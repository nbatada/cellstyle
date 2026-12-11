from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import matplotlib as mpl
from matplotlib import font_manager
_active_mode = ContextVar("cellstyle_active_mode", default=None)
# 'explore' and 'review' are kept for cellstyle.audit's semantic contracts; everyday use is manuscript or slide sizes.
# One hierarchy for every size preset, as multiples of the axis label size, rounded to half points.
RATIOS = {"letter": 1.25, "axes.titlesize": 1.1, "axes.labelsize": 1, "xtick.labelsize": .9, "ytick.labelsize": .9,
          "legend.fontsize": .85, "legend.title_fontsize": .85, "annotation": .75}
BASE_SIZE = 10


def text_sizes(base=BASE_SIZE, low=0, high=float("inf")):
    """Point sizes of panel letter, title, axis labels, tick labels, legend and annotations for a base size."""
    return {role: min(max(round(base * ratio * 2) / 2, low), high) for role, ratio in RATIOS.items()}


def roles(figure):
    """Text sizes, line scale and mode of a figure: its size preset's, else the defaults."""
    return getattr(figure, "_cellstyle_roles", None) or text_sizes() | {"scale": 1, "mode": "manuscript"}


_SIZES = text_sizes()
MODES = {'explore': {'font.size': 9, 'axes.grid': False},
 'review': {'font.size': 9,
            'axes.grid': False,
            'axes.spines.top': False,
            'axes.spines.right': False},
 'manuscript': {key: value for key, value in _SIZES.items() if key not in ("letter", "annotation")} | {
                'font.size': BASE_SIZE,
                'axes.edgecolor': '#000000',
                'axes.labelcolor': '#000000',
                'text.color': '#000000',
                'xtick.color': '#000000',
                'ytick.color': '#000000',
                # Thin outward ticks: inward ticks collide with points and bars at the axis. Minor ticks only on log axes.
                'axes.linewidth': 0.8,
                'xtick.direction': 'out',
                'ytick.direction': 'out',
                'xtick.major.size': 3,
                'ytick.major.size': 3,
                'xtick.minor.size': 1.5,
                'ytick.minor.size': 1.5,
                'xtick.major.width': 0.8,
                'ytick.major.width': 0.8,
                'xtick.minor.width': 0.8,
                'ytick.minor.width': 0.8,
                'lines.linewidth': 1,
                'legend.frameon': False,
                'mathtext.default': 'regular',
                'axes.grid': False,
                'axes.spines.top': False,
                'axes.spines.right': False,
                'pdf.fonttype': 42,
                'font.sans-serif': ['Arial', 'Helvetica', 'Liberation Sans', *mpl.rcParamsDefault['font.sans-serif']]},
 'presentation': {'font.size': 12, 'axes.grid': False}}
BASE={"font.family":"sans-serif","figure.facecolor":"white","axes.facecolor":"white"}
def _theme_values(mode):
    if mode not in MODES:
        raise ValueError(mode)
    # Switching intent must not inherit settings that only another mode defines.
    defaults = {key: mpl.rcParamsDefault[key] for values in MODES.values() for key in values}
    return BASE | defaults | MODES[mode]

# Liberation Sans (SIL OFL) has Arial's metrics, so a figure lays out identically with or without Arial installed.
for _font in sorted((Path(__file__).parent / "fonts").glob("*.ttf")):
    font_manager.fontManager.addfont(_font)


def _journal_sans():
    installed = {font.name for font in font_manager.fontManager.ttflist}
    return next((name for name in ("Arial", "Helvetica", "Liberation Sans") if name in installed), "DejaVu Sans")

def set_theme(mode="manuscript"):
    if mode not in MODES: raise ValueError(mode)
    mpl.rcParams.update(_theme_values(mode))
    _active_mode.set(mode)
@contextmanager
def theme_context(mode="manuscript"):
    if mode not in MODES: raise ValueError(mode)
    token = _active_mode.set(mode)
    try:
        with mpl.rc_context(_theme_values(mode)): yield
    finally:
        _active_mode.reset(token)
