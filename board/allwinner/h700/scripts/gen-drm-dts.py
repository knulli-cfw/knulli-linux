#!/usr/bin/env python3
# AW_DRM dts per board from the lcd0 node of its disp2 dts, and the
# first-boot select-drm with one named timing per knulli,panel-<name> node:
#   gen-drm-dts.py <dts dir>   writes sun50i-h700-anbernic-<board>-drm.dts
import glob
import os
import re
import sys

FIELDS = ("lcd_x", "lcd_y", "lcd_dclk_freq", "lcd_ht", "lcd_hbp", "lcd_hspw",
          "lcd_vt", "lcd_vbp", "lcd_vspw", "lcd_frm", "lcd_hv_clk_phase",
          "lcd_hv_sync_polarity")


def lcd(body):
	v = {}
	for f in FIELDS:
		r = re.search(r"\b%s = <(0x[0-9a-f]+|\d+)>;" % f, body)
		if not r:
			raise SystemExit("no %s" % f)
		v[f] = int(r.group(1), 0)
	v["init"] = re.findall(r'"([^"]+)"', re.search(r"lcd_panel_init = ([^;]*);", body).group(1))
	r = re.search(r"lcd_id_gpio = <&pio (\S+) (\S+) ", body)
	v["id"] = (int(r.group(1), 0), int(r.group(2), 0)) if r else None
	return v


def timing(name, label, v, hv):
	pol = v["lcd_hv_sync_polarity"]
	out = """
		%s: %s {
			clock-frequency = <%d>;
			hactive = <%d>;
			vactive = <%d>;
			hfront-porch = <%d>;
			hback-porch = <%d>;
			hsync-len = <%d>;
			vfront-porch = <%d>;
			vback-porch = <%d>;
			vsync-len = <%d>;
			hsync-active = <%d>;
			vsync-active = <%d>;
""" % (label, name, v["lcd_dclk_freq"] * 1000000, v["lcd_x"], v["lcd_y"],
		v["lcd_ht"] - v["lcd_x"] - v["lcd_hbp"], v["lcd_hbp"] - v["lcd_hspw"],
		v["lcd_hspw"], v["lcd_vt"] - v["lcd_y"] - v["lcd_vbp"],
		v["lcd_vbp"] - v["lcd_vspw"], v["lcd_vspw"], (pol >> 1) & 1, pol & 1)
	if hv:
		out += """			hv-clk-phase = <%d>;
			hv-sync-polarity = <%d>;
			lcd-frm = <%d>;
""" % (v["lcd_hv_clk_phase"], pol, v["lcd_frm"])
	return out + "\t\t};\n"


def head(board, src, v):
	return """// SPDX-License-Identifier: (GPL-2.0+ OR MIT)
/* %s on AW_DRM (gen-drm-dts.py) */
#include "sun50i-h700-anbernic-%s.dts"
#include "sun50i-h700-anbernic-drm.dtsi"

&rgb0 {
	/* disp2 lcd_hv_clk_phase / lcd_hv_sync_polarity / lcd_frm */
	hv-clk-phase = <%d>;
	hv-sync-polarity = <%d>;
	lcd-frm = <%d>;
};
""" % (board, src, v["lcd_hv_clk_phase"], v["lcd_hv_sync_polarity"], v["lcd_frm"])


def board_dts(board, text):
	v = lcd(re.search(r"^&lcd0 \{(.*?)^\};", text, re.M | re.S).group(1))
	label = board.replace("-", "_") + "_timing"
	out = head(board, board, v)
	out += "\n&panel_rgb {\n\tanbernic,panel-init = %s;\n" % ", ".join('"%s"' % n for n in v["init"])
	if v["id"]:
		out += "\tanbernic,id-gpios = <&pio %d %d GPIO_ACTIVE_HIGH>;\n" % v["id"]
	out += "\n\tdisplay-timings {\n\t\tnative-mode = <&%s>;\n" % label
	out += timing("timing0", label, v, False) + "\t};\n};\n"
	if not re.search(r"hdmi_mode_check = <0x01>;", text):
		out += """
/* no hdmi on this board */
&dtv0 {
	status = "disabled";
};

&hdmi {
	status = "disabled";
};
"""
	return out


def select_dts(text):
	panels = re.findall(r'compatible = "knulli,panel-([^"]+)";(.*?)\n\t\};', text, re.S)
	first = lcd(panels[0][1])
	out = head("select", "select", first)
	out += '\n/* first boot: knulli-devsel switches these at runtime (anbernic_panel) */\n'
	out += '&panel_rgb {\n\tanbernic,panel-init = "%s";\n' % panels[0][0]
	out += "\n\tdisplay-timings {\n\t\tnative-mode = <&%s>;\n" % panels[0][0].replace("-", "_")
	for name, body in panels:
		out += timing(name, name.replace("-", "_"), lcd(body), True)
	return out + "\t};\n};\n"


def main():
	d = sys.argv[1]
	for path in sorted(glob.glob(os.path.join(d, "sun50i-h700-anbernic-*.dts"))):
		board = os.path.basename(path)[len("sun50i-h700-anbernic-"):-4]
		if board.endswith("-drm"):
			continue
		with open(path) as f:
			text = f.read()
		out = select_dts(text) if board == "select" else board_dts(board, text)
		with open(os.path.join(d, "sun50i-h700-anbernic-%s-drm.dts" % board), "w") as f:
			f.write(out)
		print(board)


if __name__ == "__main__":
	main()
