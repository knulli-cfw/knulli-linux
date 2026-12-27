#!/bin/bash
# Runs inside the build container. inner.sh <src> <build dir> <variant> <jobs> [targets...]
set -e
SRC=$1; B=$2; V=$3; J=$4; shift 4
CPU="-pipe -fsigned-char -mcpu=cortex-a53 -mtune=cortex-a53 -g0"
LFS="-D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64"
# Ubuntu's gcc switches these on by itself; Buildroot's does not
OFF="-mbranch-protection=none -fno-stack-clash-protection -U_FORTIFY_SOURCE"
# What the stock Buildroot package gets (compiler wrapper + TARGET_CFLAGS)
STOCK="-O2 -fPIE -fstack-protector-strong -D_FORTIFY_SOURCE=1"
STOCKLD="-pie -Wl,-z,relro -Wl,-z,now"
# No hardening, fixed load address
FAST="-fno-pie -fno-stack-protector -fno-plt -fno-semantic-interposition"
FASTLD="-no-pie -Wl,--version-script=/w/hide.map -Wl,-z,relro -Wl,-z,now -Wl,-O1 -Wl,--as-needed"
GC="-ffunction-sections -fdata-sections"; GCLD="-Wl,--gc-sections"
PU="-fprofile-use=${PROF:-/w/prof} -fprofile-partial-training -fprofile-correction -Wno-missing-profile -Wno-coverage-mismatch"
case $V in
stock) F="$STOCK"; L="$STOCKLD";;
o2s)   F="-O2 $FAST"; L="$FASTLD -static-libstdc++ -static-libgcc";;
o2)    F="-O2 $FAST"; L="$FASTLD";;
o2gc)  F="-O2 $FAST $GC"; L="$FASTLD $GCLD";;
o3)    F="-O3 $FAST"; L="$FASTLD";;
o2lto) F="-O2 $FAST $GC -flto=$J"; L="$FASTLD $GCLD -flto=$J -O2";;
o3lto) F="-O3 $FAST $GC -flto=$J"; L="$FASTLD $GCLD -flto=$J -O3";;
pgogen) F="-O2 $FAST $GC -fprofile-generate=${PROF:-/w/prof} -fprofile-update=prefer-atomic -Wno-missing-profile"; L="$FASTLD $GCLD -static-libstdc++ -static-libgcc -fprofile-generate=${PROF:-/w/prof}";;
pgouse) F="-O2 $FAST $GC $PU"; L="$FASTLD $GCLD -static-libstdc++ -static-libgcc $PU";;
pgolto) F="-O2 $FAST $GC $PU -flto=$J"; L="$FASTLD $GCLD -static-libstdc++ -static-libgcc $PU -flto=$J -O2";;
pgolto3) F="-O3 $FAST $GC $PU -flto=$J"; L="$FASTLD $GCLD -static-libstdc++ -static-libgcc $PU -flto=$J -O3";;
*) echo "unknown variant $V"; exit 1;;
esac
F="$F $EXTRA_CFLAGS"; L="$L $EXTRA_LDFLAGS"
cmake -S $SRC -B $B -G Ninja -DCMAKE_TOOLCHAIN_FILE=/w/toolchain.cmake -DCMAKE_INSTALL_PREFIX=/usr \
 -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DUSE_SYSTEM_FFMPEG=OFF -DUSE_FFMPEG=ON \
 -DUSING_FBDEV=ON -DUSE_DISCORD=OFF -DANDROID=OFF -DWIN32=OFF -DAPPLE=OFF -DUNITTEST=OFF -DSIMULATOR=OFF \
 -DUSING_QT_UI=OFF -DHEADLESS=ON -DMOBILE_DEVICE=OFF -DENABLE_CTEST=OFF \
 -DARM=ON -DARM64=ON -DUSING_GLES2=ON -DUSING_EGL=OFF \
 -DVULKAN=OFF -DARM_NO_VULKAN=ON -DUSING_X11_VULKAN=OFF -DUSE_WAYLAND_WSI=OFF \
 -DCMAKE_DISABLE_FIND_PACKAGE_Fontconfig=ON -DUSE_CCACHE=OFF \
 -DCMAKE_C_FLAGS="$LFS $CPU $OFF $F" -DCMAKE_CXX_FLAGS="$LFS $CPU $OFF $F" -DCMAKE_ASM_FLAGS="$CPU" \
 -DCMAKE_EXE_LINKER_FLAGS="$L" $EXTRA_CMAKE
ninja -C $B -j$J "$@"
