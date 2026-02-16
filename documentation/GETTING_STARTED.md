# Getting Started with Scientific Toolkit

## Your 20-Hour Path to Productivity

This guide will take you from installation to productive research in about 20 hours of learning time (vs. 200+ hours for R + QGIS + Python).

---

## ⏱️ Time Commitment

**Day 1 (2-3 hours):** Installation + basic interface  
**Day 2 (3-4 hours):** Data import + statistics  
**Day 3 (3-4 hours):** Plotting + visualization  
**Day 4 (3-4 hours):** GIS + spatial analysis  
**Day 5 (4-5 hours):** Advanced features + your research  

**Total: 15-20 hours to full productivity**

Compare to:
- R: 100-200 hours
- QGIS: 40-60 hours  
- Python: 80-120 hours
- **Total: 220-380 hours**

---

## 📅 Day 1: Installation & Interface (2-3 hours)

### Hour 1: Install Everything

**Follow [INSTALLATION.md](INSTALLATION.md) for your platform**

Quick version:
```bash
# 1. Clone
git clone https://github.com/sefy-levy/scientific-toolkit.git
cd scientific-toolkit

# 2. Virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Install
pip install -r requirements.txt  # Full (recommended)
# OR
pip install -r requirements-minimal.txt  # Faster, basic features

# 4. Run
python Scientific-Toolkit.py
```

**Troubleshooting:** If it doesn't work, see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)

### Hour 2: Learn the Interface

**When toolkit opens, you'll see three panels:**

**Left Panel (Data Browser):**
- File explorer for your data
- Recent files
- Sample data library

**Center Panel (Workspace):**
- Tabs: Data Table | Visualizations | Maps | Results
- This is where you see your data and results

**Right Panel (Controls):**
- Tabs: Filter | Classify | Export | Plugins | Settings
- This is where you DO things

**Status Bar (Bottom):**
- Shows what's happening
- Sample count, loaded plugins

### Hour 3: First Analysis with Sample Data

**Load sample data:**
1. Click "Open Data" (left panel)
2. Navigate to `samples/master_test_list.csv`
3. Click "Load"
4. Data appears in center panel

**Run a classification:**
1. Go to "Classify" tab (right panel)
2. Select "TAS Diagram" from dropdown
3. Read requirements (needs SiO2, Na2O, K2O)
4. Click "Run Classification"
5. New column appears with rock types!

**Create a plot:**
1. Select samples in data table (Ctrl+A for all)
2. Click "Plot" button
3. Choose plot type: "Scatter"
4. X-axis: SiO2_wt%
5. Y-axis: Na2O_wt% + K2O_wt%
6. Color by: TAS_Classification
7. Click "Generate"
8. **Beautiful publication-ready TAS diagram!**

**✅ Day 1 Complete! You've done your first analysis.**

---

## 📅 Day 2: Data Import & Statistics (3-4 hours)

### Hour 1: Import Your Own Data

**From CSV/Excel:**
1. File → Open
2. Select your file
3. Configure settings:
   - Delimiter (comma, tab, etc.)
   - Decimal separator (. or ,)
   - Skip rows (if needed)
4. Click Import

**From XRF Instrument:**
1. Plugins → Hardware → Your instrument
2. Click "Connect" or "Import Data"
3. Select files
4. Data loads automatically

**Column Standardization:**
- Toolkit auto-detects: "Zr", "Zr_ppm", "Zr (ppm)", "Zirconium" → all become "Zr_ppm"
- If needed: Edit → Standardize Column Names

### Hour 2: Data Validation

**Check your data quality:**
1. Tools → Data Validation
2. Select checks:
   - Missing values
   - Negative values (elements should be positive)
   - Outliers (>3σ)
   - Duplicates
3. Click "Validate"
4. Review flagged issues
5. Fix or flag problematic samples

**Filter data:**
1. Right Panel → Filter tab
2. Add conditions: `SiO2_wt% > 45 AND TiO2_wt% < 2`
3. Click "Apply Filter"
4. Only matching samples shown

### Hours 3-4: Statistics

**Basic statistics:**
1. Plugins → Software → Scientific Analysis Suite
2. Select columns for analysis
3. Tab: "Descriptive Statistics"
4. Click "Calculate"
5. Get: mean, median, SD, min, max, quartiles

**Compare groups (t-test):**
1. Same plugin
2. Tab: "Parametric Tests"
3. Select two groups (e.g., Site A vs. Site B)
4. Select variable (e.g., Zr_ppm)
5. Choose "Independent T-Test"
6. Click "Run"
7. Get: t-value, p-value, interpretation

**ANOVA (3+ groups):**
1. Select 3+ groups
2. Choose "One-Way ANOVA"
3. Click "Run"
4. If significant, run "Tukey Post-Hoc"

**Correlations:**
1. Select 2+ numerical columns
2. Tab: "Correlation Analysis"
3. Choose type: Pearson (linear) or Spearman (rank)
4. Click "Calculate"
5. Get correlation matrix with p-values

**✅ Day 2 Complete! You can now import data and run statistics.**

---

## 📅 Day 3: Plotting & Visualization (3-4 hours)

### Hour 1: Basic Plots

**Scatter plot:**
1. Select data
2. View → Create Plot
3. X-axis: Choose column
4. Y-axis: Choose column
5. Color by: (optional) Group column
6. Click "Generate"

**Box plot (compare groups):**
1. Plot type: Box Plot
2. Y-axis: Variable
3. X-axis: Groups
4. Click "Generate"

**Histogram:**
1. Plot type: Histogram
2. Column: Your variable
3. Bins: 20 (default)
4. Click "Generate"

### Hour 2: Publication Plots

**Using Ultimate Publication Plotter:**
1. Plugins → Add-ons → Ultimate Publication Plotter
2. Select journal format: "Nature (2-col)" or "Science"
3. Set DPI: 600 (for publication)
4. Create plot as before
5. Customize:
   - Font sizes
   - Marker sizes
   - Colors
   - Legend position
6. Export: PNG, SVG, or PDF

**REE Spider Diagram:**
1. Same plugin
2. Plot type: "REE Spider"
3. Select REE columns (La, Ce, Pr, Nd, ...)
4. Choose normalization: "Chondrite (Sun & McDonough 1989)"
5. Click "Generate"
6. **Professional spider diagram ready for publication!**

### Hours 3-4: Specialized Plots

**Ternary diagram:**
1. Plugins → Software → Ternary Diagrams
2. Select 3 components (must sum to 100 or will normalize)
3. Add data points
4. Customize fields/boundaries
5. Export

**Discrimination diagrams:**
1. Plugins → Software → Discrimination Diagrams
2. Choose type: Zr vs. Nb, Nb vs. Y, etc.
3. Load reference fields
4. Plot your samples
5. See which field they plot in

**✅ Day 3 Complete! You can create publication-ready figures.**

---

## 📅 Day 4: GIS & Spatial Analysis (3-4 hours)

### Hour 1: Basic Mapping

**Create simple map:**
1. Ensure data has Latitude and Longitude columns
2. Plugins → Software → Quartz GIS Pro
3. Click "Import Points from Table"
4. Select Lat/Lon columns
5. Choose coordinate system (usually WGS84)
6. Click "Create Map"

**Add basemap:**
1. Basemaps menu → OpenStreetMap
2. Or: Satellite, Terrain, etc.
3. Map updates with background

### Hour 2: Style and Analyze

**Color by attribute:**
1. Right-click layer
2. "Style Layer"
3. Color by: Your classification
4. Choose color scheme
5. Apply

**Measure distance:**
1. Tools → Measure
2. Click two points
3. Distance + bearing shown in status bar

**Buffer analysis:**
1. Select points
2. Analysis → Buffer
3. Enter distance (e.g., 5 km)
4. Generate buffer zones

### Hour 3: Advanced Spatial

**Kriging interpolation:**
1. Plugins → Software → Spatial Kriging
2. Select element to interpolate
3. Choose method: Ordinary Kriging
4. Set parameters (variogram model)
5. Click "Interpolate"
6. Get contour map of element distribution

**Viewshed analysis:**
1. Load DEM (digital elevation model)
2. Right-click observation point
3. "Viewshed from here"
4. See visible areas from that location

### Hour 4: Integration

**Complete workflow:**
1. Map sample locations
2. Color by classification
3. Add kriging interpolation layer
4. Add viewshed from site
5. Export to Google Earth (KML)
6. **Complete spatial analysis!**

**Export to QGIS:**
1. File → Export → QGIS Project
2. Opens in QGIS with all styling preserved
3. Use QGIS for advanced processing if needed

**✅ Day 4 Complete! You can do spatial analysis and GIS.**

---

## 📅 Day 5: Advanced Features & Your Research (4-5 hours)

### Hour 1: PCA for Provenance

**Principal Component Analysis:**
1. Plugins → Software → PCA+LDA Explorer
2. Select elements for analysis (e.g., Zr, Nb, Y, Rb, Sr)
3. Check "Standardize data"
4. Click "Run PCA"

**Results:**
- Scree plot (variance explained)
- Loading plot (which elements matter)
- Score plot (sample groupings)
- Biplot (samples + loadings)

**Interpretation:**
- Samples that cluster together = similar composition
- Far apart = different sources/processes
- PC1 and PC2 usually explain 60-80% of variance

### Hour 2: Machine Learning Classification

**Random Forest:**
1. Same plugin (PCA+LDA Explorer)
2. Tab: "Classification"
3. Select features (elements)
4. Select target (known groups)
5. Choose "Random Forest"
6. Click "Train Model"

**Results:**
- Accuracy (how well it works)
- Confusion matrix (which groups confused)
- Feature importance (which elements matter most)
- Can predict unknown samples

### Hour 3: AI Assistant

**Ask questions about your data:**
1. Plugins → Add-ons → Claude AI (or ChatGPT, Gemini, etc.)
2. Set API key (if not already)
3. Chat interface opens
4. Ask:
   - "What's the average Zr/Nb ratio for Site A?"
   - "Are there statistically significant differences between sites?"
   - "What's the most likely provenance based on this PCA?"
   - "Suggest additional analyses for this data"

**Get insights:**
- AI interprets your results
- Suggests next steps
- Helps write methods section
- **Like having a senior researcher available 24/7**

### Hours 4-5: Your Actual Research

**Now apply everything to your project:**

1. **Import your data** (instruments or files)
2. **Clean and validate** (remove outliers, check quality)
3. **Run statistics** (t-tests, ANOVA, correlations)
4. **Run PCA** (group samples by similarity)
5. **Create plots** (publication-ready figures)
6. **Map results** (spatial distribution)
7. **Get AI insights** (interpretation help)
8. **Export everything** (figures, data, maps)

**Complete workflow in ONE tool!**

**✅ Day 5 Complete! You're fully productive!**

---

## 🎯 Quick Reference (After 20 Hours)

### Daily Tasks (You'll Do These Every Day):

**Import data:** File → Open, or Hardware plugin → Import
**Basic stats:** Scientific Analysis Suite → Descriptive
**Compare groups:** Scientific Analysis Suite → T-Test or ANOVA
**Plot:** View → Create Plot, or Publication Plotter
**Map:** Quartz GIS → Import Points
**Export:** Right panel → Export tab

### Weekly Tasks:

**PCA:** PCA+LDA Explorer → Run PCA
**ML classification:** PCA+LDA Explorer → Classification
**Spatial kriging:** Spatial Kriging → Interpolate
**Advanced plots:** Ternary Diagrams, REE Spider, Discrimination

### Monthly Tasks:

**Complex workflows:** Combine multiple analyses
**AI consultation:** Ask AI for interpretation help
**Export to other tools:** QGIS, R (if needed advanced features)

---

## 💡 Tips for Faster Learning

### Week 1 (Getting Comfortable):
- Use sample data first (no fear of breaking things)
- Try every menu option (explore freely)
- Read tooltips (hover over buttons)
- Watch status bar (shows what's happening)

### Week 2 (Getting Productive):
- Import your own data
- Try analyses relevant to your research
- Create plots for your paper
- Ask AI assistant when stuck

### Week 3 (Getting Expert):
- Learn keyboard shortcuts (Ctrl+O, Ctrl+S, etc.)
- Customize settings to your preferences
- Create templates for repeated analyses
- Integrate into your daily workflow

### Week 4 (Getting Advanced):
- Try all 80 plugins (find hidden gems)
- Experiment with AI assistants
- Learn advanced classification systems
- Export to QGIS/R for specialized needs

---

## 🚀 Next Steps

### After This Guide:

1. **Read [USER_GUIDE.md](USER_GUIDE.md)** - Complete reference for all features
2. **Watch video tutorials** - docs/tutorials/ (visual learning)
3. **Join discussions** - GitHub Discussions (ask questions, share tips)
4. **Read [REFERENCES.md](REFERENCES.md)** - Cite methods properly in papers

### Common Questions:

**"I'm stuck on X"** → Check [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
**"How do I cite this?"** → See [README.md](README.md#citation) citation section
**"Can it do Y?"** → See [USER_GUIDE.md](USER_GUIDE.md) complete feature list
**"It's not working"** → GitHub Issues or email sefy76@gmail.com

---

## 📊 Track Your Progress

### ✅ Checklist:

**Day 1:**
- [ ] Installed successfully
- [ ] Loaded sample data
- [ ] Ran first classification
- [ ] Created first plot

**Day 2:**
- [ ] Imported my own data
- [ ] Validated data quality
- [ ] Ran statistics (t-test or ANOVA)
- [ ] Calculated correlations

**Day 3:**
- [ ] Created publication plot
- [ ] Made REE spider diagram
- [ ] Customized plot appearance
- [ ] Exported figure at 600 DPI

**Day 4:**
- [ ] Mapped sample locations
- [ ] Added basemap
- [ ] Ran spatial analysis (kriging or viewshed)
- [ ] Exported to Google Earth

**Day 5:**
- [ ] Ran PCA on my data
- [ ] Tried machine learning
- [ ] Used AI assistant
- [ ] Completed full analysis for my project

**Bonus:**
- [ ] Read complete USER_GUIDE.md
- [ ] Explored all 80 plugins
- [ ] Asked question on GitHub Discussions
- [ ] Helped another user

---

## 🎓 You're Ready!

After 20 hours, you can:
- ✅ Import data from 26 instruments
- ✅ Run all standard statistics
- ✅ Create publication-quality figures
- ✅ Do GIS and spatial analysis
- ✅ Use machine learning for classification
- ✅ Get AI-assisted interpretation
- ✅ Complete your research workflow in one tool

**Time invested:** 20 hours  
**Alternative time:** 220-380 hours (R + QGIS + Python)  
**Time saved:** 200-360 hours  
**Money saved:** $2,400/year

**Welcome to professional scientific analysis at zero cost!** 🎉

---

**Questions? Email: sefy76@gmail.com**

**Having trouble? See [TROUBLESHOOTING.md](TROUBLESHOOTING.md)**

**Want more details? Read [USER_GUIDE.md](USER_GUIDE.md)**
