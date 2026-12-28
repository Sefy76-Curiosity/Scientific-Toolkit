"""
Ternary Plotter - UI Add-on
Ternary diagrams for geochemical data

Author: Sefy Levy
Category: UI Add-on
"""
import tkinter as tk

HAS_MATPLOTLIB = False
HAS_TERNARY = False
try:
    import matplotlib
    matplotlib.use('TkAgg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    HAS_MATPLOTLIB = True
except ImportError:
    pass

try:
    import ternary
    HAS_TERNARY = True
except ImportError:
    pass

PLUGIN_INFO = {
    'id': 'ternary_plotter',
        "name": "Ternary Diagram Plotter",
    "field": "Geology & Geochemistry",
    'category': 'add-ons',
    'icon': '🔺',
    'version': '2.5',
    'requires': ['matplotlib', 'numpy'],
    'description': 'Ternary diagrams for geochemical classification',
    'exclusive_group': 'plotter'
}

class TernaryPlotterPlugin:
    """Ternary plotter add-on"""
    def __init__(self, parent_app):
        self.app = parent_app

def register_plugin(parent_app):
    """Register this add-on and return an instance."""
    return TernaryPlotterPlugin(parent_app)

def _num(sample, key):
    """Value of a column (or its standardized "<oxide>_wt" form) as float; NaN when absent or blank."""
    for name in (key, key + "_wt"):
        try:
            return float(sample[name])
        except (KeyError, TypeError, ValueError):
            pass
    return float("nan")


def plot_ternary(frame, samples):
    """Draw ternary diagrams inside tkinter frame."""
    if not HAS_MATPLOTLIB:
        for widget in frame.winfo_children():
            widget.destroy()
        label = tk.Label(frame, text="Matplotlib not available\nInstall with: pip install matplotlib numpy",
                         fg="red", font=("Arial", 12))
        label.pack(expand=True)
        return

    # Clear frame
    for widget in frame.winfo_children():
        widget.destroy()

    if not samples:
        label = tk.Label(frame, text="No data to plot", font=("Arial", 12))
        label.pack(expand=True)
        return

    # Create figure with 2 ternary diagrams
    fig = Figure(figsize=(12, 10))          # not a pyplot figure: those are never freed
    ax1 = fig.add_subplot(2, 2, 1)
    ax2 = fig.add_subplot(2, 2, 2)
    ax3 = fig.add_subplot(2, 2, 3)
    ax4 = fig.add_subplot(2, 2, 4)
    fig.suptitle('Geochemical Ternary Diagrams', fontsize=14, fontweight='bold')

    canvas = FigureCanvasTkAgg(fig, master=frame)
    canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    def normalised(values):
        total = sum(values)
        if total > 0 and all(v >= 0 for v in values):      # False for NaN (column missing)
            return tuple(v / total * 100 for v in values)

    qfl, acf = [], []
    for s in samples:
        # QFL is a modal (point count) diagram: oxide values are not a substitute
        point = normalised([_num(s, 'Quartz'), _num(s, 'Feldspar'), _num(s, 'Lithics')])
        if point:
            qfl.append(point)
        point = normalised([_num(s, 'Al2O3'), _num(s, 'CaO'), _num(s, 'Fe2O3') + _num(s, 'MgO')])
        if point:
            acf.append(point)

    for ax, points, names, title, color in (
            (ax1, qfl, ('Quartz', 'Feldspar', 'Lithics'), 'QFL (modal %)', 'blue'),
            (ax2, acf, ('Al2O3', 'CaO', 'Fe2O3+MgO'), 'Al2O3 - CaO - (Fe2O3+MgO), wt%', 'red')):
        if not points:
            ax.set_title(title)
            ax.text(0.5, 0.5, "No data: needs columns\n" + ", ".join(names),
                    ha='center', va='center', transform=ax.transAxes)
            ax.set_axis_off()
        elif HAS_TERNARY:
            _, tax = ternary.figure(ax=ax, scale=100)
            tax.boundary(linewidth=1.5)
            tax.gridlines(multiple=10, color='gray')
            tax.scatter(points, color=color, alpha=0.7)
            tax.right_corner_label(names[0], fontsize=10)
            tax.top_corner_label(names[1], fontsize=10)
            tax.left_corner_label(names[2], fontsize=10)
            tax.set_title(title, fontsize=12)
            tax.clear_matplotlib_ticks()
            ax.set_axis_off()
        else:
            ax.scatter([p[0] for p in points], [p[1] for p in points], alpha=0.6, s=50, c=color)
            ax.set_xlabel(names[0] + ' %')
            ax.set_ylabel(names[1] + ' %')
            ax.set_title(title + ' (pip install python-ternary for a triangle)', fontsize=10)
            ax.grid(True, alpha=0.3)

    # Additional plots in bottom row
    # TAS Diagram (Total Alkali vs Silica)
    tas_data = []
    for s in samples:
        try:
            sio2 = _num(s, 'SiO2')
            na2o = _num(s, 'Na2O')
            k2o = _num(s, 'K2O')
            if sio2 > 0:
                tas_data.append({
                    'SiO2': sio2,
                    'Na2O+K2O': na2o + k2o,
                    'Sample': s.get('Sample_ID', 'Unknown')
                })
        except Exception as e:
            continue

    if tas_data:
        ax3.scatter([d['SiO2'] for d in tas_data],
                   [d['Na2O+K2O'] for d in tas_data],
                   alpha=0.6, s=50, c='green', edgecolors='black')

        # Add TAS classification fields
        ax3.axvline(x=45, color='gray', linestyle='--', alpha=0.5)
        ax3.axvline(x=52, color='gray', linestyle='--', alpha=0.5)
        ax3.axvline(x=63, color='gray', linestyle='--', alpha=0.5)
        ax3.axvline(x=69, color='gray', linestyle='--', alpha=0.5)

        ax3.text(48, 15, 'Basic', rotation=90, alpha=0.5)
        ax3.text(57, 15, 'Intermediate', rotation=90, alpha=0.5)
        ax3.text(66, 15, 'Acidic', rotation=90, alpha=0.5)

        ax3.set_xlabel('SiO2 (wt%)')
        ax3.set_ylabel('Na2O + K2O (wt%)')
        ax3.set_title('TAS Diagram - Volcanic Rock Classification')
        ax3.grid(True, alpha=0.3)

    # Harker Diagram
    harker_data = []
    for s in samples:
        try:
            sio2 = _num(s, 'SiO2')
            tio2 = _num(s, 'TiO2')
            fe2o3 = _num(s, 'Fe2O3')
            mgo = _num(s, 'MgO')
            if sio2 > 0:
                harker_data.append({
                    'SiO2': sio2,
                    'TiO2': tio2,
                    'Fe2O3': fe2o3,
                    'MgO': mgo
                })
        except Exception as e:
            continue

    if harker_data:
        for element, color in [('TiO2', 'purple'), ('Fe2O3', 'red'), ('MgO', 'green')]:
            values = [d[element] for d in harker_data if d[element] > 0]
            if values:
                ax4.scatter([d['SiO2'] for d in harker_data if d[element] > 0],
                           values, alpha=0.5, s=30, label=element, color=color)

        ax4.set_xlabel('SiO2 (wt%)')
        ax4.set_ylabel('Oxide (wt%)')
        ax4.set_title('Harker Variation Diagram')
        ax4.legend()
        ax4.grid(True, alpha=0.3)

    fig.tight_layout(pad=4.0)
    canvas.draw()

# Expose plot types
PLOT_TYPES = {
    "Ternary Diagrams (Geochemistry)": plot_ternary
}
