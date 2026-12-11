"""Native CellStyle plots. Existing scatter and swarm names remain aliases."""
from .distributions import grouped_swarm, paired
from .facets import facet
from .honeycomb import honeycomb
from .intervals import forest
from .matrices import dotplot, heatmap
from .omics import enrichment, feature, pca, proportions, volcano
from .overview import cell_overview
from .plots import quantitative_scatter as scatter
from .plots import replicate_distribution as swarm
from .shapes import boxplot, violin

__all__ = [
    "boxplot", "cell_overview", "dotplot", "enrichment", "facet", "feature", "forest", "grouped_swarm",
    "heatmap", "honeycomb", "paired", "pca", "proportions", "scatter", "swarm", "violin", "volcano",
]

from .outlines import cluster_outline
__all__ += ["cluster_outline"]
