################################################################################
#
# mali-kbase-g25-sunxi
#
################################################################################

# same tree and download as the rk3326 kernel
MALI_KBASE_G25_SUNXI_VERSION = 1629d4d841456f20b8b4736e9815d4539b0dd0ae
MALI_KBASE_G25_SUNXI_SITE = https://github.com/knulli-cfw/linux-6.1.y-rockchip.git
MALI_KBASE_G25_SUNXI_SITE_METHOD = git
MALI_KBASE_G25_SUNXI_SOURCE = linux-$(MALI_KBASE_G25_SUNXI_VERSION)-git4.tar.gz
MALI_KBASE_G25_SUNXI_DL_SUBDIR = linux
MALI_KBASE_G25_SUNXI_LICENSE = GPL-2.0
MALI_KBASE_G25_SUNXI_DEPENDENCIES = linux

MALI_KBASE_G25_SUNXI_FILES = \
	drivers/gpu/arm/bifrost \
	drivers/base/arm \
	include/uapi/gpu/arm/bifrost \
	include/linux/memory_group_manager.h \
	include/linux/priority_control_manager.h \
	include/linux/protected_memory_allocator.h \
	include/linux/protected_mode_switcher.h \
	include/linux/mali_arbiter_interface.h \
	include/linux/mali_hw_access.h \
	include/linux/version_compat_defs.h

define MALI_KBASE_G25_SUNXI_EXTRACT_CMDS
	$(ZCAT) $(MALI_KBASE_G25_SUNXI_DL_DIR)/$(MALI_KBASE_G25_SUNXI_SOURCE) | \
		$(TAR) --strip-components=1 -C $(@D) $(TAR_OPTIONS) - --wildcards \
		$(addprefix */,$(MALI_KBASE_G25_SUNXI_FILES))
endef

MALI_KBASE_G25_SUNXI_KDIR = $(@D)/drivers/gpu/arm/bifrost

# devfreq is Rockchip-patched; fixed max OPP instead
MALI_KBASE_G25_SUNXI_MAKE_OPTS = \
	KDIR=$(LINUX_DIR) M=$(MALI_KBASE_G25_SUNXI_KDIR) \
	CONFIG_MALI_PLATFORM_NAME=sunxi \
	CONFIG_MALI_BIFROST_DEVFREQ=n \
	CONFIG_MALI_TRACE_POWER_GPU_WORK_PERIOD=n \
	CONFIG_MALI_BIFROST_GATOR_SUPPORT=n

define MALI_KBASE_G25_SUNXI_BUILD_CMDS
	$(LINUX_MAKE_ENV) $(MAKE) -C $(MALI_KBASE_G25_SUNXI_KDIR) \
		$(LINUX_MAKE_FLAGS) $(MALI_KBASE_G25_SUNXI_MAKE_OPTS)
endef

# rcS insmods this path
define MALI_KBASE_G25_SUNXI_INSTALL_TARGET_CMDS
	$(INSTALL) -D -m 0644 $(MALI_KBASE_G25_SUNXI_KDIR)/bifrost_kbase.ko \
		$(TARGET_DIR)/lib/modules/mali_kbase.ko
	$(TARGET_CROSS)strip --strip-debug $(TARGET_DIR)/lib/modules/mali_kbase.ko
endef

$(eval $(generic-package))
