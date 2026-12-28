"""
Matplotlib Plotter - UI Add-on
High-quality plotting with matplotlib
Category: add-ons (provides PLOT_TYPES)
"""
import tkinter as tk

HAS_MATPLOTLIB = False
try:
    import matplotlib
    matplotlib.use('TkAgg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    HAS_MATPLOTLIB = True
except ImportError:
    pass

PLUGIN_INFO = {
    'id': 'matplotlib_plotter',
        "name": "Matplotlib Plotter (High Quality)",
    "field": "Geology & Geochemistry",
    'category': 'add-ons',
    'icon': '📊',
    'version': '2.5',
    'requires': ['matplotlib'],
    'description': 'High-quality scientific plots with matplotlib'
}

def _num(sample, key):
    """Value of a column (or its standardized "<oxide>_wt" form) as float; NaN when absent or blank."""
    for name in (key, key + "_wt"):
        try:
            return float(sample[name])
        except (KeyError, TypeError, ValueError):
            pass
    return float("nan")


def plot_matplotlib(frame, samples):
    """Draw matplotlib dashboard inside the given tkinter frame."""
    if not HAS_MATPLOTLIB:
        for widget in frame.winfo_children():
            widget.destroy()
        label = tk.Label(frame, text="Matplotlib not available\nInstall with: pip install matplotlib",
                         fg="red", font=("Arial", 12))
        label.pack(expand=True)
        return

    for widget in frame.winfo_children():
        widget.destroy()

    # Create figure
    fig = Figure(figsize=(10, 8))          # not a pyplot figure: those are never freed
    fig.subplots(2, 2)

    canvas = FigureCanvasTkAgg(fig, master=frame)
    canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    if not samples:
        canvas.draw()
        return

    # Extract data
    zr_nb = []
    cr_ni = []
    ba_rb = []
    paired = []          # (Zr/Nb, Cr/Ni) of one and the same sample

    for s in samples:
        ratios = []
        for top, bottom, out in (('Zr_ppm', 'Nb_ppm', zr_nb), ('Cr_ppm', 'Ni_ppm', cr_ni),
                                 ('Ba_ppm', 'Rb_ppm', ba_rb)):
            x, y = _num(s, top), _num(s, bottom)
            ratios.append(x / y if x > 0 and y > 0 else None)
            if ratios[-1] is not None:
                out.append(ratios[-1])
        if ratios[0] is not None and ratios[1] is not None:
            paired.append(ratios[:2])

    ax_list = fig.axes

    if zr_nb:
        ax_list[0].hist(zr_nb, bins=20, color='steelblue', edgecolor='black')
        ax_list[0].set_xlabel('Zr/Nb Ratio')
        ax_list[0].set_ylabel('Frequency')
        ax_list[0].set_title('Zr/Nb Distribution')
        ax_list[0].grid(True, alpha=0.3)

    if cr_ni:
        ax_list[1].hist(cr_ni, bins=20, color='coral', edgecolor='black')
        ax_list[1].set_xlabel('Cr/Ni Ratio')
        ax_list[1].set_ylabel('Frequency')
        ax_list[1].set_title('Cr/Ni Distribution')
        ax_list[1].grid(True, alpha=0.3)

    if paired:
        ax_list[2].scatter(*zip(*paired), alpha=0.6, s=50, c='green', edgecolors='black')
        ax_list[2].set_xlabel('Zr/Nb Ratio')
        ax_list[2].set_ylabel('Cr/Ni Ratio')
        ax_list[2].set_title('Provenance Discrimination')
        ax_list[2].grid(True, alpha=0.3)

    if ba_rb:
        ax_list[3].hist(ba_rb, bins=20, color='purple', edgecolor='black')
        ax_list[3].set_xlabel('Ba/Rb Ratio')
        ax_list[3].set_ylabel('Frequency')
        ax_list[3].set_title('Ba/Rb Distribution')
        ax_list[3].grid(True, alpha=0.3)

    fig.tight_layout(pad=3.0)
    canvas.draw()

class MatplotlibPlotterPlugin:
    """Matplotlib Plotter add-on plugin"""
    def __init__(self, parent_app):
        self.app = parent_app

PLOT_TYPES = {
    "Matplotlib Dashboard (2x2)": plot_matplotlib
}

def register_plugin(main_app):
    return MatplotlibPlotterPlugin(main_app)
