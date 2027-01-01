################################################################################
#
# flycast
#
################################################################################

FLYCAST_VERSION = v2.7
FLYCAST_SITE = https://github.com/flyinghead/flycast.git
FLYCAST_SITE_METHOD=git
FLYCAST_GIT_SUBMODULES=YES
FLYCAST_LICENSE = GPLv2
FLYCAST_DEPENDENCIES = boost sdl2 libpng libzip libcurl libao libminiupnpc elfutils libevdev
FLYCAST_EMULATOR_INFO = flycast.emulator.yml

FLYCAST_SUPPORTS_IN_SOURCE_BUILD = NO

FLYCAST_CONF_OPTS += -DCMAKE_BUILD_TYPE=Release
FLYCAST_CONF_OPTS += -DBUILD_SHARED_LIBS=OFF
FLYCAST_CONF_OPTS += -DLIBRETRO=OFF
FLYCAST_CONF_OPTS += -DUSE_HOST_SDL=ON
FLYCAST_CONF_OPTS += -DUSE_DX9=OFF
FLYCAST_CONF_OPTS += -DUSE_DX11=OFF

# Get version details
FLYCAST_GIT_TAG = $(shell $(BR2_GIT) -C $(FLYCAST_DL_DIR)/git describe --tags --always | tr -d '\n')
FLYCAST_GIT_HASH = $(shell $(BR2_GIT) -C $(FLYCAST_DL_DIR)/git rev-parse --short HEAD | tr -d '\n')
FLYCAST_CONF_OPTS += -DGIT_VERSION=$(FLYCAST_GIT_TAG)
FLYCAST_CONF_OPTS += -DGIT_HASH=$(FLYCAST_GIT_HASH)

ifeq ($(BR2_PACKAGE_BATOCERA_TARGET_X86_64_ANY),y)
    FLYCAST_CONF_OPTS += -DUSE_OPENGL=ON
else ifeq ($(BR2_PACKAGE_BATOCERA_GLES3),y)
    FLYCAST_CONF_OPTS += -DUSE_GLES=ON -DUSE_GLES2=OFF -DUSE_OPENGL=ON
else ifeq ($(BR2_PACKAGE_BATOCERA_GLES2),y)
    FLYCAST_CONF_OPTS += -DUSE_GLES2=ON -DUSE_GLES=OFF -DUSE_OPENGL=ON
endif

ifeq ($(BR2_PACKAGE_BATOCERA_VULKAN),y)
    FLYCAST_CONF_OPTS += -DUSE_VULKAN=ON
else
    FLYCAST_CONF_OPTS += -DUSE_VULKAN=OFF
endif

# RPI: use the legacy Broadcom GLES libraries
ifeq ($(BR2_PACKAGE_BATOCERA_RPI_VCORE),y)
    FLYCAST_CONF_OPTS += -DUSE_VIDEOCORE=ON
endif

ifeq ($(BR2_PACKAGE_HAS_LIBMALI),y)
    FLYCAST_DEPENDENCIES += libmali
endif

ifeq ($(BR2_aarch64),y)
    # clang with a profile recorded in games on the RK3326, and ThinLTO
    FLYCAST_DEPENDENCIES += host-clang host-lld
    FLYCAST_CONF_OPTS += -DCMAKE_C_COMPILER=$(HOST_DIR)/bin/clang
    FLYCAST_CONF_OPTS += -DCMAKE_CXX_COMPILER=$(HOST_DIR)/bin/clang++
    FLYCAST_CONF_OPTS += -DCMAKE_AR=$(HOST_DIR)/bin/llvm-ar
    FLYCAST_CONF_OPTS += -DCMAKE_RANLIB=$(HOST_DIR)/bin/llvm-ranlib
    # the clang wrapper links in C mode; lld keeps the order, so libmali goes after SDL2
    FLYCAST_CONF_OPTS += -DCMAKE_CXX_STANDARD_LIBRARIES="$(if $(BR2_PACKAGE_HAS_LIBMALI),-lmali) -lstdc++ -lm"
    FLYCAST_CONF_OPTS += -DCMAKE_EXE_LINKER_FLAGS="--ld-path=$(HOST_DIR)/bin/ld.lld -Wl,--gc-sections -Wl,--as-needed"
    # clang's OpenMP library is not on the target
    FLYCAST_CONF_OPTS += -DUSE_OPENMP=OFF
    # the bundled crash reporter does not configure with ThinLTO
    FLYCAST_CONF_OPTS += -DUSE_BREAKPAD=OFF
    # clang has no big.LITTLE cpu names
    FLYCAST_TARGET_CFLAGS = $(filter-out -mcpu=% -mtune=% -march=%,$(TARGET_CFLAGS)) -O3 -fno-strict-aliasing
    ifeq ($(BR2_cortex_a55),y)
        FLYCAST_TARGET_CFLAGS += -mcpu=cortex-a55
    else ifeq ($(BR2_PACKAGE_BATOCERA_TARGET_SMGEN),y)
        FLYCAST_TARGET_CFLAGS += -march=armv8.2-a
    else
        FLYCAST_TARGET_CFLAGS += -march=armv8-a -mtune=cortex-a53
    endif
    FLYCAST_PROFILE_CFLAGS = -flto=thin -fprofile-use=$(@D)/flycast.profdata \
        -mllvm -static-func-full-module-prefix=false -Wno-backend-plugin \
        -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date
    FLYCAST_CONF_OPTS += -DCMAKE_C_FLAGS="$(FLYCAST_TARGET_CFLAGS) $(FLYCAST_PROFILE_CFLAGS)"
    FLYCAST_CONF_OPTS += -DCMAKE_CXX_FLAGS="$(FLYCAST_TARGET_CFLAGS) $(FLYCAST_PROFILE_CFLAGS)"
    FLYCAST_CONF_OPTS += -DCMAKE_ASM_FLAGS="$(FLYCAST_TARGET_CFLAGS)"
    FLYCAST_POST_PATCH_HOOKS += FLYCAST_APPLY_AARCH64_PATCHES
    FLYCAST_PRE_CONFIGURE_HOOKS += FLYCAST_EXTRACT_PROFILE
else ifeq ($(BR2_PACKAGE_HAS_LIBMALI),y)
    FLYCAST_CONF_OPTS += -DUSE_MALI=ON
endif

define FLYCAST_APPLY_AARCH64_PATCHES
	$(APPLY_PATCHES) $(@D) $(FLYCAST_PKGDIR) \*.patch-aarch64
endef

define FLYCAST_EXTRACT_PROFILE
	$(call suitable-extractor,flycast.profdata.xz) $(FLYCAST_PKGDIR)/flycast.profdata.xz > $(@D)/flycast.profdata
endef

define FLYCAST_INSTALL_TARGET_CMDS
	$(INSTALL) -D $(@D)/buildroot-build/flycast $(TARGET_DIR)/usr/bin/flycast
endef

$(eval $(cmake-package))
$(eval $(emulator-info-package))
