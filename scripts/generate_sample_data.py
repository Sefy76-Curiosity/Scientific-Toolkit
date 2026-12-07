#!/usr/bin/env python3
"""
Generate comprehensive, field-targeted sample data for all 16 Scientific Toolkit field panels.
Each file contains 200 realistic samples with complete column sets for robust panel detection testing.
"""

import random
import csv

random.seed(42)  # Reproducible results

OUTPUT_DIR = "samples/"
N_SAMPLES = 200


def write_csv(filename, fieldnames, rows):
    """Write samples to CSV file."""
    with open(OUTPUT_DIR + filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    print(f"  Created {filename} with {len(rows)} samples")


# ============================================================================
# 1. GEOCHEMISTRY - Major oxides, trace elements
# ============================================================================
def generate_geochemistry():
    samples = []
    for i in range(N_SAMPLES):
        sio2 = round(random.uniform(45, 75), 2)
        tio2 = round(random.uniform(0.5, 3.0), 2)
        al2o3 = round(random.uniform(12, 18), 2)
        fe2o3 = round(random.uniform(2, 12), 2)
        feo = round(random.uniform(0.5, 8), 2)
        mgo = round(random.uniform(2, 10), 2)
        cao = round(random.uniform(4, 12), 2)
        na2o = round(random.uniform(2, 6), 2)
        k2o = round(random.uniform(0.5, 5), 2)
        p2o5 = round(random.uniform(0.1, 0.5), 2)
        mno = round(random.uniform(0.05, 0.2), 2)

        trace = {
            "Zr_ppm": round(random.uniform(50, 300), 1),
            "Nb_ppm": round(random.uniform(5, 50), 1),
            "Y_ppm": round(random.uniform(10, 60), 1),
            "Rb_ppm": round(random.uniform(10, 150), 1),
            "Sr_ppm": round(random.uniform(50, 400), 1),
            "Ba_ppm": round(random.uniform(50, 1000), 1),
            "Cr_ppm": round(random.uniform(10, 500), 1),
            "Ni_ppm": round(random.uniform(5, 300), 1),
            "V_ppm": round(random.uniform(20, 300), 1),
            "Sc_ppm": round(random.uniform(5, 50), 1),
            "La_ppm": round(random.uniform(5, 50), 1),
            "Ce_ppm": round(random.uniform(10, 100), 1),
            "Nd_ppm": round(random.uniform(5, 40), 1),
            "Sm_ppm": round(random.uniform(2, 15), 1),
            "Eu_ppm": round(random.uniform(0.5, 5), 1),
            "Gd_ppm": round(random.uniform(2, 15), 1),
            "Tb_ppm": round(random.uniform(0.5, 3), 1),
            "Dy_ppm": round(random.uniform(2, 10), 1),
            "Ho_ppm": round(random.uniform(0.5, 2), 1),
            "Er_ppm": round(random.uniform(1, 5), 1),
            "Yb_ppm": round(random.uniform(1, 5), 1),
            "Lu_ppm": round(random.uniform(0.2, 1), 1),
            "Hf_ppm": round(random.uniform(2, 10), 1),
            "Ta_ppm": round(random.uniform(0.5, 5), 1),
            "Th_ppm": round(random.uniform(1, 20), 1),
            "U_ppm": round(random.uniform(0.5, 10), 1),
        }

        sample = {
            "Sample_ID": f"GEO-{i+1:04d}",
            "Location": random.choice(["Quarry A", "Quarry B", "Outcrop C", "Drillhole D", "Field E"]),
            "RockType": random.choice(["Basalt", "Andesite", "Dacite", "Rhyolite", "Granite", "Gabbro"]),
            "SiO2_wt": sio2,
            "TiO2_wt": tio2,
            "Al2O3_wt": al2o3,
            "Fe2O3_wt": fe2o3,
            "FeO_wt": feo,
            "MnO_wt": mno,
            "MgO_wt": mgo,
            "CaO_wt": cao,
            "Na2O_wt": na2o,
            "K2O_wt": k2o,
            "P2O5_wt": p2o5,
            "LOI_wt": round(random.uniform(0.5, 3), 2),
            "Analyst": random.choice(["JSmith", "RJones", "MBrown", "DWilson"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        sample.update(trace)
        samples.append(sample)

    write_csv("geochemistry_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 2. GEOCHRONOLOGY - U-Pb isotopic data
# ============================================================================
def generate_geochronology():
    samples = []
    for i in range(N_SAMPLES):
        u238 = round(random.uniform(100, 2000), 1)
        th232 = round(random.uniform(10, 500), 1)
        pb206 = round(random.uniform(50, 1500), 1)
        pb207 = round(random.uniform(10, 200), 1)
        pb204 = round(random.uniform(0.1, 5), 2)

        r206_238 = round(pb206 / u238, 4)
        r207_235 = round(pb207 / u238 * 0.00725 * 63.5, 4)
        r207_206 = round(pb207 / pb206, 4)

        age206 = round(586 + random.uniform(-50, 2500), 1)
        age207 = round(age206 + random.uniform(-20, 20), 1)
        age207_206 = round(age206 + random.uniform(-30, 30), 1)
        disc = round(abs(1 - age207 / age206) * 100, 2)

        sample = {
            "Sample_ID": f"GEOCHRON-{i+1:04d}",
            "Mineral": "Zircon",
            "GrainID": f"G{i//5 + 1}",
            "SpotNumber": random.randint(1, 3),
            "U238_ppm": u238,
            "Th232_ppm": th232,
            "Pb206_ppm": pb206,
            "Pb207_ppm": pb207,
            "Pb204_ppm": pb204,
            "206Pb_238U": r206_238,
            "207Pb_235U": r207_235,
            "207Pb_206Pb": r207_206,
            "Age206_238_Ma": age206,
            "1s_abs_206": round(random.uniform(5, 30), 1),
            "Age207_235_Ma": age207,
            "1s_abs_207": round(random.uniform(5, 30), 1),
            "Age207_206_Ma": age207_206,
            "1s_abs_207_206": round(random.uniform(10, 50), 1),
            "Discordance_percent": disc,
            "Th_U": round(random.uniform(0.1, 2.0), 2),
            "CommonPb_corrected": random.choice(["Y", "N"]),
        }
        samples.append(sample)

    write_csv("geochronology_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 3. PETROLOGY - Modal mineralogy
# ============================================================================
def generate_petrology():
    samples = []
    rock_types = ["Granite", "Diorite", "Gabbro", "Basalt", "Rhyolite", "Andesite", "Syenite", "Norite"]

    for i in range(N_SAMPLES):
        rock = random.choice(rock_types)

        if rock == "Granite":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (30.5, 28.5, 25.5, 25.5, 5.5, 3.5, 2.5, 0.0, 0.0)
        elif rock == "Diorite":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (15.5, 2.5, 45.5, 2.5, 10.5, 0.5, 20.5, 3.5, 0.0)
        elif rock == "Gabbro":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (2.5, 1.5, 45.5, 1.5, 5.5, 0.0, 25.5, 18.5, 2.5)
        elif rock == "Basalt":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (0.0, 0.0, 50.5, 0.0, 5.5, 0.0, 15.5, 25.5, 5.5)
        elif rock == "Rhyolite":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (35.5, 10.5, 25.5, 15.5, 8.5, 3.5, 2.5, 0.0, 0.0)
        elif rock == "Andesite":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (10.5, 5.5, 40.5, 5.5, 10.5, 2.5, 18.5, 8.5, 1.5)
        elif rock == "Syenite":
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (5.5, 2.5, 30.5, 30.5, 8.5, 2.5, 10.5, 8.5, 1.5)
        else:  # Norite
            qz, fsp, plag, kfs, bio, musc, hbl, px, ol = (0.0, 0.0, 40.5, 0.0, 5.5, 0.0, 10.5, 40.5, 3.5)

        sample = {
            "Sample_ID": f"PETRO-{i+1:04d}",
            "Location": random.choice(["Outcrop A", "Outcrop B", "Quarry C", "Drillhole D"]),
            "RockType": rock,
            "Quartz_vol": round(qz + random.uniform(-2, 2), 1),
            "Plagioclase_vol": round(plag + random.uniform(-3, 3), 1),
            "KFeldspar_vol": round(kfs + random.uniform(-2, 2), 1),
            "AlkaliFeldspar_vol": round(kfs + random.uniform(-2, 2), 1),
            "Biotite_vol": round(bio + random.uniform(-1, 1), 1),
            "Muscovite_vol": round(musc + random.uniform(-0.5, 0.5), 1),
            "Hornblende_vol": round(hbl + random.uniform(-1, 1), 1),
            "Pyroxene_vol": round(px + random.uniform(-1, 1), 1),
            "Olivine_vol": round(ol + random.uniform(-0.5, 0.5), 1),
            "Opaque_vol": round(random.uniform(1, 5), 1),
            "Apatite_vol": round(random.uniform(0.1, 1), 1),
            "Zircon_vol": round(random.uniform(0.05, 0.5), 1),
            "Sphene_vol": round(random.uniform(0.1, 0.5), 1),
            "Calcite_vol": round(random.uniform(0, 1), 1),
            "Clay_vol": round(random.uniform(0, 1), 1),
            "Total_vol": round(random.uniform(98, 102), 1),
            "ColorIndex_M": round(random.uniform(5, 45), 1),
            "PointCount": random.randint(300, 1000),
            "ThinSection": f"TS-{i+1:03d}",
        }
        samples.append(sample)

    write_csv("petrology_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 4. STRUCTURAL GEOLOGY - Strike/dip, folds, faults
# ============================================================================
def generate_structural():
    samples = []
    feat_types = ["Bedding", "Joint", "Fault", "Foliation", "Cleavage", "Lineation", "FoldAxis", "ShearZone"]
    rock_types = ["Sandstone", "Limestone", "Shale", "Granite", "Schist", "Gneiss", "Marble", "Basalt"]
    shear = ["Dextral", "Sinistral", "Normal", "Reverse", "Oblique"]

    for i in range(N_SAMPLES):
        ft = random.choice(feat_types)
        strike = round(random.uniform(0, 360), 1)
        dip = round(random.uniform(0, 90), 1)
        dip_dir = round((strike + 90) % 360, 1) if random.random() > 0.5 else round(random.uniform(0, 360), 1)

        sample = {
            "StationID": f"STR-{i+1:03d}",
            "Location": random.choice(["Outcrop A", "Outcrop B", "Roadcut C", "Cliff D", "Quarry E"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "Geologist": random.choice(["JSmith", "RJones", "MBrown", "DWilson", "AKim"]),
            "FeatureType": ft,
            "Strike_deg": strike,
            "Dip_deg": dip,
            "DipDirection_deg": dip_dir,
            "Trend_deg": round(random.uniform(0, 360), 1) if ft in ["Lineation", "FoldAxis", "ShearZone"] else "",
            "Plunge_deg": round(random.uniform(0, 90), 1) if ft in ["Lineation", "FoldAxis"] else "",
            "Rake_deg": round(random.uniform(0, 90), 1) if ft in ["Fault", "ShearZone"] else "",
            "Pitch_deg": round(random.uniform(0, 90), 1) if ft == "Fault" else "",
            "FoldAxis_deg": round(random.uniform(0, 360), 1) if ft == "FoldAxis" else "",
            "FoldPlunge_deg": round(random.uniform(0, 90), 1) if ft == "FoldAxis" else "",
            "LineationType": random.choice(["Mineral", "Intersection", "Crenulation", "Stretching"]) if ft == "Lineation" else "",
            "FractureType": random.choice(["Extension", "Shear", "Tension", "Composite"]) if ft == "Joint" else "",
            "VeinType": random.choice(["Quartz", "Calcite", "Sulfide", "Hydrothermal"]) if random.random() > 0.7 else "",
            "FaultType": random.choice(["Normal", "Reverse", "Strike-slip", "Oblique"]) if ft == "Fault" else "",
            "ShearSense": random.choice(shear) if ft in ["ShearZone", "Fault"] else "",
            "RockType": random.choice(rock_types),
            "Comments": random.choice(["Well-developed", "Poorly preserved", "Moderate", "Intense", "Weak"]),
        }
        samples.append(sample)

    write_csv("structural_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 5. GEOPHYSICS - Gravity, magnetics, seismic
# ============================================================================
def generate_geophysics():
    samples = []
    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"GEO-{i+1:04d}",
            "StationID": f"STN-{i+1:03d}",
            "Latitude_deg": round(random.uniform(-90, 90), 6),
            "Longitude_deg": round(random.uniform(-180, 180), 6),
            "Elevation_m": round(random.uniform(0, 5000), 1),
            "Altitude_m": round(random.uniform(0, 5000), 1),
            "Gravity_mGal": round(random.uniform(-200, 200), 2),
            "G_obs_mGal": round(random.uniform(978000, 983000), 1),
            "Magnetic_nT": round(random.uniform(-5000, 50000), 1),
            "Mag_obs_nT": round(random.uniform(20000, 60000), 1),
            "Total_Field_nT": round(random.uniform(20000, 60000), 1),
            "IGRF_nT": round(random.uniform(20000, 60000), 1),
            "Bouguer_mGal": round(random.uniform(-300, 300), 2),
            "FreeAir_mGal": round(random.uniform(-100, 100), 2),
            "SeismicVelocity_km_s": round(random.uniform(2, 8), 2),
            "MagneticSusceptibility": round(random.uniform(0.001, 0.1), 4),
            "Resistivity_ohm_m": round(random.uniform(10, 10000), 1),
            "SP_mV": round(random.uniform(-100, 100), 1),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "Operator": random.choice(["JSmith", "RJones", "MBrown"]),
        }
        samples.append(sample)

    write_csv("geophysics_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 6. GIS & SPATIAL - Lat/long, UTM
# ============================================================================
def generate_spatial():
    samples = []
    for i in range(N_SAMPLES):
        lat = round(random.uniform(-90, 90), 6)
        lon = round(random.uniform(-180, 180), 6)
        utm_zone = f"{random.randint(1, 60)}{random.choice('CDEFGHJKLMNPQRSTUVWX')}"

        sample = {
            "Sample_ID": f"GIS-{i+1:04d}",
            "Latitude_deg": lat,
            "Longitude_deg": lon,
            "Lat_deg": lat,
            "Lon_deg": lon,
            "Easting_m": round(random.uniform(100000, 900000), 1),
            "Northing_m": round(random.uniform(1000000, 9000000), 1),
            "UTM_Zone": utm_zone,
            "UTM_Easting_m": round(random.uniform(100000, 900000), 1),
            "UTM_Northing_m": round(random.uniform(1000000, 9000000), 1),
            "Elevation_m": round(random.uniform(0, 5000), 1),
            "SampleType": random.choice(["Soil", "Rock", "Sediment", "Water", "Vegetation"]),
            "SiteName": f"Site-{i+1:03d}",
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("spatial_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 7. ARCHAEOLOGY - Lithic morphometrics
# ============================================================================
def generate_archaeology():
    samples = []
    raw_mats = ["Chert", "Obsidian", "Quartzite", "Basalt", "Flint", "Jasper"]
    art_types = ["Flake", "Blade", "Core", "Scraper", "Point", "Burin", "Chopper"]
    platforms = ["Cortical", "Faceted", "Linear", "Punctate", "Crushed"]

    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"ARCH-{i+1:04d}",
            "SiteCode": random.choice(["SITE-A", "SITE-B", "SITE-C", "LOC-12", "LOC-34"]),
            "Context": random.choice(["Surface", "Stratum A", "Stratum B", "Feature 1", "Hearth"]),
            "Length_mm": round(random.uniform(10, 150), 1),
            "Width_mm": round(random.uniform(5, 80), 1),
            "Thickness_mm": round(random.uniform(2, 40), 1),
            "Mass_g": round(random.uniform(1, 500), 1),
            "Weight_g": round(random.uniform(1, 500), 1),
            "Cortex_pct": round(random.uniform(0, 100), 1),
            "Raw_Material": random.choice(raw_mats),
            "Type": random.choice(art_types),
            "Retouch": random.choice(["None", "Marginal", "Invasive", "Steep", "Bifacial"]),
            "Platform": random.choice(platforms),
            "PlatformPrep": random.choice(["None", "Facetted", "Crushed", "Linear"]),
            "EdgeDamage": random.choice(["None", "Minor", "Moderate", "Heavy"]),
            "Patination": round(random.uniform(0, 100), 1),
            "Lithic_morphometrics": "Measured",
            "Artifact_catalogue": f"CAT-{i+1:04d}",
            "Excavator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("archaeology_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 8. ZOOARCHAEOLOGY - Faunal analysis
# ============================================================================
def generate_zooarchaeology():
    samples = []
    taxa = ["Bos taurus", "Ovis aries", "Capra hircus", "Sus scrofa", "Cervus elaphus", "Canis lupus"]
    elements = ["Femur", "Humerus", "Tibia", "Radius", "Ulna", "Scapula", "Pelvis", "Mandible", "Teeth"]
    skeletal = ["Longbone", "Flatbone", "Irregular", "Sesamoid"]
    faunal = ["Mammal", "Bird", "Fish", "Amphibian"]
    mods = ["None", "Cut mark", "Burning", "Carnivore", "Rodent", "Weathering"]

    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"ZOO-{i+1:04d}",
            "SiteCode": random.choice(["SITE-A", "SITE-B", "LOC-12"]),
            "Context": random.choice(["Layer 1", "Layer 2", "Feature 3", "Midden"]),
            "Taxon": random.choice(taxa),
            "NISP": random.randint(1, 100),
            "MNI": random.randint(1, 20),
            "Element": random.choice(elements),
            "Skeletal_Element": random.choice(skeletal),
            "Side": random.choice(["Left", "Right", "Axial", "Indeterminate"]),
            "Species": random.choice(taxa),
            "Bone": random.choice(elements),
            "Faunal_Group": random.choice(faunal),
            "d13C_permil": round(random.uniform(-25, -10), 2),
            "d15N_permil": round(random.uniform(2, 15), 2),
            "Collagen_pct": round(random.uniform(0, 5), 2),
            "FTIR_crystallinity": round(random.uniform(2.0, 4.0), 2),
            "Modification": random.choice(mods),
            "Weathering_stage": random.randint(0, 5),
            "Breakage_pattern": random.choice(["Fresh", "Dry", "Spiral", "Green"]),
            "Length_mm": round(random.uniform(20, 300), 1),
            "Weight_g": round(random.uniform(1, 1000), 1),
            "Excavator": random.choice(["JSmith", "RJones"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("zooarch_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 9. SPECTROSCOPY - FTIR/Raman peaks
# ============================================================================
def generate_spectroscopy():
    samples = []
    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"SPEC-{i+1:04d}",
            "SampleName": f"Spectral Sample {i+1}",
            "Technique": random.choice(["FTIR", "Raman", "UV-Vis", "NIR"]),
            "Instrument": random.choice(["FTIR-4700", "Ramanscope-2000", "UV-Vis-Pro", "NIR-Analyzer"]),
            "Wavenumber_cm-1": round(random.uniform(400, 4000), 1),
            "Wavelength_nm": round(random.uniform(200, 2500), 1),
            "RamanShift_cm-1": round(random.uniform(100, 3500), 1),
            "Absorbance_AU": round(random.uniform(0, 3), 3),
            "Transmittance_pct": round(random.uniform(0, 100), 1),
            "Intensity_counts": round(random.uniform(100, 100000), 1),
            "Reflectance_pct": round(random.uniform(0, 100), 2),
            "PeakPositions_cm-1": f"{round(random.uniform(500, 3000), 1)},{round(random.uniform(1000, 3500), 1)},{round(random.uniform(2800, 3000), 1)}",
            "PeakHeights": f"{round(random.uniform(0.5, 1.0), 2)},{round(random.uniform(0.4, 0.9), 2)},{round(random.uniform(0.3, 0.8), 2)}",
            "PeakPositions_nm": f"{round(random.uniform(400, 700), 1)},{round(random.uniform(500, 600), 1)}",
            "Peaks": random.randint(1, 20),
            "PeakList": f"peak1:{round(random.uniform(500, 3000), 1)},peak2:{round(random.uniform(1000, 3500), 1)}",
            "PeakTable": "Processed",
            "Compound": random.choice(["Quartz", "Calcite", "Organic", "Silicate", "Polymer"]),
            "BaselineCorrected": random.choice(["Yes", "No"]),
            "Normalized": random.choice(["Yes", "No"]),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("spectroscopy_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 10. CHROMATOGRAPHY - GC/HPLC peaks
# ============================================================================
def generate_chromatography():
    samples = []
    analytes = ["Benzene", "Toluene", "Xylene", "Ethanol", "Methanol", "Acetic acid", "Phenol", "Aniline"]
    compounds = ["C6H6", "C7H8", "C8H10", "C2H6O", "CH4O", "C2H4O2", "C6H6O", "C6H7N"]

    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"CHROM-{i+1:04d}",
            "SampleName": f"Chrom Sample {i+1}",
            "Instrument": random.choice(["GC-2010", "HPLC-1200", "GC-MS-5000", "HPLC-3000"]),
            "Technique": random.choice(["GC", "HPLC", "GC-MS", "LC-MS"]),
            "Retention_Time_min": round(random.uniform(1, 60), 2),
            "RT_min": round(random.uniform(1, 60), 2),
            "Peak_Area_mAU": round(random.uniform(100, 1000000), 1),
            "Area_mAU*s": round(random.uniform(100, 1000000), 1),
            "Peak_Height_mAU": round(random.uniform(50, 50000), 1),
            "Concentration_ppm": round(random.uniform(0.1, 1000), 2),
            "Analyte": random.choice(analytes),
            "Compound": random.choice(compounds),
            "Kovats_Index": round(random.uniform(800, 1400), 1),
            "Peak_Integration": "Baseline",
            "Peak_Shape": random.choice(["Gaussian", "Tail", "Front", "Bimodal"]),
            "Resolution": round(random.uniform(1.0, 3.0), 1),
            "PlateNumber": random.randint(1000, 10000),
            "TailingFactor": round(random.uniform(0.8, 2.0), 1),
            "Injection_volume_uL": round(random.uniform(1, 100), 1),
            "MobilePhase": random.choice(["Acetonitrile/Water", "Methanol/Water", "Hexane", "Ethanol"]),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("chromatography_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 11. ELECTROCHEMISTRY - Cyclic voltammetry
# ============================================================================
def generate_electrochemistry():
    samples = []
    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"ELECTRO-{i+1:04d}",
            "SampleName": f"Electro Sample {i+1}",
            "Instrument": random.choice(["Autolab", "CHI-600E", "Gamry", "Metrohm"]),
            "Technique": random.choice(["Cyclic Voltammetry", "EIS", "Linear Sweep", "Chronoamperometry"]),
            "Potential_V": round(random.uniform(-2, 2), 3),
            "Current_A": round(random.uniform(-0.001, 0.001), 6),
            "Voltage_V": round(random.uniform(-2, 2), 3),
            "Epa_V": round(random.uniform(-1, 1), 3),
            "Epc_V": round(random.uniform(-1, 1), 3),
            "Ipa_A": round(random.uniform(-0.001, 0.001), 6),
            "Ipc_A": round(random.uniform(-0.001, 0.001), 6),
            "Scan_Rate_mV_s": round(random.uniform(10, 1000), 1),
            "Impedance_ohm": round(random.uniform(1, 1000000), 1),
            "Frequency_Hz": round(random.uniform(0.1, 100000), 1),
            "E0_prime_V": round(random.uniform(-0.5, 0.5), 3),
            "DeltaEp_V": round(random.uniform(0.05, 0.2), 3),
            "Electrode": random.choice(["Glassy Carbon", "Gold", "Platinum", "Carbon Paste"]),
            "Electrolyte": random.choice(["KCl", "NaCl", "H2SO4", "PBS", "NaNO3"]),
            "ElectrodeArea_cm2": round(random.uniform(0.07, 1.0), 3),
            "Concentration_mM": round(random.uniform(0.1, 100), 1),
            "DiffusionCoeff_cm2_s": round(random.uniform(1e-6, 1e-4), 6),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("electrochem_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 12. MATERIALS SCIENCE - Stress-strain
# ============================================================================
def generate_materials():
    samples = []
    materials = ["Steel", "Aluminum", "Copper", "Titanium", "Concrete", "Polymer", "Ceramic"]

    for i in range(N_SAMPLES):
        uts = round(random.uniform(100, 2000), 1)
        yield_s = round(uts * random.uniform(0.4, 0.8), 1)
        youngs = round(random.uniform(10, 500), 1)

        sample = {
            "Sample_ID": f"MAT-{i+1:04d}",
            "SampleName": f"Material Sample {i+1}",
            "MaterialType": random.choice(materials),
            "SpecimenID": f"SPEC-{i+1:03d}",
            "Stress_MPa": round(random.uniform(0, uts), 2),
            "Strain_pct": round(random.uniform(0, 50), 2),
            "Force_N": round(random.uniform(1, 50000), 1),
            "Displacement_mm": round(random.uniform(0, 100), 2),
            "UTS_MPa": uts,
            "Yield_MPa": yield_s,
            "Hardness_HV": round(random.uniform(50, 1000), 1),
            "Tensile_strength_MPa": round(random.uniform(100, 2000), 1),
            "Youngs_Modulus_GPa": youngs,
            "Elongation_pct": round(random.uniform(1, 50), 2),
            "PoissonRatio": round(random.uniform(0.2, 0.4), 2),
            "Toughness_MJ_m3": round(random.uniform(1, 200), 1),
            "HardnessTest": random.choice(["Vickers", "Rockwell", "Brinell", "Knoop"]),
            "TensileTest": "Completed",
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("materials_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 13. SOLUTION CHEMISTRY - Water quality
# ============================================================================
def generate_solution():
    samples = []
    for i in range(N_SAMPLES):
        ph = round(random.uniform(3, 11), 2)
        ec = round(random.uniform(10, 50000), 1)
        tds = round(ec * 0.65, 1)
        ca = round(random.uniform(1, 200), 1)
        mg = round(random.uniform(0.1, 100), 1)
        na = round(random.uniform(1, 500), 1)
        k = round(random.uniform(0.1, 50), 1)
        hco3 = round(random.uniform(10, 500), 1)
        cl = round(random.uniform(1, 1000), 1)
        so4 = round(random.uniform(1, 1000), 1)
        no3 = round(random.uniform(0.1, 100), 1)

        sample = {
            "Sample_ID": f"SOLN-{i+1:04d}",
            "SampleName": f"Water Sample {i+1}",
            "Location": random.choice(["River A", "Lake B", "Well C", "Spring D", "Tap E"]),
            "pH": ph,
            "EC_uScm": ec,
            "TDS_mgL": tds,
            "Salinity_ppt": round(random.uniform(0, 35), 2),
            "Alkalinity_mgL": round(random.uniform(10, 500), 1),
            "Hardness_mgL": round(random.uniform(10, 1000), 1),
            "Calcium_mgL": ca,
            "Magnesium_mgL": mg,
            "Sodium_mgL": na,
            "Potassium_mgL": k,
            "Chloride_mgL": cl,
            "Sulfate_mgL": so4,
            "Nitrate_mgL": round(random.uniform(0.1, 100), 1),
            "Nitrite_mgL": round(random.uniform(0.01, 10), 2),
            "Phosphate_mgL": round(random.uniform(0.01, 5), 2),
            "Ammonia_mgL": round(random.uniform(0.01, 5), 2),
            "Iron_mgL": round(random.uniform(0.01, 10), 2),
            "Manganese_mgL": round(random.uniform(0.001, 5), 3),
            "DissolvedOxygen_mgL": round(random.uniform(0, 15), 1),
            "WaterQualityIndex": round(random.uniform(0, 100), 1),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("solution_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 14. MOLECULAR BIOLOGY - qPCR
# ============================================================================
def generate_molecular():
    samples = []
    targets = ["GAPDH", "ACTB", "TP53", "MYC", "EGFR", "BRCA1", "VEGFA", "IL6"]
    references = ["18S rRNA", "GAPDH", "ACTB", "HPRT1"]

    for i in range(N_SAMPLES):
        ct = round(random.uniform(15, 35), 2)

        sample = {
            "Sample_ID": f"MOL-{i+1:04d}",
            "SampleName": f"Molecular Sample {i+1}",
            "Ct_value": ct,
            "Cq": round(ct + random.uniform(-0.5, 0.5), 2),
            "Melt_Temp_C": round(random.uniform(70, 85), 2),
            "qPCR_cycles": 40,
            "Target": random.choice(targets),
            "Reference": random.choice(references),
            "Efficiency_pct": round(random.uniform(90, 110), 1),
            "Sample_ID_Alias": f"SAMPLE-{i+1:04d}",
            "Gene": random.choice(targets),
            "Relative_expression": round(random.uniform(0.1, 100), 2),
            "Fold_change": round(random.uniform(0.1, 50), 2),
            "NTC_detected": random.choice(["Yes", "No"]),
            "Replicate_variability_pct": round(random.uniform(1, 10), 1),
            "Ct_std_dev": round(random.uniform(0.1, 1.0), 2),
            "Extraction_method": random.choice(["Kit A", "Kit B", "Phenol-Chloroform"]),
            "RNA_conc_ng_ul": round(random.uniform(10, 500), 1),
            "A260_A280": round(random.uniform(1.8, 2.1), 2),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("molecular_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 15. METEOROLOGY - Weather data
# ============================================================================
def generate_meteorology():
    samples = []
    for i in range(N_SAMPLES):
        temp = round(random.uniform(-30, 45), 1)

        sample = {
            "Sample_ID": f"METEO-{i+1:04d}",
            "StationID": f"STN-{i+1:03d}",
            "Location": random.choice(["Station A", "Station B", "Airport C", "Mountain D", "Coast E"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
            "Time": f"{random.randint(0,23):02d}:{random.randint(0,59):02d}",
            "Temperature_C": temp,
            "Temp_C": temp,
            "Precipitation_mm": round(random.uniform(0, 200), 1),
            "Rainfall_mm": round(random.uniform(0, 200), 1),
            "Humidity_pct": round(random.uniform(0, 100), 1),
            "Wind_Speed_m_s": round(random.uniform(0, 30), 1),
            "Wind_Direction_deg": round(random.uniform(0, 360), 1),
            "Pressure_hPa": round(random.uniform(900, 1100), 1),
            "Pressure_hPa_station": round(random.uniform(900, 1100), 1),
            "Solar_Radiation_W_m2": round(random.uniform(0, 1200), 1),
            "Dewpoint_C": round(random.uniform(-40, 30), 1),
            "Wind_Gust_m_s": round(random.uniform(0, 50), 1),
            "CloudCover_pct": round(random.uniform(0, 100), 1),
            "Visibility_km": round(random.uniform(0, 50), 1),
            "Weather_Condition": random.choice(["Clear", "Partly Cloudy", "Cloudy", "Rain", "Snow", "Fog"]),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
        }
        samples.append(sample)

    write_csv("meteorology_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# 16. PHYSICS - Time series, signal
# ============================================================================
def generate_physics():
    samples = []
    for i in range(N_SAMPLES):
        sample = {
            "Sample_ID": f"PHYS-{i+1:04d}",
            "SampleName": f"Physics Sample {i+1}",
            "Instrument": random.choice(["Oscilloscope", "DAQ-6000", "Sensor-Pro", "Multimeter-Pro"]),
            "Time_s": round(random.uniform(0, 1000), 3),
            "Signal_V": round(random.uniform(-5, 5), 4),
            "Amplitude_V": round(random.uniform(0, 10), 3),
            "Voltage_V": round(random.uniform(-10, 10), 3),
            "Current_A": round(random.uniform(-0.1, 0.1), 5),
            "Power_W": round(random.uniform(0, 1000), 2),
            "Acceleration_m_s2": round(random.uniform(-20, 20), 2),
            "Force_N": round(random.uniform(-1000, 1000), 1),
            "Pressure_Pa": round(random.uniform(0, 200000), 1),
            "Displacement_mm": round(random.uniform(-50, 50), 2),
            "Frequency_Hz": round(random.uniform(0.1, 10000), 1),
            "FFT_amplitude": round(random.uniform(0, 100), 2),
            "SignalToNoise_ratio": round(random.uniform(1, 100), 1),
            "Voltage_signal": "Measured",
            "Time_series": "Recorded",
            "SamplingRate_Hz": round(random.uniform(100, 100000), 1),
            "Channel": random.randint(1, 8),
            "Operator": random.choice(["JSmith", "RJones", "AKim"]),
            "Date": f"2024-{random.randint(1,12):02d}-{random.randint(1,28):02d}",
        }
        samples.append(sample)

    write_csv("physics_test.csv", list(samples[0].keys()), samples)


# ============================================================================
# MAIN
# ============================================================================
if __name__ == "__main__":
    print("Generating comprehensive field panel test samples...")
    print(f"Output directory: {OUTPUT_DIR}/")
    print(f"Samples per panel: {N_SAMPLES}")
    print()

    generate_geochemistry()
    generate_geochronology()
    generate_petrology()
    generate_structural()
    generate_geophysics()
    generate_spatial()
    generate_archaeology()
    generate_zooarchaeology()
    generate_spectroscopy()
    generate_chromatography()
    generate_electrochemistry()
    generate_materials()
    generate_solution()
    generate_molecular()
    generate_meteorology()
    generate_physics()

    print()
    print(f"All 16 field panel test samples generated successfully!")
    print(f"Total samples: {N_SAMPLES * 16}")