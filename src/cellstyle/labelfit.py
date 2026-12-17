"""Fit long category labels (cell types, GO terms, pathways) to the space the printed figure gives them.

Each axis tries, in order: wrap at word boundaries, abbreviate standard biological wording, drop the
word the set makes obvious ("CD4 T cells" -> "CD4 T"), shrink the text by at most 1.5 pt (never below
5 pt), and finally cut from the right at a word boundary, since the left of a label carries the most. Every label that is
shown differently from its source is recorded; cs.label_map(fig) lists them for the caption or a table.
"""
import math
import re

import pandas as pd
from matplotlib.ticker import FuncFormatter, LogFormatter, ScalarFormatter

from .project import project

# Collection prefixes and identifiers (MSigDB, GO, Reactome, KEGG, WikiPathways) and long GO phrasing.
ABBREVIATIONS = [
    (r"^(GOBP|GOCC|GOMF|HALLMARK|REACTOME|KEGG|WP|BIOCARTA|PID)_", ""),
    (r"\s*[\(\[]?\b(GO:\d{7}|R-[A-Z]{3}-\d+|hsa\d{5}|WP\d+)\b[\)\]]?", ""),
    (r"\s*-\s*(Homo sapiens|Mus musculus)\s*\([a-z ]+\)$", ""),
    (r"_", " "),
    # Cell Ontology and common cell-type wording.
    (r"-positive\b,?", "+"),
    (r"-negative\b,?", "\u2212"),
    (r"\balpha-beta\b", "\u03b1\u03b2"),
    (r"\bgamma-delta\b", "\u03b3\u03b4"),
    (r"\bnatural killer\b", "NK"),
    (r"\bplasmacytoid dendritic cells?\b", "pDC"),
    (r"\bconventional dendritic cells?\b", "cDC"),
    (r"\bdendritic cells?\b", "DC"),
    (r"\bregulatory T cells?\b", "Treg"),
    (r"\bT[- ]helper (\d+)\b", r"Th\1"),
    (r"\bhematopoietic stem cells?\b", "HSC"),
    (r"\binnate lymphoid cells?\b", "ILC"),
    (r"\bmucosal[- ]associated invariant T\b", "MAIT"),
    (r"\bpositive regulation of\b", "pos. reg. of"),
    (r"\bnegative regulation of\b", "neg. reg. of"),
    (r"\bregulation of\b", "reg. of"),
    (r"\bcellular response to\b", "cell. response to"),
    (r"\bsignaling pathway\b", "signaling"),
    (r"\bbiosynthetic process\b", "biosynthesis"),
    (r"\bcatabolic process\b", "catabolism"),
    (r"\bmetabolic process\b", "metabolism"),
    (r"\binvolved in\b", "in"),
    (r"\bdifferentiation\b", "diff."),
    (r"\bproliferation\b", "prolif."),
    (r"\bdevelopment\b", "dev."),
    (r"\bmediated by\b", "via"),
    (r"\band\b", "&"),
    (r"\s+", " "),
]


def abbreviate(text):
    """Shorten standard pathway and GO wording: 'positive regulation of T cell activation (GO:0050870)'
    becomes 'pos. reg. of T cell activation'."""
    own = [(rf"\b{re.escape(long)}\b", short.replace("\\", r"\\")) for long, short in project().get("abbreviations", {}).items()]
    for pattern, replacement in [*own, *ABBREVIATIONS]:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text.strip()


def abbreviations(mapping):
    """Add your own shortenings, tried before the built-in ones when a label needs to shrink:
    cs.abbreviations({"tumour-infiltrating lymphocytes": "TIL"})."""
    ABBREVIATIONS[:0] = [(rf"\b{re.escape(long)}\b", short.replace("\\", r"\\")) for long, short in mapping.items()]


STYLE = None
STATES = (r"na[iï]ve|central memory|effector memory|memory|effector|exhausted|activated|resting|proliferating|cycling|"
          r"regulatory|cytotoxic|tissue[- ]resident|non-classical|classical|intermediate|immature|mature|progenitor")


def label_style(style):
    """How category labels may change to fit. "short" (default): standard abbreviations and filler words
    dropped ("T cell activation" -> "T activation") when a label does not fit. "full": never reworded or cut,
    only wrapped. "lineage": cell types always read lineage first, state in brackets ("exhausted CD8 T cells"
    -> "CD8 T (exhausted)", "T cell activation" -> "T (activation)"). cs.style_plot(fig, labels=...) sets it
    for one figure."""
    global STYLE
    if style not in ("full", "short", "lineage"):
        raise ValueError('label style must be "full", "short" or "lineage"')
    STYLE = style


GROUP_TITLES = False


def group_titles(show):
    """Whether an axis whose ticks are names (cell types, arms, gene sets) keeps its title. Default False:
    the names say what the axis shows. cs.style_plot(fig, group_titles=True) sets it for one figure."""
    global GROUP_TITLES
    GROUP_TITLES = bool(show)


def lineage(text):
    """A cell-type name as lineage then state: 'exhausted CD8 T cells' -> 'CD8 T (exhausted)'."""
    head, *rest = text.split("\n", 1)
    leading = re.match(rf"((?:(?:{STATES})\s+)+)(.+?)(?:\s+cells?)?$", head, flags=re.IGNORECASE)
    trailing = re.match(r"((?:(?!\bof\b)[^,()])+?)\s+cells?[\s,_:-]+([^()]+)$", head, flags=re.IGNORECASE)
    if leading:
        head = f"{leading[2][:1].upper() if head[:1].isupper() else leading[2][:1]}{leading[2][1:]} ({leading[1].strip().lower()})"
    elif trailing:
        head = f"{trailing[1]} ({trailing[2]})"
    else:
        head = re.sub(r"(?<=\S)\s+cells?$", "", head, flags=re.IGNORECASE)
    return "\n".join([head, *rest])


def condense(texts):
    """Drop the filler "cell(s)" that the context makes obvious ("CD4 T cells" -> "CD4 T", "T cell activation"
    -> "T activation"; never before "receptor"), only if every label stays distinct."""
    heads = [text.split("\n", 1) for text in texts]
    short = [re.sub(r"(?<=\S)\s+cells?$|\b(T|B|NK)\s+cells?(?=\s+(?!receptor))", r"\1", head[0], flags=re.IGNORECASE)
             for head in heads]
    if len(set(short)) != len(set(text for text, *_ in heads)):
        return texts
    return ["\n".join([new, *head[1:]]) for new, head in zip(short, heads)]


def label_map(figure):
    """Labels CellStyle shortened to fit (shown, original), and margin label lists in reading order (side, rank, panel)."""
    originals = getattr(figure, "_cellstyle_labels", {})
    lists = [row | {"panel": ax.get_label()} for ax in figure.axes for row in getattr(ax, "_cellstyle_margin", {}).get("shown", [])]
    table = pd.DataFrame({"shown": list(originals.values()), "original": list(originals)})
    return pd.concat([table, pd.DataFrame(lists)], ignore_index=True) if lists else table


def _wrap(text, width, measure):
    lines = []
    # Written line breaks (such as the n under a group name) are kept.
    for part in text.split("\n"):
        line = ""
        # A bracketed qualifier, "(day 14)", is one word: a break inside it strands "14)" on a line of its own.
        for word in re.findall(r"\([^()]*\)|[^\s(]+(?:\([^()]*\))?[^\s(]*", part):
            candidate = f"{line} {word}".strip()
            if line and measure(candidate) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def _shorten(line, width, measure):
    full = line
    while len(line) > 1 and measure(line + "…") > width:
        line = line[:-1].rstrip()
    # End on a whole, meaningful word when that keeps most of the room.
    whole = line if full.startswith(line + " ") else line.rpartition(" ")[0]
    if len(whole) >= .6 * len(line):
        line = re.sub(r"(\s+(of|in|to|the|and|by|for|via|&|reg\.))+$", "", whole)
    return line + "…"


def _layout(texts, width, max_lines, measure, last, full=False):
    """Wrapped text for every label, abbreviating all of them if any needs it; None if they cannot fit."""
    short = ["\n".join(map(abbreviate, text.split("\n"))) for text in texts]
    # A shortened label on one line beats the full one wrapped: wrapped rows cost the panel its height.
    for lines in range(1, max_lines + 1):
        for candidates in (texts,) if full else (texts, short, condense(short)):
            wrapped = [_wrap(text, width, measure) for text in candidates]
            if all(len(parts) <= lines and all(measure(line) <= width for line in parts) for parts in wrapped):
                return ["\n".join(parts) for parts in wrapped]
    if not last or full:
        return None
    shown = []
    for lines in wrapped:
        kept = lines[:max_lines]
        if len(lines) > max_lines:
            kept[-1] = _shorten(kept[-1], width, measure)
        shown.append("\n".join(_shorten(line, width, measure) if measure(line) > width else line for line in kept))
    return shown


def fit_tick_labels(figure, ax, renderer):
    """Fit the category tick labels of ax; returns True if any label changed."""
    changed = False
    for axis in (ax.xaxis, ax.yaxis):
        formatter = axis.get_major_formatter()
        ticks = [tick for tick in axis.get_major_ticks() if tick.label1.get_visible() and tick.label1.get_text()]
        if isinstance(formatter, (ScalarFormatter, LogFormatter)) or not ticks:
            continue
        texts = [tick.label1.get_text() for tick in ticks]
        if not any(character.isalpha() for text in texts for character in text):
            continue
        source, style = texts, getattr(figure, "_cellstyle_label_style", None) or STYLE or project().get("labels", "short")
        if style == "lineage":
            texts = [lineage("\n".join(map(abbreviate, text.split("\n")))) for text in texts]
        label = ticks[0].label1
        size = label.get_fontsize()
        column = 0 if axis is ax.xaxis else 1
        positions = sorted(ax.transData.transform([(tick.get_loc(),) * 2 for tick in ticks])[:, column])
        pixels = min((b - a for a, b in zip(positions, positions[1:])), default=ax.bbox.height)
        rotated = axis is ax.xaxis and label.get_rotation() % 180 != 0
        if axis is ax.yaxis:
            width, line_room = getattr(ax, "_cellstyle_label_share", .3) * figure.bbox.width, pixels
        elif rotated:
            width, line_room = .3 * figure.bbox.height / abs(math.sin(math.radians(label.get_rotation()))), pixels
        else:
            # Neighbours keep at least a letter's width between them, so two names never read as one.
            width, line_room = pixels - .6 * renderer.points_to_pixels(size), .3 * figure.bbox.height
        tails = [""] * len(texts)
        if rotated:
            # One line each: a second line (the group's n) follows the name and is never the part that is cut.
            tails = [", ".join(["", *text.split("\n")[1:]]) for text in texts]
            texts = [text.split("\n")[0] for text in texts]
        floor = max(5, size - 1.5)
        shown = None
        for step in range(int((size - floor) * 2) + 1):
            points = size - step / 2
            properties = label.get_fontproperties().copy()
            properties.set_size(points)

            def measure(text, properties=properties):
                return renderer.get_text_width_height_descent(text, properties, ismath=False)[0]

            height = renderer.points_to_pixels(points) * 1.25
            max_lines = max(1, min(3, int(line_room // height)))
            if rotated:
                max_lines = 1
            # Upright x labels that cannot fit are left whole for the layout to rotate, then fitted again.
            shown = _layout(texts, width - max(map(measure, tails)), max_lines, measure,
                            last=points <= floor and (rotated or axis is ax.yaxis), full=style == "full")
            if shown is not None:
                break
        if shown is None:
            shown, points = texts, size
        shown = [text + tail for text, tail in zip(shown, tails)]
        if shown == source and points == size:
            continue
        mapping = dict(zip(source, shown))
        prior = getattr(axis, "_cellstyle_shown", {})
        axis._cellstyle_shown = {new: prior.get(text, text) for text, new in mapping.items()}
        records = figure.__dict__.setdefault("_cellstyle_labels", {})
        for text, new in mapping.items():
            if new.replace("\n", " ") != text.replace("\n", " "):
                records[text] = new.replace("\n", " ")
        axis.set_major_formatter(FuncFormatter(lambda value, position, formatter=formatter, mapping=mapping:
                                               mapping.get(formatter(value, position), formatter(value, position))))
        axis.set_tick_params(labelsize=points)
        changed = True
    return changed
