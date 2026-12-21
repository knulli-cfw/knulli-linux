################################################################################
#
# knulli-rumble
#
################################################################################

KNULLI_RUMBLE_VERSION = 1.0
KNULLI_RUMBLE_SITE = $(KNULLI_RUMBLE_PKGDIR)
KNULLI_RUMBLE_SITE_METHOD = local
KNULLI_RUMBLE_LICENSE = GPL-2.0

define KNULLI_RUMBLE_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(TARGET_CC) \
		$(TARGET_CFLAGS) \
		-std=gnu11 \
		-O3 \
		-pipe \
		-ffunction-sections \
		-fdata-sections \
		-Wall \
		-Wextra \
		-Wpedantic \
		$(@D)/knulli-rumble.c \
		$(TARGET_LDFLAGS) \
		-Wl,--gc-sections \
		-o $(@D)/knulli-rumble
endef

define KNULLI_RUMBLE_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 \
		$(@D)/knulli-rumble \
		$(TARGET_DIR)/usr/bin/knulli-rumble
endef

$(eval $(generic-package))
