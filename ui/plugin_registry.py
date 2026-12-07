"""
Plugin Registry - Central cross-reference for hardware plugins, right panels,
and software suite plugins.

Connects all three layers by a common field_id key so any component can find
its counterparts:

    Hardware plugin  <-->  Right Panel  <-->  Software Suite plugin
          (instrument)      (field UI)      (analysis suite)

Usage:
    # From a hardware plugin:
    field_id = app.plugin_registry.get_field_for_plugin("electrochemistry_unified_suite")
    panel_class = app.plugin_registry.get_right_panel_for_field(field_id)
    software = app.plugin_registry.get_software_for_field(field_id)

    # From a right panel:
    hardware = app.plugin_registry.get_hardware_for_field("electrochem")
    software = app.plugin_registry.get_software_for_field("electrochem")

    # From a software plugin:
    hardware = app.plugin_registry.get_hardware_for_field("electrochem")
    panel_class = app.plugin_registry.get_right_panel_for_field("electrochem")
"""

from typing import Dict, List, Optional, Type, Any, Callable
from pathlib import Path
import importlib.util


class PluginRegistry:
    """
    Central registry connecting hardware plugins, right panels, and software
    suite plugins by a common field_id.

    Structure:
        _registry[field_id] = {
            'info':           {'name': str, 'icon': str, 'display_name': str},
            'hardware':       {plugin_id: {'info': PLUGIN_INFO, 'instance': obj}},
            'right_panel':    panel_class (subclass of FieldPanelBase),
            'software':       {plugin_id: {'info': PLUGIN_INFO, 'instance': obj}},
        }
    """

    # Reverse mapping: human-readable field name -> field_id
    # Built from _FIELD_DETECTION display names and hardware/software field values
    _NAME_TO_FIELD_ID: Dict[str, str] = {
        "Geochemistry":              "geochemistry",
        "Geochronology":             "geochronology",
        "Petrology":                 "petrology",
        "Structural Geology":        "structural",
        "Geophysics":                "geophysics",
        "GIS & Spatial":             "spatial",
        "Archaeology":               "archaeology",
        "Zooarchaeology":            "zooarch",
        "Spectroscopy":              "spectroscopy",
        "Chromatography":            "chromatography",
        "Electrochemistry":          "electrochem",
        "Materials Science":         "materials",
        "Solution Chemistry":        "solution",
        "Molecular Biology":         "molecular",
        "Meteorology":               "meteorology",
        "Physics & Measurement":     "physics",
    }

    # Full display name -> field_id (from hardware/software PLUGIN_INFO field values)
    _DISPLAY_TO_FIELD_ID: Dict[str, str] = {
        "Geology & Geochemistry":                "geochemistry",
        "Geochronology & Dating":                "geochronology",
        "Petrology & Mineralogy":                "petrology",
        "Structural Geology":                    "structural",
        "Geophysics":                            "geophysics",
        "GIS & Spatial Science":                 "spatial",
        "Archaeology & Archaeometry":            "archaeology",
        "Zooarchaeology":                        "zooarchaeology",
        "Spectroscopy":                          "spectroscopy",
        "Chromatography & Analytical Chemistry": "chromatography",
        "Electrochemistry":                      "electrochemistry",
        "Materials Science":                     "materials",
        "Solution Chemistry":                    "solution",
        "Molecular Biology & Clinical Diagnostics": "molecular",
        "Meteorology & Environmental Science":   "meteorology",
        "Physics & Test/Measurement":            "physics",
        "Thermal Analysis":                      "materials",
        "Thermal Analysis & Calorimetry":        "materials",
        "Clinical Diagnostics & Molecular Biology": "molecular",
        "General":                               None,
    }

    # Alias map: short field_id (from _FIELD_DETECTION keys) -> canonical field_id (matching PANEL_ID)
    _FIELD_ID_ALIASES: Dict[str, str] = {
        "zooarch":      "zooarchaeology",
        "electrochem":  "electrochemistry",
    }

    def __init__(self, app):
        self.app = app
        # field_id -> registry entry
        self._registry: Dict[str, dict] = {}
        # plugin_id (any type) -> field_id (always canonical)
        self._plugin_to_field: Dict[str, str] = {}

        # Initialize with all known field_ids from _FIELD_DETECTION
        self._init_fields()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _normalize_field_id(self, field_id: Optional[str]) -> Optional[str]:
        """Normalize a field_id to its canonical form (matching PANEL_ID values)."""
        if field_id is None:
            return None
        return self._FIELD_ID_ALIASES.get(field_id, field_id)

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def _init_fields(self):
        """Pre-register all known field_ids from FieldPanelBase / _FIELD_DETECTION."""
        # Import here to avoid circular imports
        from .right_panel import RightPanel

        for field_id, (display_name, icon, _fragments) in RightPanel._FIELD_DETECTION.items():
            # Normalize to canonical field_id (matching PANEL_ID values)
            canonical = self._normalize_field_id(field_id)
            self._registry[canonical] = {
                'info': {
                    'name': display_name,
                    'icon': icon,
                    'display_name': display_name,
                    'field_id': canonical,
                },
                'hardware': {},
                'right_panel': None,
                'software': {},
            }

    def _field_id_from_name(self, field_name: str) -> Optional[str]:
        """Convert a human-readable field name (from PLUGIN_INFO) to a field_id."""
        if not field_name:
            return None
        # Try exact match first
        if field_name in self._DISPLAY_TO_FIELD_ID:
            return self._DISPLAY_TO_FIELD_ID[field_name]
        # Try reverse mapping from _NAME_TO_FIELD_ID
        if field_name in self._NAME_TO_FIELD_ID:
            return self._NAME_TO_FIELD_ID[field_name]
        # Try case-insensitive contains match
        field_lower = field_name.lower()
        for name, fid in self._DISPLAY_TO_FIELD_ID.items():
            if fid is not None and name.lower() in field_lower:
                return fid
            if fid is not None and field_lower in name.lower():
                return fid
        return None

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_field(self, field_id: str, display_name: str, icon: str = "📦"):
        """Register a field_id if not already present."""
        field_id = self._normalize_field_id(field_id)
        if field_id not in self._registry:
            self._registry[field_id] = {
                'info': {
                    'name': display_name,
                    'icon': icon,
                    'display_name': display_name,
                    'field_id': field_id,
                },
                'hardware': {},
                'right_panel': None,
                'software': {},
            }

    def register_hardware(self, plugin_id: str, field_id: str, info: dict, instance: Any = None):
        """Register a hardware plugin under its field_id."""
        field_id = self._normalize_field_id(field_id)
        self.register_field(field_id, info.get('name', field_id), info.get('icon', '🔌'))
        self._registry[field_id]['hardware'][plugin_id] = {
            'info': info,
            'instance': instance,
        }
        self._plugin_to_field[plugin_id] = field_id

    def register_right_panel(self, field_id: str, panel_class: Type[Any]):
        """Register a right panel class under its field_id."""
        field_id = self._normalize_field_id(field_id)
        self.register_field(field_id, panel_class.PANEL_NAME, panel_class.PANEL_ICON)
        self._registry[field_id]['right_panel'] = panel_class

    def register_software(self, plugin_id: str, field_id: str, info: dict, instance: Any = None):
        """Register a software suite plugin under its field_id."""
        field_id = self._normalize_field_id(field_id)
        self.register_field(field_id, info.get('name', field_id), info.get('icon', '🔧'))
        self._registry[field_id]['software'][plugin_id] = {
            'info': info,
            'instance': instance,
        }
        self._plugin_to_field[plugin_id] = field_id

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    def get_field_for_plugin(self, plugin_id: str) -> Optional[str]:
        """Given any plugin_id, return its field_id."""
        return self._plugin_to_field.get(plugin_id)

    def get_field_info(self, field_id: str) -> Optional[dict]:
        """Return the info dict for a field_id."""
        field_id = self._normalize_field_id(field_id)
        entry = self._registry.get(field_id)
        return entry['info'] if entry else None

    def get_all_fields(self) -> List[str]:
        """Return all registered field_ids."""
        return list(self._registry.keys())

    def get_hardware_for_field(self, field_id: str) -> List[dict]:
        """Return list of hardware plugin entries for a field."""
        field_id = self._normalize_field_id(field_id)
        entry = self._registry.get(field_id)
        if not entry:
            return []
        return list(entry['hardware'].values())

    def get_software_for_field(self, field_id: str) -> List[dict]:
        """Return list of software plugin entries for a field."""
        field_id = self._normalize_field_id(field_id)
        entry = self._registry.get(field_id)
        if not entry:
            return []
        return list(entry['software'].values())

    def get_right_panel_for_field(self, field_id: str) -> Optional[Type[Any]]:
        """Return the right panel class for a field, or None."""
        field_id = self._normalize_field_id(field_id)
        entry = self._registry.get(field_id)
        if not entry:
            return None
        return entry['right_panel']

    def get_all_for_field(self, field_id: str) -> Optional[dict]:
        """Return the complete registry entry for a field."""
        field_id = self._normalize_field_id(field_id)
        return self._registry.get(field_id)

    def get_field_id_from_plugin_info(self, field_name: str) -> Optional[str]:
        """Convert a PLUGIN_INFO 'field' value to a field_id (canonical)."""
        field_id = self._field_id_from_name(field_name)
        if field_id:
            field_id = self._normalize_field_id(field_id)
        return field_id

    # ------------------------------------------------------------------
    # Auto-population from loaded plugins
    # ------------------------------------------------------------------

    def register_hardware_plugin(self, plugin_id: str, info: dict, instance: Any = None):
        """Register a hardware plugin using its PLUGIN_INFO 'field' value."""
        field_name = info.get('field', '')
        field_id = self._field_id_from_name(field_name)
        if field_id:
            self.register_hardware(plugin_id, field_id, info, instance)
        else:
            # Try the plugin_id directly via _HARDWARE_PLUGIN_MAP
            from .right_panel import RightPanel
            hw_map = RightPanel._HARDWARE_PLUGIN_MAP
            if plugin_id in hw_map:
                field_id = hw_map[plugin_id]
                self.register_hardware(plugin_id, field_id, info, instance)

    def register_software_plugin(self, plugin_id: str, info: dict, instance: Any = None):
        """Register a software plugin using its PLUGIN_INFO 'field' value."""
        field_name = info.get('field', '')
        field_id = self._field_id_from_name(field_name)
        if field_id:
            self.register_software(plugin_id, field_id, info, instance)

    def register_right_panel_class(self, field_id: str, panel_class: Type[Any]):
        """Register a right panel class by its PANEL_ID."""
        self.register_right_panel(field_id, panel_class)

    # ------------------------------------------------------------------
    # Convenience: auto-load right panel for a hardware plugin
    # ------------------------------------------------------------------

    def activate_hardware(self, plugin_id: str) -> Optional[Type[Any]]:
        """
        Called when a hardware plugin is activated. Returns the right panel
        class for its field (if any), so the app can auto-switch panels.
        """
        field_id = self.get_field_for_plugin(plugin_id)
        if field_id:
            return self.get_right_panel_for_field(field_id)
        return None
