################################################################################
#
# es-theme-noggy-xp
#
################################################################################

ES_THEME_NOGGY_XP_VERSION = 1.0
ES_THEME_NOGGY_XP_SOURCE =
ES_THEME_NOGGY_XP_LICENSE = Bitstream Vera (fonts)

ES_THEME_NOGGY_XP_DIR_SRC = \
	$(BR2_EXTERNAL_KNULLI_PATH)/package/themes/es-theme-noggy-xp/theme
ES_THEME_NOGGY_XP_DIR_TARGET = \
	$(TARGET_DIR)/usr/share/emulationstation/themes/es-theme-noggy-xp

define ES_THEME_NOGGY_XP_INSTALL_TARGET_CMDS
	mkdir -p $(ES_THEME_NOGGY_XP_DIR_TARGET)
	cp -r $(ES_THEME_NOGGY_XP_DIR_SRC)/* $(ES_THEME_NOGGY_XP_DIR_TARGET)/
endef

$(eval $(generic-package))
