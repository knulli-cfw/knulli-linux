from __future__ import annotations

from pathlib import Path
from typing import Final

from ...batoceraPaths import CONF_INIT, CONFIGS, USERDATA

PPSSPP_CONFIG_DIR: Final = CONFIGS / 'ppsspp'
PPSSPP_PSP_SYSTEM_DIR: Final = PPSSPP_CONFIG_DIR / 'PSP' / 'SYSTEM'
# NoGGy's faster build. It stays on the card, as system changes are kept in memory.
PPSSPP_NOGGY: Final = USERDATA / 'system' / 'noggy' / 'emulators' / 'PPSSPP'
# A newer PPSSPP to try out, with its own data files next to it.
PPSSPP_NEWEST: Final = PPSSPP_NOGGY.parent / 'ppsspp-newest' / 'PPSSPP'
# Present when the system's own PPSSPP was built with our patches.
PPSSPP_NOGGY_BUILTIN: Final = Path('/usr/share/ppsspp/noggy')
PPSSPP_CONFIG_INIT: Final = CONF_INIT / 'ppsspp' / 'PSP' / 'SYSTEM'
