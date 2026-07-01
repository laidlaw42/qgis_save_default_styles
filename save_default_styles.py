# -*- coding: utf-8 -*-
"""Save / Restore Default Styles.

Adds two toolbar buttons:

* **Save default style** — saves the current style as the *default* style for
  every loaded, visible and valid layer at once.
* **Restore default style** — re-applies each layer's saved *default* style.

Both ask — once — whether to use the **datasource database** or the **local
QGIS database**.

Designed to run unchanged on QGIS 3 (Qt5 / PyQt5) and QGIS 4 (Qt6 / PyQt6) by
importing through the ``qgis.PyQt`` compatibility shim and probing for the few
API signatures that drifted between versions.
"""

import os

from qgis.PyQt.QtGui import QIcon
try:
    # Qt6 (QGIS 4): QAction was moved into QtGui.
    from qgis.PyQt.QtGui import QAction
except ImportError:
    # Qt5 (QGIS 3): QAction lives in QtWidgets.
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import QMessageBox
from qgis.core import QgsProject, Qgis

MENU_NAME = "Save Default Styles"
TOOLBAR_TITLE = "Save Default Styles"

# Providers that can store styles in the datasource itself (a ``layer_styles``
# table). For the generic OGR provider only GeoPackage qualifies.
_DB_PROVIDERS = {"postgres", "spatialite", "mssql", "oracle", "hana", "db2"}


class SaveDefaultStyles:
    """Plugin implementation."""

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.actions = []
        self.toolbar = None

    # -- QGIS plugin lifecycle ------------------------------------------------

    def initGui(self):  # noqa: N802
        self.toolbar = self.iface.addToolBar(TOOLBAR_TITLE)
        self.toolbar.setObjectName("SaveDefaultStylesToolbar")

        self._add_action(
            "icon.svg",
            "Save default style for visible layers",
            "Save the current style as default for all loaded, visible, valid layers",
            self.run_save,
            "saveDefaultStylesAction",
        )
        self._add_action(
            "icon_restore.svg",
            "Restore default style for visible layers",
            "Restore the saved default style for all loaded, visible, valid layers",
            self.run_restore,
            "restoreDefaultStylesAction",
        )

    def _add_action(self, icon_file, text, tooltip, slot, object_name):
        icon = QIcon(os.path.join(self.plugin_dir, icon_file))
        action = QAction(icon, text, self.iface.mainWindow())
        action.setObjectName(object_name)
        action.setToolTip(tooltip)
        action.triggered.connect(slot)
        # A dedicated toolbar created via addToolBar() is automatically listed
        # in the toolbar right-click menu, so the user can show/hide it there.
        self.toolbar.addAction(action)
        self.iface.addPluginToMenu(MENU_NAME, action)
        self.actions.append(action)

    def unload(self):  # noqa: N802
        for action in self.actions:
            self.iface.removePluginMenu(MENU_NAME, action)
        self.actions = []
        if self.toolbar is not None:
            # deleteLater() removes the toolbar from the main window and frees it.
            self.toolbar.deleteLater()
            self.toolbar = None

    # -- Entry points ---------------------------------------------------------

    def run_save(self):
        self._run("save")

    def run_restore(self):
        self._run("restore")

    def _run(self, operation):
        layers = self._eligible_layers()
        if not layers:
            QMessageBox.information(
                self.iface.mainWindow(),
                MENU_NAME,
                "No loaded, visible and valid layers were found.",
            )
            return

        to_datasource = self._ask_destination(len(layers), operation)
        if to_datasource is None:  # user cancelled
            return

        if operation == "save":
            primary, local = self._save_to_datasource, self._save_local
        else:
            primary, local = self._load_from_datasource, self._load_local

        done, fellback, failed = [], [], []
        for layer in layers:
            status, err = self._apply_one(layer, to_datasource, primary, local)
            if status == "ok":
                done.append(layer.name())
            elif status == "fellback":
                fellback.append(layer.name())
            else:
                failed.append((layer.name(), err))

        if operation == "restore":
            try:
                self.iface.mapCanvas().refresh()
            except Exception:
                pass

        self._report(done, fellback, failed, to_datasource, operation)

    def _apply_one(self, layer, to_datasource, primary, local):
        """Apply one operation to one layer.

        Returns ``("ok"|"fellback"|"failed", error_message)``.
        """
        if to_datasource and self._supports_datasource(layer):
            ok, err = primary(layer)
            if ok:
                return "ok", ""
            # Datasource access failed — try not to leave the layer behind.
            ok2, err2 = local(layer)
            return ("fellback", "") if ok2 else ("failed", err or err2)
        if to_datasource:
            # Provider can't use its datasource for styles → use the local DB.
            ok2, err2 = local(layer)
            return ("fellback", "") if ok2 else ("failed", err2)
        ok, err = local(layer)
        return ("ok", "") if ok else ("failed", err)

    # -- Layer selection ------------------------------------------------------

    def _eligible_layers(self):
        """Loaded layers that are valid and ticked (visible) in the tree."""
        project = QgsProject.instance()
        root = project.layerTreeRoot()
        result = []
        for layer in project.mapLayers().values():
            if layer is None or not layer.isValid():
                continue
            node = root.findLayer(layer.id())
            if node is None:
                continue
            if not self._node_checked(node):
                continue
            result.append(layer)
        return result

    @staticmethod
    def _node_checked(node):
        # itemVisibilityChecked() is the modern accessor; isVisible() is the
        # older one. Support whichever the running QGIS exposes.
        if hasattr(node, "itemVisibilityChecked"):
            return node.itemVisibilityChecked()
        return node.isVisible()

    # -- Destination prompt ---------------------------------------------------

    def _ask_destination(self, count, operation):
        """Return True for datasource DB, False for local DB, None to cancel."""
        plural = "" if count == 1 else "s"
        if operation == "save":
            text = (
                "Save the current style as the default style for "
                "{n} visible, valid layer{s}.".format(n=count, s=plural)
            )
            informative = "Where should the default styles be stored?"
        else:
            text = (
                "Restore the saved default style for "
                "{n} visible, valid layer{s}.".format(n=count, s=plural)
            )
            informative = "Where should the default styles be read from?"

        box = QMessageBox(self.iface.mainWindow())
        box.setWindowTitle(MENU_NAME)
        box.setIcon(QMessageBox.Question)
        box.setText(text)
        box.setInformativeText(informative)
        ds_btn = box.addButton("Datasource Database", QMessageBox.AcceptRole)
        local_btn = box.addButton("Local Database", QMessageBox.AcceptRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.setDefaultButton(local_btn)
        box.exec()  # .exec() works on both PyQt5 and PyQt6

        clicked = box.clickedButton()
        if clicked is ds_btn:
            return True
        if clicked is local_btn:
            return False
        return None

    # -- Provider capability --------------------------------------------------

    def _supports_datasource(self, layer):
        try:
            prov = (layer.providerType() or "").lower()
        except Exception:
            return False
        if prov in _DB_PROVIDERS:
            return True
        if prov == "ogr":
            try:
                return ".gpkg" in (layer.source() or "").lower()
            except Exception:
                return False
        return False

    # -- Saving ---------------------------------------------------------------

    def _save_local(self, layer):
        """Save the current style as the default in the local QGIS DB / .qml.

        ``saveNamedStyle(styleURI())`` is exactly what ``saveDefaultStyle()``
        does internally, but with a signature that has been stable across
        QGIS 3 and 4. It returns ``(message, resultFlag)``.
        """
        try:
            res = layer.saveNamedStyle(layer.styleURI())
            msg, ok = self._unpack(res)
            return bool(ok), ("" if ok else msg)
        except Exception as exc:  # pragma: no cover - defensive
            return False, str(exc)

    def _save_to_datasource(self, layer):
        """Save the current style as default into the datasource's style table."""
        try:
            # Matches QGIS' own "Save as Default → Datasource": empty name and
            # description, useAsDefault=True, no .ui content.
            res = layer.saveStyleToDatabase("", "", True, "")
            return self._normalise_db_result(res)
        except Exception as exc:
            return False, str(exc)

    # -- Restoring ------------------------------------------------------------

    def _load_local(self, layer):
        """Re-apply the default style from the local QGIS DB / .qml sidecar."""
        try:
            res = layer.loadNamedStyle(layer.styleURI())
            msg, ok = self._unpack(res)
            if ok:
                self._refresh_layer(layer)
            return bool(ok), ("" if ok else (msg or "no local default style found"))
        except Exception as exc:
            return False, str(exc)

    def _load_from_datasource(self, layer):
        """Restore the default style, preferring the datasource's style table.

        Uses ``loadDefaultStyle()`` — the same loader QGIS' own "Restore
        Default" uses. For providers that support it the style is read from the
        datasource (``layer_styles`` table); otherwise it reads the local
        default. Going through QGIS' own loader means categorized, graduated and
        rule-based renderers are rebuilt exactly as in the GUI, instead of being
        hand-applied from a parsed QML document.
        """
        try:
            res = layer.loadDefaultStyle()
            msg, ok = self._unpack(res)
            if ok:
                self._refresh_layer(layer)
            return bool(ok), ("" if ok else (msg or "no default style found"))
        except Exception as exc:
            return False, str(exc)

    def _refresh_layer(self, layer):
        # emitStyleChanged() notifies the legend/other components that the
        # renderer was replaced; without it categorized/graduated legends can
        # be left showing stale or half-updated categories. triggerRepaint()
        # and refreshLayerSymbology() then redraw the canvas and legend.
        for call in (layer.emitStyleChanged, layer.triggerRepaint):
            try:
                call()
            except Exception:
                pass
        try:
            self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        except Exception:
            pass

    # -- Result normalisation -------------------------------------------------

    @staticmethod
    def _normalise_db_result(res):
        """Normalise the varying return shapes of saveStyleToDatabase().

        Across versions it returns ``None``, an error string, or a
        ``(message, ok)`` tuple.
        """
        if res is None:
            return True, ""
        if isinstance(res, str):
            return (res == ""), res
        if isinstance(res, (tuple, list)):
            msg, ok = SaveDefaultStyles._unpack(res)
            return bool(ok), ("" if ok else msg)
        return True, ""

    @staticmethod
    def _unpack(res):
        """Pull a (message, ok) pair out of a result regardless of shape.

        Handles a bare bool (older ``loadDefaultStyle`` overloads), a bare
        string, and ``(message, ok)`` tuples in either element order.
        """
        if isinstance(res, bool):
            return "", res
        if not isinstance(res, (tuple, list)):
            return "", True
        msg, ok = "", True
        for el in res:
            if isinstance(el, bool):
                ok = el
            elif isinstance(el, str):
                msg = el
        return msg, ok

    # -- Reporting ------------------------------------------------------------

    def _report(self, done, fellback, failed, to_datasource, operation):
        verb_past = "Saved" if operation == "save" else "Restored"
        dest = "datasource database" if to_datasource else "local database"
        headline = "{verb} default style for {n} layer{s}".format(
            verb=verb_past, n=len(done), s="" if len(done) == 1 else "s"
        )

        try:
            level = Qgis.Warning if failed else Qgis.Info
            self.iface.messageBar().pushMessage(
                MENU_NAME, "{} ({}).".format(headline, dest), level=level, duration=6
            )
        except Exception:
            pass

        # Only raise a modal dialog when there is something the user must know.
        if not fellback and not failed:
            return

        lines = ["{} ({}).".format(headline, dest), ""]
        if fellback:
            lines.append(
                "Used the local database instead ({} could not use the "
                "datasource):".format(len(fellback))
            )
            lines += ["  • " + n for n in fellback[:15]]
            if len(fellback) > 15:
                lines.append("  • … and {} more".format(len(fellback) - 15))
            lines.append("")
        if failed:
            lines.append("Failed ({}):".format(len(failed)))
            for n, err in failed[:15]:
                lines.append("  • {} — {}".format(n, err or "unknown error"))
            if len(failed) > 15:
                lines.append("  • … and {} more".format(len(failed) - 15))

        box = QMessageBox(self.iface.mainWindow())
        box.setWindowTitle(MENU_NAME)
        box.setIcon(QMessageBox.Warning if failed else QMessageBox.Information)
        box.setText("\n".join(lines))
        box.exec()
