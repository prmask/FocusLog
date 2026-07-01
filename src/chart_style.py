"""
Dark-theme helpers for every matplotlib chart in FocusLog.

Usage
─────
    fig = make_dark_figure(6, 2.5)
    ax  = fig.add_subplot(111)
    style_axes(ax)
    # ... draw chart ...
    canvas = embed_figure(fig, parent_ctk_frame, fill="both", expand=True)

For a donut (Screen 3):
    fig = make_dark_figure(3.5, 3.5)
    ax  = fig.add_subplot(111)
    make_category_donut(ax, sizes, colors, center_label="28.5h")
    canvas = embed_figure(fig, parent_ctk_frame, fill="both", expand=True)

For multiple subplots pass each ax through style_axes individually.
"""

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib import font_manager as _fm

# Mirror the tokens from theme.py — kept local so this module is self-contained
_BG     = "#22242a"   # BG_PANEL
_TEXT   = "#a7a9ad"   # TEXT_DIM
_BORDER = "#34373d"   # BORDER


def _resolve_mono() -> str:
    for name in ("JetBrains Mono", "Consolas", "Courier New", "monospace"):
        try:
            path = _fm.findfont(name, fallback_to_default=False)
            if path and "LastResort" not in path:
                return name
        except Exception:
            pass
    return "monospace"

_MONO = _resolve_mono()


# ── Figure factory ────────────────────────────────────────────────────────────

def make_dark_figure(width_in: float, height_in: float, dpi: int = 100) -> Figure:
    """Return a Figure with dark panel background and tight layout."""
    fig = Figure(figsize=(width_in, height_in), dpi=dpi)
    fig.patch.set_facecolor(_BG)
    fig.set_tight_layout({"pad": 0.4, "w_pad": 0.4, "h_pad": 0.4})
    return fig


# ── Axes styler ───────────────────────────────────────────────────────────────

def style_axes(
    ax,
    *,
    grid: bool = False,
    grid_axis: str = "y",
    grid_linewidth: float = 0.5,
    grid_linestyle: str = "--",
    grid_alpha: float = 0.7,
    spines: bool = False,
) -> None:
    """
    Apply FocusLog dark styling to an axes object in-place.

    Parameters
    ----------
    grid           : draw subtle grid lines
    grid_axis      : "x", "y", or "both"
    grid_linewidth : line weight for grid (use 0.4 for very subtle)
    grid_linestyle : "-" for solid, "--" for dashed (default)
    grid_alpha     : opacity of grid lines
    spines         : keep spine lines (False = remove all)
    """
    ax.set_facecolor(_BG)

    for spine in ax.spines.values():
        if spines:
            spine.set_edgecolor(_BORDER)
            spine.set_linewidth(0.6)
        else:
            spine.set_visible(False)

    ax.tick_params(
        which="both",
        colors=_TEXT,
        labelcolor=_TEXT,
        length=0,
    )
    ax.tick_params(axis="x", labelsize=9)
    ax.tick_params(axis="y", labelsize=9)

    ax.xaxis.label.set_color(_TEXT)
    ax.yaxis.label.set_color(_TEXT)
    ax.title.set_color(_TEXT)

    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontfamily(_MONO)
        label.set_color(_TEXT)

    if grid:
        ax.grid(
            axis=grid_axis,
            color=_BORDER,
            linewidth=grid_linewidth,
            linestyle=grid_linestyle,
            alpha=grid_alpha,
        )
        ax.set_axisbelow(True)


# ── Donut helper (Screen 3 — Weekly Review) ───────────────────────────────────

def make_category_donut(ax, sizes: list, colors: list, center_label: str) -> None:
    """
    Draw a category donut on *ax*.

    sizes        : list of floats (hours or percentages, need not sum to 100)
    colors       : parallel list of hex color strings
    center_label : text shown in the hole (e.g. "28.5h")

    Caller is responsible for creating ax via make_dark_figure + add_subplot,
    then passing it to embed_figure afterwards.
    """
    ax.set_facecolor(_BG)
    for spine in ax.spines.values():
        spine.set_visible(False)

    ax.pie(
        sizes,
        colors=colors,
        wedgeprops=dict(width=0.32, edgecolor=_BG, linewidth=1.5),
        startangle=90,
        counterclock=False,
    )
    ax.text(
        0, 0, center_label,
        ha="center", va="center",
        color=_TEXT, fontsize=11, fontweight="bold",
        fontfamily=_MONO,
    )
    ax.set_aspect("equal")


# ── Embed helper ──────────────────────────────────────────────────────────────

def embed_figure(fig: Figure, parent, **pack_kwargs) -> FigureCanvasTkAgg:
    """
    Embed *fig* inside *parent* (CTkFrame or tk widget) via FigureCanvasTkAgg.

    Extra keyword arguments are forwarded to the canvas widget's .pack() call.
    Returns the canvas so callers can call canvas.draw() after data updates.
    """
    canvas = FigureCanvasTkAgg(fig, master=parent)
    widget = canvas.get_tk_widget()
    widget.configure(bg=_BG, highlightthickness=0)
    widget.pack(**pack_kwargs)
    canvas.draw()
    return canvas
