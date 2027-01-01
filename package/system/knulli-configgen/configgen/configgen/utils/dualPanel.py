from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from ..Emulator import Emulator

DUAL_PANEL_BIN: Final = '/usr/bin/knulli-dual-panel'

# Boards with one panel above the other
_BOARDS: Final = ('rg-ds', 'rg-ds-plus')

# Core option (and value) that stacks the two screens, one half per panel
_STACKED_LAYOUT: Final = {
    'azahar': ('citra_layout_option', 'default'),
    'peel3ds': ('citra_layout_option', 'default'),
    'desmume': ('desmume_screens_layout', 'top/bottom'),
    'melonds': ('melonds_screen_layout', 'Top/Bottom'),
    'melondsds': ('melonds_screen_layout1', 'top-bottom'),
}

# Core option (and value) for the touchscreen, unless one was picked in ES
TOUCH_OPTION: Final = {
    'desmume': ('desmume_pointer_type', 'touch'),
    'melonds': ('melonds_touch_mode', 'Touch'),
}

def isDualPanelBoard() -> bool:
    try:
        return Path('/boot/boot/knulli.board').read_text().strip() in _BOARDS
    except OSError:
        return False

def getStackedLayout(system: Emulator) -> tuple[str, str] | None:
    """The core option to set when RetroArch is to span both panels, else None."""
    layout = _STACKED_LAYOUT.get(system.config['core'])
    if layout is None or not isDualPanelBoard():
        return None
    if system.isOptSet('dual_panel') and not system.getOptBoolean('dual_panel'):
        return None
    # a layout picked in ES that is not the stacked one stays on one panel
    picked = {'desmume': 'screens_layout', 'melonds': 'melonds_screen_layout'}.get(system.config['core'])
    if picked and system.isOptSet(picked) and system.config[picked] != layout[1]:
        return None
    return layout
