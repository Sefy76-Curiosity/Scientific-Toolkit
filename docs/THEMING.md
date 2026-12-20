# Window theming

Many plugin windows were written with hard-coded light colours (white, `#f5f5f5`, `#ecf0f1` ...). Under a dark
theme they looked like bright boxes. `ui/theme_colors.py` makes plain Tk widgets follow the active theme.

**What it changes:** light, almost colourless backgrounds (white, light greys, cream, pale blue-grey) become the
theme background or a slightly shifted panel shade; Entry/Text/Listbox get the theme's input colours; dark text on a
background that became dark becomes the theme's text colour; bare `tk.Toplevel` windows (Tk's default light grey)
follow the theme. Switching theme re-applies the colours.

**What it never changes:** coloured headers, buttons and status colours, pale status banners (light green, light
yellow ...), white text on dark bars, colour swatches, matplotlib plots (they stay white), canvases that draw
(plots, photos, sketches). Only canvases that hold embedded widgets (scroll areas) are themed.

**Switch off:** set `ui.theme_plugin_windows` to `false` in `config/user_settings.json`, or start the toolkit with the
environment variable `TOOLKIT_NO_WINDOW_THEMING=1`. The explicit fixes in the core windows (Plugin Manager, start-up
dependency windows, import merge dialog, first-run wizard ...) stay on either way.

**Opt a widget out:** `theme_colors.keep_colors(widget)` (also protects everything inside it).

**Limits:** colours set after a window is built by `widget.configure(bg=...)` are caught by a second pass shortly
after the window opens and when a notebook tab changes, but not instantly. ttk styles that force a light colour and
Text/Treeview tags with light colours are not touched.
