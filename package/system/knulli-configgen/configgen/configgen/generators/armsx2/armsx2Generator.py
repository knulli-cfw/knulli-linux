from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Final

from ... import Command
from ...batoceraPaths import CACHE, CONFIGS, ROMS, mkdir_if_not_exists
from ...controller import generate_sdl_game_controller_config
from ...utils.configparser import CaseSensitiveConfigParser
from ..Generator import Generator

if TYPE_CHECKING:
    from ...controller import ControllerMapping
    from ...Emulator import Emulator
    from ...types import HotkeysContext

eslog = logging.getLogger(__name__)

_ARMSX2_BIN: Final = Path("/usr/armsx2/bin/armsx2-sdl")
# $XDG_CONFIG_HOME/ARMSX2, settings in inis/
_ARMSX2_CONFIG: Final = CONFIGS / "ARMSX2"

# PCSX2 SDL binding names, keyed by knulli input name
_PAD_BUTTONS: Final = {
    "up": "DPadUp", "down": "DPadDown", "left": "DPadLeft", "right": "DPadRight",
    "x": "FaceNorth", "a": "FaceEast", "b": "FaceSouth", "y": "FaceWest",
    "select": "Back", "start": "Start", "pageup": "LeftShoulder", "pagedown": "RightShoulder",
    "l3": "LeftStick", "r3": "RightStick",
}

# (ini key, option, default)
_GS_OPTIONS: Final = (
    ("AspectRatio", "armsx2_ratio", "Auto 4:3/3:2"),
    ("FMVAspectRatioSwitch", "armsx2_fmv_ratio", "Auto 4:3/3:2"),
    ("VsyncEnable", "armsx2_vsync", "false"),
    ("upscale_multiplier", "armsx2_resolution", "1"),
    ("fxaa", "armsx2_fxaa", "false"),
    ("TriFilter", "armsx2_trilinear_filtering", "-1"),
    ("MaxAnisotropy", "armsx2_anisotropic_filtering", "0"),
    ("dithering_ps2", "armsx2_dithering", "2"),
    ("texture_preloading", "armsx2_texture_loading", "2"),
    ("deinterlace_mode", "armsx2_deinterlacing", "0"),
    ("pcrtc_antiblur", "armsx2_blur", "true"),
    ("IntegerScaling", "armsx2_scaling", "false"),
    ("accurate_blending_unit", "armsx2_blending", "1"),
    ("filter", "armsx2_texture_filtering", "2"),
    ("linear_present_mode", "armsx2_bilinear_filtering", "1"),
    ("OsdPerformancePos", "armsx2_osd_performance_position", "0"),
)


class Armsx2Generator(Generator):

    def getHotkeysContext(self) -> HotkeysContext:
        return {
            "name": "armsx2",
            "keys": {}
        }

    def getInGameRatio(self, config, gameResolution, rom):
        ratio = config.get("armsx2_ratio")
        if ratio == "16:9" or (ratio == "Stretch" and gameResolution["width"] / float(gameResolution["height"]) > ((16.0 / 9.0) - 0.1)):
            return 16/9
        return 4/3

    def generate(self, system, rom, playersControllers, metadata, guns, wheels, gameResolution):
        configureINI(system, playersControllers)
        mkdir_if_not_exists(CACHE / "ps2")

        commandArray: list[str | Path] = [_ARMSX2_BIN]
        if rom != "config":
            commandArray.append(rom)

        return Command.Command(
            array=commandArray,
            env={
                "XDG_CONFIG_HOME": CONFIGS,
                "SDL_GAMECONTROLLERCONFIG": generate_sdl_game_controller_config(playersControllers),
                "SDL_JOYSTICK_HIDAPI": "0",
            }
        )


def _hotkeyButton(pad) -> str:
    hotkey = pad.inputs.get("hotkey")
    if hotkey is None:
        return "Guide"
    # a hotkey shared with another button is that button to SDL
    for name, sdl in _PAD_BUTTONS.items():
        other = pad.inputs.get(name)
        if other is not None and other.type == "button" and other.id == hotkey.id:
            return sdl
    return "Guide"


def configureINI(system: Emulator, controllers: ControllerMapping) -> None:
    configFileName = _ARMSX2_CONFIG / "inis" / "PCSX2.ini"
    mkdir_if_not_exists(configFileName.parent)

    ini = CaseSensitiveConfigParser(interpolation=None)
    if configFileName.is_file():
        ini.read(configFileName)

    def section(name: str) -> str:
        if not ini.has_section(name):
            ini.add_section(name)
        return name

    def opt(key: str, default: str) -> str:
        return str(system.config.get(key, default))

    section("UI")
    ini.set("UI", "SettingsVersion", "1")
    ini.set("UI", "ConfirmShutdown", "false")
    ini.set("UI", "StartPaused", "false")
    ini.set("UI", "PauseOnFocusLoss", "false")
    ini.set("UI", "StartFullscreen", "true")

    # relative to the config dir
    section("Folders")
    ini.remove_option("Folders", "SaveStates")
    ini.set("Folders", "Bios", "../../../bios/ps2")
    ini.set("Folders", "Snapshots", "../../../screenshots")
    ini.set("Folders", "Savestates", "../../../saves/ps2/armsx2/sstates")
    ini.set("Folders", "MemoryCards", "../../../saves/ps2/armsx2")
    ini.set("Folders", "Logs", "../../logs")
    ini.set("Folders", "Cheats", "../../../cheats/ps2")
    ini.set("Folders", "Cache", "../../cache/ps2")
    ini.set("Folders", "Textures", "textures")
    ini.set("Folders", "InputProfiles", "inputprofiles")

    section("EmuCore")
    ini.set("EmuCore", "EnableDiscordPresence", "false")
    ini.set("EmuCore", "EnableFastBoot", "false" if opt("armsx2_fastboot", "0") == "1" else "true")
    ini.set("EmuCore", "EnableCheats", opt("armsx2_cheats", "false"))
    ini.set("EmuCore", "EnableWideScreenPatches", opt("armsx2_EnableWideScreenPatches", "false"))
    ini.set("EmuCore", "EnableNoInterlacingPatches", opt("armsx2_interlacing_patches", "false"))
    ini.set("EmuCore", "TVShader", opt("armsx2_shaderset", "0"))
    ini.set("EmuCore", "AutoIncrementSlot", "true" if system.getOptBoolean("incrementalsavestates") else "false")
    ini.set("EmuCore", "SaveStateOnShutdown", "true" if system.getOptBoolean("autosave") else "false")

    section("Achievements")
    ini.set("Achievements", "Enabled", "false")

    section("EmuCore/GS")
    # Vulkan-only build: 14 Vulkan, 13 software
    ini.set("EmuCore/GS", "Renderer", "13" if opt("armsx2_gfxbackend", "14") == "13" else "14")
    for key, option, default in _GS_OPTIONS:
        ini.set("EmuCore/GS", key, opt(option, default))
    ini.set("EmuCore/GS", "hw_mipmap", "false" if opt("armsx2_mipmapping", "1") == "0" else "true")
    ini.set("EmuCore/GS", "LoadTextureReplacements", opt("armsx2_texture_replacements", "false"))
    ini.set("EmuCore/GS", "OsdMessagesPos",
            "0" if opt("armsx2_osd_messages", "true") == "false" else opt("armsx2_osd_messages_position", "2"))
    crop = "3" if system.getOptBoolean("armsx2_crop_overscan") else "0"
    for side in ("CropLeft", "CropTop", "CropRight", "CropBottom"):
        ini.set("EmuCore/GS", side, crop)

    section("EmuCore/Speedhacks")
    ini.set("EmuCore/Speedhacks", "vuThread", "true" if system.getOptBoolean("armsx2_vuthread") else "false")
    ini.set("EmuCore/Speedhacks", "EECycleRate", opt("armsx2_eecyclerate", "0"))

    # no keyboard input in the SDL frontend
    section("InputSources")
    ini.set("InputSources", "SDL", "true")
    ini.set("InputSources", "SDLControllerEnhancedMode", "false")

    section("Pad")
    ini.set("Pad", "MultitapPort1", "false")
    ini.set("Pad", "MultitapPort2", "false")
    for n in range(1, 9):
        ini.remove_section(f"Pad{n}")

    ini.remove_section("Hotkeys")
    section("Hotkeys")

    for nplayer, (_, pad) in enumerate(sorted(controllers.items()), start=1):
        if nplayer > 2:
            break
        p = f"Pad{nplayer}"
        sdl = f"SDL-{pad.index}"
        section(p)
        ini.set(p, "Type", "DualShock2")
        ini.set(p, "Deadzone", "0")
        ini.set(p, "AxisScale", "1.33")
        ini.set(p, "TriggerDeadzone", "0")
        ini.set(p, "TriggerScale", "1")
        ini.set(p, "LargeMotorScale", "1")
        ini.set(p, "SmallMotorScale", "1")
        ini.set(p, "ButtonDeadzone", "0")
        ini.set(p, "PressureModifier", "0.5")
        for ps2, name in (("Up", "DPadUp"), ("Right", "DPadRight"), ("Down", "DPadDown"), ("Left", "DPadLeft"),
                          ("Triangle", "FaceNorth"), ("Circle", "FaceEast"), ("Cross", "FaceSouth"),
                          ("Square", "FaceWest"), ("Select", "Back"), ("Start", "Start"),
                          ("L1", "LeftShoulder"), ("L2", "+LeftTrigger"), ("R1", "RightShoulder"),
                          ("R2", "+RightTrigger"), ("L3", "LeftStick"), ("R3", "RightStick"),
                          ("LUp", "-LeftY"), ("LRight", "+LeftX"), ("LDown", "+LeftY"), ("LLeft", "-LeftX"),
                          ("RUp", "-RightY"), ("RRight", "+RightX"), ("RDown", "+RightY"), ("RLeft", "-RightX"),
                          ("LargeMotor", "LargeMotor"), ("SmallMotor", "SmallMotor")):
            ini.set(p, ps2, f"{sdl}/{name}")

        if nplayer == 1:
            hk = f"{sdl}/{_hotkeyButton(pad)}"
            for action, button in (("OpenPauseMenu", "b"), ("SaveStateToSlot", "y"), ("LoadStateFromSlot", "x"),
                                   ("NextSaveStateSlot", "up"), ("PreviousSaveStateSlot", "down"),
                                   ("Screenshot", "pageup"), ("ToggleTurbo", "pagedown")):
                ini.set("Hotkeys", action, f"{hk} & {sdl}/{_PAD_BUTTONS[button]}")

    section("GameList")
    ini.set("GameList", "RecursivePaths", str(ROMS / "ps2"))

    with configFileName.open("w") as f:
        ini.write(f)
