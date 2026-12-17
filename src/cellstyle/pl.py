"""Native CellStyle plots: what Seaborn, Scanpy and Seurat do not draw well."""
from .distributions import paired
from .honeycomb import honeycomb
from .intervals import forest
from .matrices import heatmap
from .omics import enrichment, pca, proportions, volcano
from .outlines import cluster_outline
from .plots import quantitative_scatter as scatter

__all__ = ["cluster_outline", "enrichment", "forest", "heatmap", "honeycomb", "paired", "pca", "proportions",
           "scatter", "volcano"]
