################################################################################
#
# mangohud
#
################################################################################

MANGOHUD_VERSION = v0.8.4
MANGOHUD_SITE =  $(call github,flightlessmango,MangoHud,$(MANGOHUD_VERSION))

MANGOHUD_DEPENDENCIES += host-libcurl host-python-mako host-glslang dbus
MANGOHUD_DEPENDENCIES += json-for-modern-cpp

ifeq ($(BR2_PACKAGE_LIBXKBCOMMON),y)
    MANGOHUD_DEPENDENCIES += libxkbcommon
endif

ifeq ($(BR2_PACKAGE_LIBDRM),y)
    MANGOHUD_DEPENDENCIES += libdrm
endif

ifeq ($(BR2_PACKAGE_XSERVER_XORG_SERVER),y)
    MANGOHUD_DEPENDENCIES += xserver_xorg-server
endif

MANGOHUD_CONF_OPTS = -Dwith_xnvctrl=disabled

ifeq ($(BR2_PACKAGE_BATOCERA_VULKAN),y)
    MANGOHUD_DEPENDENCIES += vulkan-headers
endif

ifeq ($(BR2_PACKAGE_XORG7),y)
    MANGOHUD_CONF_OPTS += -Dwith_x11=enabled
else
    MANGOHUD_CONF_OPTS += -Dwith_x11=disabled
endif

# Keyed on the wayland library, not BATOCERA_WAYLAND (which is about running a
# wayland compositor): mangohud 0.8.4's meson errors out unless x11 or wayland
# is enabled, and the fbdev boards have no xorg.
ifeq ($(BR2_PACKAGE_WAYLAND),y)
    MANGOHUD_DEPENDENCIES += wayland
    MANGOHUD_CONF_OPTS += -Dwith_wayland=enabled
else
    MANGOHUD_CONF_OPTS += -Dwith_wayland=disabled
endif

# wrap sources cached in the dl dir
define MANGOHUD_DWD_DEPENDENCIES
	mkdir -p $(@D)/subprojects/packagecache $(MANGOHUD_DL_DIR)
	for wrap_file in $(@D)/subprojects/*.wrap; do \
		[ -f "$$wrap_file" ] || continue; \
		if grep -q '\[wrap-file\]' "$$wrap_file"; then \
			SRC_URL=$$(sed -n 's/^source_url *= *//p' "$$wrap_file" | tr -d '\r'); \
			SRC_FILE=$$(sed -n 's/^source_filename *= *//p' "$$wrap_file" | tr -d '\r'); \
			if [ -n "$$SRC_URL" ] && [ -n "$$SRC_FILE" ]; then \
				[ -f "$(MANGOHUD_DL_DIR)/$$SRC_FILE" ] || { $(HOST_DIR)/bin/curl -fL -o "$(MANGOHUD_DL_DIR)/$$SRC_FILE.tmp" "$$SRC_URL" \
					&& mv "$(MANGOHUD_DL_DIR)/$$SRC_FILE.tmp" "$(MANGOHUD_DL_DIR)/$$SRC_FILE"; } || exit 1; \
				cp "$(MANGOHUD_DL_DIR)/$$SRC_FILE" $(@D)/subprojects/packagecache/; \
			fi; \
			PATCH_URL=$$(sed -n 's/^patch_url *= *//p' "$$wrap_file" | tr -d '\r'); \
			PATCH_FILE=$$(sed -n 's/^patch_filename *= *//p' "$$wrap_file" | tr -d '\r'); \
			if [ -n "$$PATCH_URL" ] && [ -n "$$PATCH_FILE" ]; then \
				[ -f "$(MANGOHUD_DL_DIR)/$$PATCH_FILE" ] || { $(HOST_DIR)/bin/curl -fL -o "$(MANGOHUD_DL_DIR)/$$PATCH_FILE.tmp" "$$PATCH_URL" \
					&& mv "$(MANGOHUD_DL_DIR)/$$PATCH_FILE.tmp" "$(MANGOHUD_DL_DIR)/$$PATCH_FILE"; } || exit 1; \
				cp "$(MANGOHUD_DL_DIR)/$$PATCH_FILE" $(@D)/subprojects/packagecache/; \
			fi; \
		fi; \
	done
endef
MANGOHUD_PRE_CONFIGURE_HOOKS += MANGOHUD_DWD_DEPENDENCIES

define MANGOHUD_POST_INSTALL_CLEAN
	rm -f $(TARGET_DIR)/usr/share/man/man1/mangohud.1
endef

MANGOHUD_POST_INSTALL_TARGET_HOOKS = MANGOHUD_POST_INSTALL_CLEAN

$(eval $(meson-package))
