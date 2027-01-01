BR2_EXTERNAL_BATOCERA_PATH = $(BR2_EXTERNAL_KNULLI_PATH)

# Define packages that knulli overrides
KNULLI_OVERRIDE_PACKAGES = libretro-flycastvl es-background-musics retroarch-assets \
							retroarch libretro-parallel-n64 libretro-yabasanshiro \
							common-shaders glsl-shaders slang-shaders batocera-shaders \
							batocera-triggerhappy azahar zramswap syncthing \
							libretro-gpsp libretro-melonds-ds dolphin-emu vita3k gzdoom \
							rocknix-abl rocknix-joypad libretro-gearcoleco \
							cargo-c sdl3 wildmidi armsx2 \
							ppsspp flycast mangohud toolchain-optional-linaro-aarch64 \
							uboot-rk3326 rk915 \
							uboot-ps5000 uboot-ps7000 uboot-powkiddy-a13 \
							mali-mp400-gbm

# boot-package infra (rk3128 u-boot packages)
include $(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/pkg-boot.mk

# Knulli packages
include $(sort $(wildcard $(BR2_EXTERNAL_KNULLI_PATH)/package/audio/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/boot/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/controllers/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/cores/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/emulationstation/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/emulators/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/emulators/*/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/firmwares/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/gpu/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/kernels/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/libraries/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/modules/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/music/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/retroarch/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/retroarch/*/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/system/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/themes/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/toolchain/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/utils/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/package/weston-legacy/*/*.mk))

# batocera's local-python infra and the python-src packages knulli uses
# (python-batocera-common: hotkeygen, batocera-led-handheld)
include $(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/pkg-local-python.mk
include $(BR2_EXTERNAL_KNULLI_PATH)/batocera/python-src/python-batocera-common/python-batocera-common.mk

# Include batocera packages but exclude conflicting ones
include $(sort $(filter-out $(addprefix %/,$(addsuffix .mk,$(KNULLI_OVERRIDE_PACKAGES))), \
$(wildcard $(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/*/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/*/*/*/*.mk \
$(BR2_EXTERNAL_KNULLI_PATH)/batocera/package/batocera/*/*/*/*/*.mk )))

# gcc rebuilt in a populated tree "fixes" package headers too; keep a clean build's
define KNULLI_GCC_DROP_FIXED_HEADERS
	find $(HOST_DIR)/lib/gcc/$(GNU_TARGET_NAME)/$(GCC_VERSION)/include-fixed -mindepth 1 \
		! -name README ! -name pthread.h -delete
endef
HOST_GCC_FINAL_POST_INSTALL_HOOKS += KNULLI_GCC_DROP_FIXED_HEADERS

# shared host store (scripts/knulli-host-share.py): toolchain at the tuple baseline, wrapper per board
-include $(BASE_DIR)/.knulli-host
ifneq ($(KNULLI_HOST_KEY),)
ifneq ($(KNULLI_HOST_GCC_ARCH),)
$(eval KNULLI_HOST_GCC_CONF_OPTS = $(value HOST_GCC_COMMON_CONF_OPTS))
HOST_GCC_COMMON_CONF_OPTS = $(filter-out --with-cpu=%,$(KNULLI_HOST_GCC_CONF_OPTS)) --with-arch=$(KNULLI_HOST_GCC_ARCH)
endif

# baseline cpu flags in the wrapper; packages in configs/knulli-cpu-tune.list get the board's
KNULLI_CPU_FLAGS = $(filter -mcpu=% -mtune=% -march=%,$(call qstrip,$(BR2_TARGET_OPTIMIZATION)))
ifneq ($(KNULLI_HOST_CPU_BASE),)
$(eval KNULLI_WRAPPER_OPTS = $(value TOOLCHAIN_WRAPPER_OPTS))
TOOLCHAIN_WRAPPER_OPTS = $(filter-out $(KNULLI_CPU_FLAGS),$(KNULLI_WRAPPER_OPTS)) $(KNULLI_HOST_CPU_BASE)
# meson cross files and ffmpeg --cpu name the cpu too
KNULLI_GCC_TARGET_CPU := $(GCC_TARGET_CPU)
GCC_TARGET_CPU := $(patsubst -mcpu=%,%,$(filter -mcpu=%,$(KNULLI_HOST_CPU_BASE)))
KNULLI_CPU_TUNE := $(shell sed 's/\#.*//' $(BR2_EXTERNAL_KNULLI_PATH)/configs/knulli-cpu-tune.list) \
	linux $(filter uboot%,$(PACKAGES))
# a private SHELL: an exported private variable leaks into prerequisites (make 4.3)
$(foreach p,$(KNULLI_CPU_TUNE),$(foreach s,CONFIGURE BUILD INSTALL_STAGING INSTALL_TARGET INSTALL_IMAGES, \
	$(if $($(call UPPERCASE,$(p))_TARGET_$(s)),$(eval $($(call UPPERCASE,$(p))_TARGET_$(s)): \
		private SHELL := /usr/bin/env KNULLI_TUNE=1 $(SHELL)) \
	$(eval $($(call UPPERCASE,$(p))_TARGET_$(s)): private GCC_TARGET_CPU := $(KNULLI_GCC_TARGET_CPU)))))
endif

# tar what each target package's install steps add, before finalize and post-build touch it (target store)
define knulli_snap
	$(Q)[ $(1) = after ] || touch $($(PKG)_DIR)/.knulli-snap.v4; \
	for d in target:$(TARGET_DIR) sysroot:$(STAGING_DIR) images:$(BINARIES_DIR); do \
		n=$${d%%:*}; p=$${d#*:}; f=$($(PKG)_DIR)/.knulli-snap-$$n; \
		if [ $(1) = after ] && [ ! -f $$f.before ]; then continue; fi; \
		if [ -d $$p ]; then (cd $$p && LC_ALL=C find . -mindepth 1 \( -type f -o -type l \) \
			-printf 'f%T@:%i:%#m:%s,%p\n' -o -type d -printf 'd,%p\n') | LC_ALL=C sort > $$f.$(1); \
		else : > $$f.$(1); fi; \
		if [ $(1) = after ]; then LC_ALL=C comm -13 $$f.before $$f.after | sed 's/^[^,]*,//' > $$f.list; \
			mkdir -p $$p; tar -C $$p --no-recursion --transform "s,^\./,$$n/,S" -cf $($(PKG)_DIR)/.knulli-inst-$$n.tar -T $$f.list; \
			rm -f $$f.after; [ -z "$(2)" ] || rm -f $$f.before; fi; \
	done
endef
# install steps run staging, target, images (pkg-generic.mk); the last one drops the snapshots
knulli_last_step = $(lastword $(if $(filter YES,$($(PKG)_INSTALL_STAGING)),install-staging) \
	$(if $(filter YES,$($(PKG)_INSTALL_TARGET)),install-target) $(if $(filter YES,$($(PKG)_INSTALL_IMAGES)),install-image))
define knulli_step_snap
	$(if $(filter target,$($(PKG)_TYPE)),$(if $(filter start-configure,$(1)-$(2)),$(call knulli_snap,before))$(if $(filter end-install-staging end-install-target end-install-image,$(1)-$(2)),$(call knulli_snap,after,$(filter $(2),$(knulli_last_step)))))
endef
GLOBAL_INSTRUMENTATION_HOOKS += knulli_step_snap

.PHONY: knulli-host-wrapper
knulli-host-wrapper: PKG = HOST_GCC_FINAL
knulli-host-wrapper:
	patch -s -o $(BUILD_DIR)/knulli-toolchain-wrapper.c toolchain/toolchain-wrapper.c \
		$(BR2_EXTERNAL_KNULLI_PATH)/board/toolchain-wrapper-tune.patch
	$(HOSTCC_NOCCACHE) $(HOST_CFLAGS) $(TOOLCHAIN_WRAPPER_ARGS) \
		-DKNULLI_TUNE_CFLAGS='$(foreach f,$(KNULLI_CPU_FLAGS),"$(f)"$(comma))' \
		-s -Wl,--hash-style=$(TOOLCHAIN_WRAPPER_HASH_STYLE) \
		$(BUILD_DIR)/knulli-toolchain-wrapper.c -o $(BASE_DIR)/toolchain-wrapper
	$(INSTALL) -D -m 0755 $(BASE_DIR)/toolchain-wrapper $(HOST_DIR)/bin/toolchain-wrapper

$(GLIBC_TARGET_CONFIGURE): | knulli-host-wrapper
endif
