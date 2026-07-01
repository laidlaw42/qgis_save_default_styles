# -*- coding: utf-8 -*-
"""Save Default Styles — QGIS plugin entry point.

QGIS calls classFactory() with the iface object when the plugin loads.
"""


def classFactory(iface):  # noqa: N802 (QGIS-mandated name)
    from .save_default_styles import SaveDefaultStyles
    return SaveDefaultStyles(iface)
