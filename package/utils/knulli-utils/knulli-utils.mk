################################################################################
#
# KNULLI Utils
#
################################################################################
# Version.: Commits on March 3, 2026
KNULLI_UTILS_VERSION = 1
KNULLI_UTILS_SOURCE =
KNULLI_UTILS_LICENSE = GPLv2

KNULLI_UTILS_DEPENDENCIES = sdl2 sdl2_image sdl2_ttf sdl2_gfx zlib

ifeq ($(BR2_PACKAGE_BATOCERA_TARGET_H700),y)
KNULLI_UTILS_DEPENDENCIES += sdl sdl_image sdl_ttf sdl_gfx
endif

ifeq ($(BR2_PACKAGE_BATOCERA_TARGET_A133),y)
# knulli-installui: SDL1 + SDL_ttf only (the a133 target enables exactly
# BR2_PACKAGE_SDL + BR2_PACKAGE_SDL_TTF; no SDL_image/SDL_gfx needed)
KNULLI_UTILS_DEPENDENCIES += sdl sdl_ttf
endif

KNULLI_UTILS_CXXFLAGS = -fdata-sections -ffunction-sections -fPIC -flto -Wall -D_RG28XX_
KNULLI_UTILS_CXXFLAGS += -DTRIPLE_BUFFER=1 $(TARGET_CXXFLAGS)

# SDL2 flags for progressbar
KNULLI_UTILS_SDL2_LDFLAGS = -lSDL2 -lSDL2_image -lSDL2_ttf -lSDL2_gfx -lz -lpthread -lm
KNULLI_UTILS_SDL2_LDFLAGS += -Wl,--as-needed -Wl,--gc-sections -flto $(TARGET_LDFLAGS)

# SDL1 flags for charger
KNULLI_UTILS_SDL1_LDFLAGS = -lSDL -lSDL_image -lSDL_ttf -lSDL_gfx -lz -lpthread -lm
KNULLI_UTILS_SDL1_LDFLAGS += -Wl,--as-needed -Wl,--gc-sections -flto $(TARGET_LDFLAGS)

define KNULLI_UTILS_BUILD_CMDS
	$(TARGET_CXX) $(KNULLI_UTILS_CXXFLAGS) \
		$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/knulli-utils/progressbar.cpp \
		$(KNULLI_UTILS_SDL2_LDFLAGS) -o $(@D)/progressbar
	# Rockchip (rk3566) variant: renders straight to /dev/fb0 instead of via an
	# SDL window (KMSDRM does not scan out during early boot there).
	$(TARGET_CXX) $(KNULLI_UTILS_CXXFLAGS) \
		$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/knulli-utils/progressbar_rk.cpp \
		$(KNULLI_UTILS_SDL2_LDFLAGS) -o $(@D)/progressbar_rk
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_H700), \
		$(TARGET_CXX) $(KNULLI_UTILS_CXXFLAGS) \
			$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/knulli-utils/charger.cpp \
			$(KNULLI_UTILS_SDL1_LDFLAGS) -o $(@D)/charger)
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_H700), \
		$(TARGET_CXX) $(KNULLI_UTILS_CXXFLAGS) \
			$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/knulli-utils/devsel.cpp \
			$(KNULLI_UTILS_SDL1_LDFLAGS) -o $(@D)/knulli-devsel)
	# TrimUI Brick family (a133): internal-eMMC installer UI (S09/manual).
	# Flags mirror installui/build.sh: plain -O2, SDL1 + SDL_ttf only.
	# knulli-logo.h is a committed generated header (regenerate from
	# knulli-logo.bmp when the logo changes).
	#
	# BUILD-CACHE GOTCHA: buildroot caches this package (stamps under
	# output/.../build/knulli-utils).  Editing knulli-installui.cpp alone
	# does NOT trigger a rebuild — images silently ship the OLD binary
	# (hit 2026-12-16: an image carried a knulli-installui without
	# --update, so S09's update mode died with a usage error).  After
	# touching knulli-installui.cpp, run BEFORE building images:
	#   make knulli-utils-dirclean     (or: make knulli-utils-rebuild)
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_A133), \
		$(TARGET_CXX) -O2 -Wall -Wextra \
			$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/knulli-utils/knulli-installui.cpp \
			-lSDL -lSDL_ttf -o $(@D)/knulli-installui)
endef

define KNULLI_UTILS_INSTALL_TARGET_CMDS
	$(INSTALL) -m 0755 -D $(@D)/progressbar $(TARGET_DIR)/usr/bin/progressbar
	$(INSTALL) -m 0755 -D $(@D)/progressbar_rk $(TARGET_DIR)/usr/bin/progressbar_rk
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_H700), \
		$(INSTALL) -m 0755 -D $(@D)/charger $(TARGET_DIR)/usr/bin/charger)
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_H700), \
		$(INSTALL) -m 0755 -D $(@D)/knulli-devsel $(TARGET_DIR)/usr/bin/knulli-devsel)
	$(if $(BR2_PACKAGE_BATOCERA_TARGET_A133), \
		$(INSTALL) -m 0755 -D $(@D)/knulli-installui $(TARGET_DIR)/usr/bin/knulli-installui)
endef

$(eval $(generic-package))
