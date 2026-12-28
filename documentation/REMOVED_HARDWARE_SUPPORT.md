# Removed hardware support

Live control of the instruments below has been **removed**. The commands the Toolkit sent to them were
fabricated by AI: they were not taken from any manufacturer document, and some would have started a test
or a measurement. Do not use any release made before this change to control these instruments.

The names stay in the menus; Connect refuses with an explanation.

**What Import File can read** for these techniques:

| Technique | Import File |
|---|---|
| Nanoindentation | Hysitron and MTS/KLA text exports |
| Rheology | TA and text exports with shear rate / viscosity columns |
| Mechanical testing | CSV with stress and strain columns and units (Instron Bluehill export) |
| Thermal conductivity, microhardness, profilometry | **No file reader.** Type the results in by hand. |

These readers have not been verified against vendor-documented file formats. The Bluehill reader follows
the layout used by the open-source `bluehill-tensile-analysis` scripts and is tested with a made-up file.

Support will return only when written from the manufacturer's own documentation. "Not yet found" means
exactly that, not that no document exists. If you have the remote-control or serial-interface manual for
your instrument, please send it (or a link) to the project.

**Restored:** Brookfield DV-III+, rewritten from Brookfield manual M/98-211, Appendices D and G. Choose Rheology, enter the speed (RPM) and the spindle entry code.

## Nanoindentation

| Instrument | Status of a real source |
|---|---|
| Hysitron TI-980 | Not yet found |
| Hysitron TI-Premier | Not yet found |
| MTS Nano Indenter G200 | Not yet found |
| KLA iNano | Not yet found |
| Bruker Hysitron | Not yet found |

## Mechanical testing

| Instrument | Status of a real source |
|---|---|
| Instron 5900 Series | Control API is part of the licensed Bluehill Universal software; no public command reference found. Import File reads exported CSV. |
| Instron 68xx ElectroPuls | Not yet found |
| MTS Criterion | Not yet found |
| ZwickRoell Z series | Not yet found |
| Shimadzu AGX-V | Not yet found |

## Rheology

| Instrument | Status of a real source |
|---|---|
| TA Instruments DHR-3 | Only a paid vendor option (TRIOS REST API) was found. Not pursued: the Toolkit requires no purchases. |
| TA Instruments AR-G2 | Not yet found |
| Anton Paar MCR 702 | Not yet found |
| Anton Paar MCR 302 | Not yet found |
| Malvern Kinexus | Not yet found |

## Thermal conductivity

| Instrument | Status of a real source |
|---|---|
| Netzsch LFA 457 | Not yet found |
| Netzsch LFA 467 | Not yet found |
| C-Therm TCi | Not yet found |
| Hot Disk TPS 2500S | Not yet found |
| TA Instruments DTC-300 | Not yet found |

## Microhardness

| Instrument | Status of a real source |
|---|---|
| Struers DuraScan 70G5 | Not yet found |
| Wilson VH3300 | Not yet found |
| Buehler Wilson VH1202 | Not yet found |
| Leco LM810 | Not yet found |
| Mitutoyo HM-200 | Not yet found |

## Profilometry

| Instrument | Status of a real source |
|---|---|
| Bruker DektakXT | Not yet found |
| KLA Tencor P-7 | Not yet found |
| Mitutoyo SJ-410 | Not yet found |
| Taylor Hobson Form Talysurf | Not yet found |
| Zygo NewView 9000 | Guide listed for download: Mx Remote Access Guide OMP-0600A (https://www.zygo.com/products/metrology-systems/3d-optical-profilers/newview-9000). Driver not written. |

---

# Removed after the second driver audit

Import File and manual entry are unaffected. "To restore" names the document that would be needed; if you
can download it, send it to the project. A title listed as "not read" has not been checked for commands.

## Archaeology

| Instrument | Status of a real source |
|---|---|
| Risø DA-20 | DTU reader manual describes the Sequence Editor, not a serial protocol. |
| Freiberg Lexsyg | No document found |
| Sensys MXPDA | No document found |
| Trimble total stations | No command protocol found |
| Konica Minolta CM | CM-700d/600d manual mentions PC commands but lists none. |

## Solution chemistry

| Instrument | Status of a real source |
|---|---|
| Mettler SevenExcellence | To restore, download (not read): "User Manual SevenExcellence", https://www.mt.com/dam/MT-TW/PDFs/%E5%AF%A6%E9%A9%97%E5%AE%A4%E5%88%86%E6%9E%90%E5%84%80%E5%99%A8%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8A/%E6%A1%8C%E4%B8%8A%E5%9E%8B%E9%85%B8%E9%B9%BC%E5%BA%A6%E8%A8%88/SevenExcellence_en.pdf |
| Mettler Seven2Go Pro, FiveEasy Plus | To restore, download (not read): "Seven2Go pro Cal S9 Operating Instructions", https://www.mt.com/dam/MT-TW/PDFs/%E5%AF%A6%E9%A9%97%E5%AE%A4%E5%88%86%E6%9E%90%E5%84%80%E5%99%A8%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8A/%E6%94%9C%E5%B8%B6%E5%9E%8B%E9%85%B8%E9%B9%BC%E5%BA%A6%E8%A8%88/S9_en.pdf |
| Horiba LAQUAtwin | The manual read describes no data interface. |
| YSI ProDSS, Pro10, Pro1030, ProODO | ProDSS manual 626973-01 has no host commands; the other manuals were not opened. |
| Hach HQ440d, HQ1140, HQ30d, sensION+ | Only installation manuals were read; the user manuals are needed. |
| WTW Multi 3510, inoLab 7110, Cond 7110 | Related manuals show pushed data but no record layout. A MultiLab Importer manual might give it. |
| Generic USB multi-meter, HM Digital COM-100 | No data output documented |

## Physical properties, zooarchaeology

| Instrument | Status of a real source |
|---|---|
| AGICO Kappabridge | To restore, download (not read): "MFK2 User Manual", https://wiki.iodp.tamu.edu/download/attachments/12353722/MFK2%20User%20Manual.pdf |
| Terraplus KT-10/20 | KT-10 manual describes transfer through GeoView only. |
| Generic serial susceptibility, generic USB HID caliper | No generic protocol exists |
| iGaging / AccuRemote | No manufacturer format document found |
| Fowler / Starrett IP67 | Manuals mention a data cable but give no format. |
| Mitutoyo direct USB HID | No source. Use an IT-007R or U-WAVE-R and pick its COM port. |

## Spectroscopy, chemistry, clinical, geophysics

| Instrument | Status of a real source |
|---|---|
| PerkinElmer FTIR, Agilent handheld FTIR | No command or programming document found |
| Metrohm Mira | Manual 809268005EN: a keyword search showed no SDK or API. |
| Mettler T50/T70/T90 titrators | No command set found |
| Radiometer blood gas analyzers | No interface protocol read. "ABL800 FLEX Reference Manual Edition J" may cover it: https://bioclinicalservices.com.au/radiometer/clinical/abl800-flex-reference-manual-edition-j |
| LEMI variometer | No manufacturer data format found |
| Geonics EM31, EM34, original EM38 | Only EM38-MK2 is supported. To restore, download (not read): https://www.geonics.com/pdfs/computerinterface/eM31_Interface.pdf, .../em34_Interface.pdf, .../eM38_Interface.pdf |

## Kept, with limits

- **B&W Tek:** uses the vendor's `bwtekusb.dll` (SDK-S manual, read from a copy on a university server, not the
  maker's site). Whether the SDK costs money was not checked. NanoRam is not covered.
- **Garmin GLO 2:** read as NMEA over a COM port; no Garmin document read confirms that it sends NMEA.
- **GEM GSM-19:** the live line format is inferred from the manual's file format. GSM-90 is not verified.
- **Dino-Lite and generic USB microscopes:** plain OpenCV capture; not checked against a source.
