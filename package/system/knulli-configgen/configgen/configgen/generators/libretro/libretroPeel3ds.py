from __future__ import annotations

from typing import TYPE_CHECKING, Final

from ...utils.dualPanel import isDualPanelBoard

if TYPE_CHECKING:
    from ...Emulator import Emulator

# Compile shaders on two threads instead of freezing the game
_THREADED_SHADERS: Final = {
    'AZAHAR_GL_RENDER_THREAD': '1',
    'AZAHAR_GL_ASYNC_SHADERS': '3',
    'AZAHAR_GL_ASYNC_WORKERS': '2',
    'PEEL_GL_DIRECT_FS_UNIFORMS': '1',
    'PEEL_GL_SHADER_AHEAD': '1',
    'AZAHAR_GL_PROGRAM_CAP': '160',
    'AZAHAR_GL_PROGRAM_MEM_MB': '170',
}

# Switches of Peel's own launcher (run-peel), by ES option. They were tuned on
# Panfrost, so each group is off until picked. Left out on purpose:
# PEEL_GL_COMPOSE_NODRAIN (needs Peel's Mesa) and PEEL_GL_GENERAL_FS (needs
# AZAHAR_GL_ASYNC_SHADERS=2).
_SWITCH_GROUPS: Final = {
    # Less work on the CPU: page tracking, small draws, repeated state
    'peel3ds_fast_cpu': {
        'AZAHAR_CRO_BATCH_INVALIDATE': '1',
        'AZAHAR_GL_INVALIDATE_MEMO': '1',
        'AZAHAR_GPU_FIRST_LOOK': '2',
        'AZAHAR_GPU_FORGET_AFTER': '8',
        'AZAHAR_GPU_LOOK_EVERY': '4',
        'AZAHAR_VIDEO_CLOCK_GOVERNOR': '1',
        'PEEL_GL_APPLY_LEAN': '1',
        'PEEL_GL_FBH_INVALIDATE_SKIP': '1',
        'PEEL_GL_FLUSH_FAST_NEG': '1',
        'PEEL_GL_INDEX_ONE_PASS': '1',
        'PEEL_GL_SMALL_DRAWS': '6',
        'PEEL_PICA_GS_FASTEMIT': '1',
        'PEEL_PICA_SW_VERTEX_MEMO': '1',
        'PEEL_PICA_VS_WORKERS': '1',
        'PEEL_WORK_RULES_DORMANT': '1',
    },
    # How vertices reach the GPU
    'peel3ds_fast_buffers': {
        'PEEL_GL_RING_FENCE_SKIP': '1',
        'PEEL_GL_STREAM_RING': '1',
        'PEEL_GL_VERTEX_BINDING': '1',
        'PEEL_GL_VERTEX_CACHE': '1',
        'PEEL_GL_VERTEX_CACHE_MB': '4',
    },
    # Shorter shaders; these fill a new shader cache
    'peel3ds_fast_shaders': {
        'AZAHAR_GL_HOST_DEPTH': '1',
        'AZAHAR_VS_BOOL_SPECIALIZATION': '1',
        'PEEL_GL_FS_CONFIG_HOIST': '1',
        'PEEL_GL_VS_DIRECT_UNIFORMS': '1',
        'PEEL_GL_VS_STRAIGHT_JUMPS': '1',
    },
    # Fewer GPU passes and copies, and when images are shown
    'peel3ds_fast_render': {
        'AZAHAR_GL_COPY_TILES': '1',
        'AZAHAR_GL_RT_LATE_PRESENT': '1',
        'AZAHAR_GL_WRITE_WAIT': '1',
        'PEEL_GL_KEEP_ATTACHMENTS': '1',
        'PEEL_GL_RENDER_PACE': 'auto',
    },
    # Every other top-screen image is left out while the game runs behind
    'peel3ds_frameskip': {
        'PEEL_FS_KEEP_FILLS': '1',
        'PEEL_GL_FRAMESKIP': '1',
    },
}


def getPeel3dsEnvironment(system: Emulator) -> dict[str, str]:
    env = dict(_THREADED_SHADERS) if isDualPanelBoard() else {}
    for option, switches in _SWITCH_GROUPS.items():
        if system.getOptBoolean(option):
            env.update(switches)
    return env


def getPeel3dsAccurateMul(system: Emulator) -> str:
    """citra_shaders_accurate_mul: costs speed, few games need it."""
    if system.isOptSet('peel3ds_accurate_mul'):
        return 'enabled' if system.getOptBoolean('peel3ds_accurate_mul') else 'disabled'
    return 'disabled' if isDualPanelBoard() else 'enabled'
