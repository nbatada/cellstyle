"""Publication figures at their printed size from native Matplotlib, Seaborn and Scanpy plots.

Provenance and receipts live in cellstyle.audit.
"""
from importlib.metadata import version as _distribution_version

from . import audit, pl, stats
from .annotations import ComparisonResult, add_comparisons
from .checks import check_plot
from .checks import check_plot as check
from .filecheck import check_file, check_files
from .colors import EDITORIAL_VIVID, OKABE_ITO, context_color, editorial_vivid, marker_heatmap_cmap, positive_cmap
from .delivery import save_for_paper_and_slides
from .embedding import categorical_embedding, focus_embedding
from .emphasis import direct_labels, headline
from .under import counts_under, group_axis
from .figure import colorbar, figure, merge_legends, panels, plot
from .group_labels import label_groups
from .project import group_colours, project, use_project
from .restyle import restyle
from .labelfit import abbreviate, abbreviations, group_titles, label_map, label_style
from .labels import repel_labels
from .outlines import cluster_outline, cluster_outlines
from .plots import quantitative_scatter
from .registry import ColorRegistry
from .stats import caption, compare
from .styling import style_plot
from .theme import set_theme, theme_context

__version__ = _distribution_version("cellstyle")

# The everyday surface. Older names (quantitative_scatter, ColorRegistry, set_theme, ...)
# stay importable; record keeping lives in cellstyle.audit.
__all__ = [
    "__version__", "plot", "pl", "figure", "panels", "style_plot", "compare", "caption", "check", "check_file", "check_files", "stats",
    "headline", "direct_labels", "counts_under", "group_axis", "label_map", "abbreviations", "label_style", "group_titles", "project", "use_project", "restyle", "group_colours", "merge_legends", "colorbar", "label_groups", "cluster_outline",
    "save_for_paper_and_slides", "OKABE_ITO", "audit",
]
