# Profile: mips32r2 / 74Kc / DSP / o32 soft-float / little-endian
#
# Covers: Actions ATM7013 / GL5201 (knulli target atm7013, NeoGeo mini).
# Soft-float because the atm7013 Buildroot toolchain is (BR2_MIPS_SOFT_FLOAT=y);
# a hard-float board is a different ABI and needs its own -hf profile.

ARCH_CLASS mips32

TOOLCHAIN_NAME mips74kc
CROSS_PREFIX mipsel-buildroot-linux-gnu-
# -march=74kc implies DSP; an unaligned lwx SIGILLs on the 3.0.8 kernel
ISA_FLAGS -march=74kc -mtune=74kc -mabi=32 -msoft-float -mno-dsp
OPT_FLAGS -O2 -fno-math-errno -fomit-frame-pointer -fsigned-char -fdata-sections -ffunction-sections
C_ONLY_FLAGS -Wno-error=implicit-function-declaration -Wno-error=incompatible-pointer-types -Wno-error=int-conversion -Wno-error=implicit-int -Wno-error=return-mismatch

SYSROOT_BOARD atm7013
SYSROOT_BIN /opt/fdata/knulli/rework-knulli-linux/knulli-linux/output/atm7013/host/bin
CC mips74kc-gcc
CXX mips74kc-g++
CXX11 mips74kc-g++
CXX17 mips74kc-g++
AR mipsel-buildroot-linux-gnu-ar
RANLIB mipsel-buildroot-linux-gnu-ranlib
STRIP mipsel-buildroot-linux-gnu-strip

PLATFORM unix

# no GL in the sysroot yet (etna Mesa is built outside Buildroot)
CMAKE_EXTRA_ARGS -DCMAKE_TOOLCHAIN_FILE=${CMAKE_TOOLCHAIN} -DCMAKE_BUILD_TYPE=Release -DLIBRETRO=ON

PATCH_TAGS mips32 74kc buildroot

MAKEPORTABLE NO

# 128 MB RAM: 8/16-bit systems, arcade (fbneo) and the lighter 32-bit cores
CORESETS tier1 tier2 mips32-only
PATCH_SET mips32r2-74kc-sf

UNAME_M mips
