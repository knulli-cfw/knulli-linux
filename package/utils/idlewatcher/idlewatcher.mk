################################################################################
#
# idlewatcher
#
################################################################################

IDLEWATCHER_VERSION = main
IDLEWATCHER_SITE = https://github.com/Mikhailzrick/knubat.components.git
IDLEWATCHER_SITE_METHOD = git
IDLEWATCHER_LICENSE = GPL-2.0

define IDLEWATCHER_BUILD_CMDS
	$(TARGET_CXX) \
		$(TARGET_CXXFLAGS) \
		-std=gnu++20 \
		-O3 \
		-pipe \
		-ffunction-sections \
		-fdata-sections \
		-Wall \
		-Wextra \
		-Wpedantic \
		$(@D)/IdleWatcher/idlewatcher.cpp \
		$(TARGET_LDFLAGS) \
		-Wl,--gc-sections \
		-o $(@D)/idlewatcher
endef

define IDLEWATCHER_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0755 \
		$(@D)/idlewatcher \
		$(TARGET_DIR)/usr/bin/idlewatcher
endef

$(eval $(generic-package))
