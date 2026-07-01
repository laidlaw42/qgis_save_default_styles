# Save Default Styles (QGIS plugin)

One-click batch version of **Layer Properties → Save As Default** / **Restore
Default**. It saves (or restores) the *default* style for **every loaded,
visible and valid layer**, after asking — once — whether to use the
**datasource database** or the **local QGIS database**.

## Features

- Two toolbar buttons, each with a custom generated icon:
  - **Save default style** (layers + star badge).
  - **Restore default style** (layers + circular-arrow badge).
- The toolbar can be shown/hidden by right-clicking any toolbar and toggling
  **Save Default Styles** (it is also a normal QGIS dockable toolbar).
- Acts on all layers that are **loaded**, **visible** (ticked in the Layers
  panel) and **valid** — nothing else is touched.
- Both actions prompt for **Datasource Database** vs **Local Database**.
  - *Datasource* uses the provider's `layer_styles` table (GeoPackage,
    PostGIS, SpatiaLite, MS SQL, Oracle, SAP HANA, …).
  - Layers whose provider can't use their datasource (shapefiles, plain
    rasters, …) fall back to the local database automatically and are listed in
    the summary.
- Works on **QGIS 3 (Qt5)** and **QGIS 4 (Qt6)**.

## Install

### From ZIP (recommended)

1. Build the ZIP (or use the bundled `save_default_styles.zip`):
   ```powershell
   Compress-Archive -Path .\save_default_styles -DestinationPath .\save_default_styles.zip -Force
   ```
2. In QGIS: **Plugins → Manage and Install Plugins → Install from ZIP**, pick
   `save_default_styles.zip`, **Install Plugin**.

### Manual copy

Copy the inner `save_default_styles` folder into your profile's plugin
directory, then enable it in the Plugin Manager:

- QGIS 3 (Windows): `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`
- QGIS 4 (Windows): `%APPDATA%\QGIS\QGIS4\profiles\default\python\plugins\`

You can open the exact path from QGIS via **Settings → User Profiles → Open
Active Profile Folder**, then go into `python\plugins`.

## Use

1. Tick the layers you want in the **Layers** panel.
2. To **save**: style the layers, click the **star** button, choose
   **Datasource Database** or **Local Database**.
3. To **restore**: click the **circular-arrow** button, choose the same, and
   each layer reverts to its stored default style.
4. A message-bar confirmation appears; a dialog is shown only if some layers
   fell back to local storage or failed.

## Notes / compatibility

- Imports go through `qgis.PyQt`, so the same code runs on PyQt5 and PyQt6.
- `QAction` moved from `QtWidgets` (Qt5) to `QtGui` (Qt6); the plugin imports it
  from whichever is available.
- The local save uses `saveNamedStyle(styleURI())`, which is what
  `saveDefaultStyle()` does internally but with a signature that stayed stable
  across versions. The datasource save uses `saveStyleToDatabase("", "", True,
  "")` and normalises the return value (its shape changed between releases).
- Restore uses QGIS' own loaders so complex renderers (categorized, graduated,
  rule-based) are rebuilt exactly as in the GUI: `loadNamedStyle(styleURI())`
  for local, and `loadDefaultStyle()` for the datasource-preferred case. After
  loading, `emitStyleChanged()` + `refreshLayerSymbology()` keep the legend and
  canvas in sync (without `emitStyleChanged()` categorized legends can be left
  showing stale categories).
- `metadata.txt` sets `qgisMaximumVersion=4.99` and `supportsQt6=yes` so the
  plugin installs on QGIS 4 (the implicit max would otherwise block it).
