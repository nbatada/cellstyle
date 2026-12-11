import matplotlib as mpl
# Okabe-Ito colour-blind-safe set (Wong 2011, Nat Methods 8:441), ordered for print on white.
EDITORIAL_VIVID=["#0072B2","#D55E00","#009E73","#E69F00","#56B4E9","#CC79A7","#F0E442","#000000"]
OKABE_ITO = EDITORIAL_VIVID
def editorial_vivid(n):
    if n>8: raise ValueError("Built-in palette supports at most eight categories; supply an explicit color mapping for more.")
    return EDITORIAL_VIVID[:n]
def positive_cmap(): return mpl.colormaps["Blues"]
SUNSET = ["#FFE9A8", "#FDB14B", "#F0592B", "#B5123E", "#5A0A4A"]
def dot_cmap(): return mpl.colors.LinearSegmentedColormap.from_list("cellstyle_sunset", SUNSET)
def marker_heatmap_cmap(): return mpl.colors.LinearSegmentedColormap.from_list("cellstyle_marker",["#2166AC","#171717","#F4D03F"])
def context_color(): return "#E8E8E8"
