################################################################################
#
# armsx2
#
################################################################################

# v2.9.5
ARMSX2_VERSION = 378e6bce00345886eb3f42851f8d8c8e7c29a99f
ARMSX2_SITE = $(call github,ARMSX2,ARMSX2,$(ARMSX2_VERSION))
ARMSX2_LICENSE = GPL-3.0+
ARMSX2_LICENSE_FILES = COPYING.GPLv3
ARMSX2_SUPPORTS_IN_SOURCE_BUILD = NO

ARMSX2_DEPENDENCIES += host-clang dbus fontconfig freetype jpeg libcurl libpcap libpng
ARMSX2_DEPENDENCIES += lz4 plutosvg sdl3 shaderc vulkan-headers vulkan-loader
ARMSX2_DEPENDENCIES += webp zlib zstd

# upstream only builds with clang; v8.0 baseline for the shared drop (sm6115 has no LSE)
# arm64 code assumes the ABI's unsigned char; overrides the clang wrapper's -fsigned-char
ARMSX2_CFLAGS = $(filter-out -mcpu=% -mtune=% -march=%,$(TARGET_CFLAGS)) -march=armv8-a -moutline-atomics -funsigned-char
ARMSX2_CXXFLAGS = $(filter-out -mcpu=% -mtune=% -march=%,$(TARGET_CXXFLAGS)) -march=armv8-a -moutline-atomics -funsigned-char

ARMSX2_CONF_OPTS += -DCMAKE_C_COMPILER=$(HOST_DIR)/bin/clang
ARMSX2_CONF_OPTS += -DCMAKE_CXX_COMPILER=$(HOST_DIR)/bin/clang++
ARMSX2_CONF_OPTS += -DCMAKE_C_FLAGS="$(ARMSX2_CFLAGS)"
ARMSX2_CONF_OPTS += -DCMAKE_CXX_FLAGS="$(ARMSX2_CXXFLAGS)"
# the clang wrapper runs clang++.br_real, which links in C mode
ARMSX2_CONF_OPTS += -DCMAKE_CXX_STANDARD_LIBRARIES="-lstdc++ -lm"
ARMSX2_CONF_OPTS += -DCMAKE_BUILD_TYPE=Release
ARMSX2_CONF_OPTS += -DCMAKE_DISABLE_PRECOMPILE_HEADERS=ON
ARMSX2_CONF_OPTS += -DBUILD_SHARED_LIBS=OFF
ARMSX2_CONF_OPTS += -DARMSX2_VERSION=2.9.5
ARMSX2_CONF_OPTS += -DENABLE_QT_UI=OFF
ARMSX2_CONF_OPTS += -DENABLE_SDL_FRONTEND=ON
ARMSX2_CONF_OPTS += -DENABLE_LIBRETRO=OFF
ARMSX2_CONF_OPTS += -DENABLE_TESTS=OFF
ARMSX2_CONF_OPTS += -DENABLE_RECOMPILER_TEST_HOOKS=OFF
ARMSX2_CONF_OPTS += -DENABLE_SETCAP=OFF
ARMSX2_CONF_OPTS += -DUSE_BACKTRACE=OFF
ARMSX2_CONF_OPTS += -DUSE_VULKAN=ON
ARMSX2_CONF_OPTS += -DUSE_OPENGL=OFF
ARMSX2_CONF_OPTS += -DX11_API=OFF
ARMSX2_CONF_OPTS += -DDISABLE_ADVANCE_SIMD=ON
ARMSX2_CONF_OPTS += -DHOST_PAGE_SIZE=4096
ARMSX2_CONF_OPTS += -DHOST_CACHE_LINE_SIZE=64

ifeq ($(BR2_PACKAGE_BATOCERA_WAYLAND),y)
ARMSX2_DEPENDENCIES += ecm wayland
ARMSX2_CONF_OPTS += -DWAYLAND_API=ON
else
ARMSX2_CONF_OPTS += -DWAYLAND_API=OFF
endif

ifeq ($(BR2_PACKAGE_HAS_UDEV),y)
ARMSX2_DEPENDENCIES += udev
endif

define ARMSX2_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 $(@D)/buildroot-build/bin/armsx2-sdl \
		$(TARGET_DIR)/usr/armsx2/bin/armsx2-sdl
	cp -pr $(@D)/buildroot-build/bin/resources $(TARGET_DIR)/usr/armsx2/bin/
	$(INSTALL) -D -m 0644 $(BR2_EXTERNAL_KNULLI_PATH)/package/emulators/aethersx2/patches.zip \
		$(TARGET_DIR)/usr/armsx2/bin/resources/patches.zip
	$(INSTALL) -D -m 0644 $(ARMSX2_PKGDIR)/ps2.armsx2.keys \
		$(TARGET_DIR)/usr/share/evmapy/ps2.armsx2.keys
endef

$(eval $(cmake-package))
