"""Publication figures at their printed size from native Matplotlib, Seaborn and Scanpy plots.

Provenance, receipts and semantic contracts live in cellstyle.audit.
"""
from importlib.metadata import version as _distribution_version

from . import audit, pl
from .annotations import ComparisonResult, add_comparisons
from .checks import check_plot
from .colors import EDITORIAL_VIVID, context_color, editorial_vivid, marker_heatmap_cmap, positive_cmap
from .delivery import save_for_paper_and_slides
from .embedding import categorical_embedding, focus_embedding
from .emphasis import direct_labels, headline
from .figure import colorbar, figure, merge_legends, panels, plot
from .group_labels import label_groups
from .labelfit import abbreviate, label_map
from .labels import repel_labels
from .outlines import cluster_outline, cluster_outlines
from .plots import quantitative_scatter, replicate_distribution
from .registry import ColorRegistry
from .styling import style_plot
from .theme import set_theme, theme_context

__version__ = _distribution_version("cellstyle")

__all__ = [
    "__version__", "figure", "panels", "plot", "colorbar", "merge_legends", "style_plot", "pl", "audit",
    "headline", "direct_labels", "label_map", "abbreviate",
    "set_theme", "theme_context", "EDITORIAL_VIVID", "editorial_vivid", "positive_cmap",
    "marker_heatmap_cmap", "context_color", "ColorRegistry", "replicate_distribution",
    "quantitative_scatter", "ComparisonResult", "add_comparisons", "repel_labels",
    "categorical_embedding", "focus_embedding", "check_plot", "label_groups",
    "save_for_paper_and_slides", "cluster_outline", "cluster_outlines",
]
