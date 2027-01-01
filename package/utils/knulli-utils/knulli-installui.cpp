/*
 * knulli-installui: guided internal-install front-end for the TrimUI Brick.
 *
 * Same stack and idioms as knulli-devsel (package/utils/knulli-utils):
 * SDL1 + SDL_ttf straight to the framebuffer, raw evdev on the joypad node
 * (no keyboard remapping layer), A = BTN_EAST, B = BTN_SOUTH, d-pad via
 * HAT0X/Y.  1024x768 landscape on both Brick and Brick Pro; the geometry is
 * read from /dev/fb0 so a panel change needs no rebuild.
 *
 * Flow (per the installer spec):
 *   1. confirm screen: INSTALL / CANCEL, Up/Down (or Left/Right) to choose,
 *      A to confirm, B to cancel.  Cancel exits -- in the auto-install
 *      scenario (launched from rcS before ES) exit 0 means "continue SD card
 *      boot"; on demand it just returns to the shell.  A cancel is a
 *      persistent decision: when the install staging dir exists, the UI
 *      writes /boot/install/declined so the rcS trigger (S09) neither
 *      prompts nor installs on later boots.  Reset: delete that file.
 *      (Dry runs never write the flag — simulation writes nothing.)
 *   2. double gate: a warning window that requires START to begin, so a stray
 *      A (or a late A from the previous screen) can never start the erase.
 *      B goes back.  Keys in the first 300 ms are swallowed (button bounce).
 *   3. install: runs install-internal.sh and shows the phase it is on, a
 *      progress bar and the latest log line (progressbar.cpp lineage).
 *   4. done / error screen.
 *
 * Modes:
 *   knulli-installui --probe            list input devices, dump key events
 *                                       (verify the button codes on-device)
 *   knulli-installui --dry-run          full UI flow, simulated phases,
 *                                       performs NO actions (prototype mode)
 *   knulli-installui                    real run: after the gate, run
 *                                       install-internal.sh --yes --keep-running
 *                                       and track its output.  The installer
 *                                       is self-contained: it copies the
 *                                       running card's /boot contents onto a
 *                                       freshly partitioned eMMC (no image
 *                                       file involved any more).
 *   --auto                              for the rcS auto-install scenario:
 *                                       identical behaviour for now; cancel
 *                                       exits 0 so boot continues.
 *   knulli-installui --update ARCHIVE   update mode (launched by S09 on an
 *                                       eMMC-booted system when the card
 *                                       carries a *_boot.tar.gz under its
 *                                       updates/ directory — or one at the
 *                                       card root, which the scan moves into
 *                                       updates/ first):
 *                                       confirm screen (UPDATE / CANCEL, no
 *                                       START gate — an update erases
 *                                       nothing; the screen warns that
 *                                       CANCEL deletes the update file),
 *                                       then knulli-upgrade --file ARCHIVE
 *                                       with the same "== / @ / [PASS] /
 *                                       [FAIL]" line protocol as the
 *                                       installer.  The update file is a
 *                                       transfer artifact and is consumed
 *                                       either way: CANCEL removes it
 *                                       ( knulli-upgrade --remove), a
 *                                       successful or no-op update removes
 *                                       it too ( knulli-upgrade consumes it
 *                                       on rc 0/3).  No persistent flag
 *                                       (unlike the install decline).
 *   knulli-installui --update-internal  card-booted: replace the system of an
 *                                       existing internal install with the
 *                                       card's (installer --update); games,
 *                                       saves and settings stay.  Cancel
 *                                       writes /boot/install/declined-update.
 *   --upgrader PATH                     override the knulli-upgrade binary
 *                                       used by --update (testing hook).
 *
 * Exit codes: 0 declined/cancelled (auto: continue boot), 1 error,
 *             2 install finished (completion screen handled the reboot).
 *             --update: 0 cancelled or already up to date, 1 error,
 *             2 update finished (completion screen handled the reboot).
 *
 * Maintenance mode: --wait-pad SECS polls (no SDL/fb) for an input device
 * with an A button and exits 0/1 on appear/timeout — S09 uses it to wait
 * for trimui_inputd's uinput device before launching the UI from rcS.
 */
#include <SDL/SDL.h>
#include <SDL/SDL_ttf.h>
#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/reboot.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <algorithm>
#include <string>
#include <vector>
#include "knulli-logo.h"

/* fixed header title on every screen (user spec 2026-12-15): two lines,
 * left-aligned right of the logo, the paragraph spanning the logo height.
 * TITLE2 names operation + target: "Internal Flash Install" (install mode);
 * update mode replaces it with "Internal Flash Update" / "SDCARD Update"
 * depending on the boot disk (user spec 2026-12-16: the update screen must
 * list its target — internal flash vs SD card). */
static const char *TITLE1 = "KNULLI";
static const char *TITLE2 = "Internal Flash Install";

/* ---- button codes: VERIFIED on the real TrimUI Brick (2026-12-15, --probe
 * capture + knulli's es_input.cfg + user confirmation):
 *   A = BTN_EAST 0x131 (confirm),  B = BTN_SOUTH 0x130 (cancel)
 *   X = BTN_NORTH 0x133,           Y = BTN_WEST  0x134
 *   START = BTN_START 0x13b (the gate key),  SELECT = 0x13a
 *   d-pad = ABS_HAT0X/Y (K_UP/K_DOWN/K_LEFT/K_RIGHT)
 * Same mapping knulli's ES uses for the "TRIMUI Brick Controller" node. */
#define BTN_PAD_A BTN_EAST
#define BTN_PAD_B BTN_SOUTH
#define BTN_GATE  BTN_START

enum { K_UP = 1000, K_DOWN, K_LEFT, K_RIGHT };

static long now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000L + t.tv_nsec / 1000000;
}

/* ------------------------------------------------------------- evdev input */

static std::vector<int> open_inputs(void)
{
	std::vector<int> fds;
	DIR *d = opendir("/dev/input");
	struct dirent *e;
	while (d && (e = readdir(d))) {
		if (strncmp(e->d_name, "event", 5))
			continue;
		std::string p = std::string("/dev/input/") + e->d_name;
		int fd = open(p.c_str(), O_RDWR | O_NONBLOCK);
		if (fd < 0)
			fd = open(p.c_str(), O_RDONLY | O_NONBLOCK);
		if (fd < 0)
			continue;
		unsigned long keys[KEY_MAX / 8 / sizeof(long) + 1] = {0};
		ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys);
		/* anything with an A button */
		if (keys[BTN_PAD_A / (8 * sizeof(long))] & (1UL << (BTN_PAD_A % (8 * sizeof(long)))))
			fds.push_back(fd);
		else
			close(fd);
	}
	if (d)
		closedir(d);
	return fds;
}

/* next key press: a button code, K_* for the d-pad, 0 on timeout.
 * KEY_ENTER/KEY_ESC are accepted as A/B so the flow is testable from a
 * keyboard too (adb shell, ssh into the device console). */
static int wait_key(const std::vector<int> &fds, int timeout_ms)
{
	std::vector<pollfd> pf;
	for (int fd : fds)
		pf.push_back({fd, POLLIN, 0});
	long end = now_ms() + timeout_ms;
	for (;;) {
		int left = timeout_ms < 0 ? -1 : (int)(end - now_ms());
		if (timeout_ms >= 0 && left <= 0)
			return 0;
		int n = poll(pf.data(), pf.size(), left);
		if (n == 0)
			return 0;
		if (n < 0)
			continue;
		for (auto &p : pf) {
			if (!(p.revents & POLLIN))
				continue;
			struct input_event ev;
			while (read(p.fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
				if (ev.type == EV_ABS && ev.code == ABS_HAT0Y && ev.value)
					return ev.value < 0 ? K_UP : K_DOWN;
				if (ev.type == EV_ABS && ev.code == ABS_HAT0X && ev.value)
					return ev.value < 0 ? K_LEFT : K_RIGHT;
				if (ev.type == EV_KEY && ev.value == 1) {
					if (ev.code == KEY_UP) return K_UP;
					if (ev.code == KEY_DOWN) return K_DOWN;
					if (ev.code == KEY_LEFT) return K_LEFT;
					if (ev.code == KEY_RIGHT) return K_RIGHT;
					if (ev.code == BTN_PAD_A || ev.code == KEY_ENTER) return BTN_PAD_A;
					if (ev.code == BTN_PAD_B || ev.code == KEY_ESC) return BTN_PAD_B;
					return ev.code;
				}
			}
		}
	}
}

/* visible-glyph row range of a TTF surface (alpha > thr), in surface
 * coordinates.  Used to centre the two title lines by their VISIBLE
 * extent -- the TTF boxes carry ascent/descent padding that would leave
 * the paragraph short of the logo edges. */
static void surf_alpha_rows(SDL_Surface *s, int thr, int *first, int *last)
{
	int bpp = s->format->BytesPerPixel;
	*first = *last = -1;
	for (int y = 0; y < s->h; y++) {
		bool hit = false;
		for (int x = 0; x < s->w; x++) {
			const Uint8 *p = (const Uint8 *)s->pixels + (size_t)y * s->pitch + (size_t)x * bpp;
			Uint32 px = 0;
			if (bpp == 1)
				px = *p;
			else if (bpp == 2)
				px = *(const Uint16 *)p;
			else if (bpp == 4)
				px = *(const Uint32 *)p;
			else
				continue;
			Uint8 r, g, b, a;
			SDL_GetRGBA(px, s->format, &r, &g, &b, &a);
			if (a > (Uint8)thr) {
				hit = true;
				break;
			}
		}
		if (hit) {
			if (*first < 0)
				*first = y;
			*last = y;
		}
	}
}

/* --------------------------------------------------------------- the UI */

struct Ui {
	SDL_Surface *screen = NULL;
	TTF_Font *font = NULL, *big = NULL, *small = NULL, *hdr = NULL;
	SDL_Surface *logo = NULL;
	int w = 1024, h = 768;
	int hdr_h = 192; /* header band: logo+title group, lowered off the top
			  * edge (group centred inside the band) */
	/* visible-glyph metrics of the two title lines (alpha bbox), filled
	 * at init: header() centres the VISIBLE paragraph on the logo's
	 * vertical extent, not the TTF boxes (whose padding would leave the
	 * text short of the logo edges) */
	bool title_metrics_ok = false;
	int title_h1 = 0, title_h2 = 0, title_vt = 0, title_vb = 0;
	int title_tw = 0; /* wider title line's pixel width (group centring) */

	bool init(void)
	{
		/* geometry from the live framebuffer (devsel does the same) */
		int fb = open("/dev/fb0", O_RDONLY);
		struct fb_var_screeninfo vinfo = {};
		if (fb >= 0) {
			ioctl(fb, FBIOGET_VSCREENINFO, &vinfo);
			close(fb);
		}
		if (vinfo.xres && vinfo.yres && vinfo.xres > vinfo.yres) {
			w = vinfo.xres;
			h = vinfo.yres;
		}
		if (SDL_Init(SDL_INIT_VIDEO) < 0) {
			fprintf(stderr, "SDL init failed: %s\n", SDL_GetError());
			return false;
		}
		if (TTF_Init() < 0) {
			fprintf(stderr, "TTF init failed: %s\n", TTF_GetError());
			return false;
		}
		SDL_ShowCursor(SDL_DISABLE);
		screen = SDL_SetVideoMode(w, h, 32, SDL_SWSURFACE);
		if (!screen) {
			fprintf(stderr, "SDL video failed: %s\n", SDL_GetError());
			return false;
		}
		w = screen->w;
		h = screen->h;
		/* font fallback chain: devsel's dejavu first, then what the
		 * rootfs is guaranteed to carry (pygame's bundled freesans) */
		const char *regular[] = {
			"/usr/share/fonts/dejavu/DejaVuSans.ttf",
			"/usr/lib/python3.14/site-packages/pygame/freesansbold.ttf",
			NULL
		};
		const char *bold[] = {
			"/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
			"/usr/lib/python3.14/site-packages/pygame/freesansbold.ttf",
			NULL
		};
		for (int i = 0; regular[i] && !font; i++)
			font = TTF_OpenFont(regular[i], h >= 640 ? 30 : 22);
		for (int i = 0; bold[i] && !big; i++)
			big = TTF_OpenFont(bold[i], h >= 640 ? 40 : 28);
		for (int i = 0; regular[i] && !small; i++)
			small = TTF_OpenFont(regular[i], h >= 640 ? 24 : 18);
		if (!small)
			small = font;
		/* embedded KNULLI bug mark (24-bit BMP, flattened on the bg
		 * colour -- no alpha handling needed at blit time).  Loaded
		 * BEFORE the header font pick: the title sits to the logo's
		 * right, so its width budget depends on whether the logo
		 * made it. */
		SDL_RWops *rw = SDL_RWFromConstMem((void *)knulli_logo_bmp,
						   (int)knulli_logo_bmp_len);
		if (rw) {
			logo = SDL_LoadBMP_RW(rw, 0);
			SDL_FreeRW(rw);
		}
		/* header title font: the largest size whose longer line fits the
		 * width budget AND whose two lines roughly fill the logo height
		 * (44 pt is the user-approved size 2026-12-15; the visible
		 * paragraph is centred on the logo at draw time regardless) */
		int budget = logo ? w - 20 - logo->w - 28 - 24 : w - 48;
		int hcap = logo ? logo->h + 26 : hdr_h;
		const int hdr_sizes[] = {44, 40, 36, 32, 28, 24, 0};
		for (int i = 0; hdr_sizes[i] && !hdr; i++) {
			int pt = h >= 640 ? hdr_sizes[i] : hdr_sizes[i] * 2 / 3;
			for (int j = 0; bold[j] && !hdr; j++) {
				TTF_Font *f = TTF_OpenFont(bold[j], pt);
				if (!f)
					continue;
				int w1, h1, w2, h2;
				TTF_SizeUTF8(f, TITLE1, &w1, &h1);
				TTF_SizeUTF8(f, TITLE2, &w2, &h2);
				if (w2 <= budget && h1 + h2 <= hcap)
					hdr = f;
				else
					TTF_CloseFont(f);
			}
		}
		if (!hdr)
			hdr = big;
		/* measure the two title lines once: visible-glyph extents (so
		 * header() centres the paragraph on the logo) and the wider
		 * line's width (so header() centres the logo+title group) */
		if (hdr) {
			SDL_Color white = {255, 255, 255, 0};
			SDL_Surface *t1 = TTF_RenderUTF8_Blended(hdr, TITLE1, white);
			SDL_Surface *t2 = TTF_RenderUTF8_Blended(hdr, TITLE2, white);
			if (t1 && t2) {
				int w1, hh1, w2, hh2;
				TTF_SizeUTF8(hdr, TITLE1, &w1, &hh1);
				TTF_SizeUTF8(hdr, TITLE2, &w2, &hh2);
				title_tw = w1 > w2 ? w1 : w2;
				int f1, l1, f2, l2;
				surf_alpha_rows(t1, 32, &f1, &l1);
				surf_alpha_rows(t2, 32, &f2, &l2);
				if (f1 >= 0 && l2 >= 0) {
					title_h1 = t1->h;
					title_h2 = t2->h;
					title_vt = f1;                 /* line 1 visible top */
					title_vb = t1->h + l2 + 1;     /* line 2 visible bottom,
								   stacked-box coordinates */
					title_metrics_ok = true;
				}
			}
			if (t1)
				SDL_FreeSurface(t1);
			if (t2)
				SDL_FreeSurface(t2);
		}
		return font && big;
	}

	/* font rule for body blocks: line 0 is big (the question / phase
	 * title), the rest the regular face; fall overrides for all lines */
	TTF_Font *font_for(size_t i, TTF_Font *fall)
	{
		if (fall)
			return fall;
		return i == 0 ? big : font;
	}

	void text(const std::vector<std::string> &lines, int highlight, int y0,
		  TTF_Font *fall = NULL)
	{
		SDL_Color white = {255, 255, 255, 0}, yellow = {255, 220, 60, 0};
		int y = y0;
		for (size_t i = 0; i < lines.size(); i++) {
			if (lines[i].empty()) {
				y += 14;
				continue;
			}
			TTF_Font *f = font_for(i, fall);
			SDL_Surface *t = TTF_RenderUTF8_Blended(f, lines[i].c_str(),
							       (int)i == highlight ? yellow : white);
			if (!t)
				continue;
			SDL_Rect r = {(Sint16)((w - t->w) / 2), (Sint16)y, 0, 0};
			SDL_BlitSurface(t, NULL, screen, &r);
			y += t->h + 6;
			SDL_FreeSurface(t);
		}
	}

	int text_height(const std::vector<std::string> &lines)
	{
		int tot = 0;
		for (size_t i = 0; i < lines.size(); i++) {
			if (lines[i].empty()) {
				tot += 14;
				continue;
			}
			int tw, th;
			TTF_SizeUTF8(font_for(i, NULL), lines[i].c_str(), &tw, &th);
			tot += th + 6;
		}
		return tot;
	}

	/* fixed header: KNULLI bug mark + two-line title as ONE group,
	 * centred horizontally and lowered off the top edge (the group sits
	 * centred in the hdr_h band).  The visible paragraph is centred on
	 * the logo's vertical extent.  Drawn on every screen. */
	void header(void)
	{
		SDL_Color white = {255, 255, 255, 0};
		int lh = logo ? logo->h : 0;
		int ltop = (hdr_h - lh) / 2;
		int lbot = ltop + lh;
		/* centre the logo+title group horizontally */
		int x0 = 24;
		if (logo && title_tw > 0) {
			x0 = (w - (logo->w + 28 + title_tw)) / 2;
			if (x0 < 24)
				x0 = 24;
		}
		int x = x0;
		if (logo) {
			SDL_Rect r = {(Sint16)x0, (Sint16)ltop, 0, 0};
			SDL_BlitSurface(logo, NULL, screen, &r);
			x = x0 + logo->w + 28;
		}
		SDL_Surface *t1 = TTF_RenderUTF8_Blended(hdr, TITLE1, white);
		SDL_Surface *t2 = TTF_RenderUTF8_Blended(hdr, TITLE2, white);
		if (!t1 || !t2) {
			if (t1) SDL_FreeSurface(t1);
			if (t2) SDL_FreeSurface(t2);
			return;
		}
		int y1, y2;
		if (title_metrics_ok) {
			/* centre the VISIBLE paragraph on the logo's vertical
			 * extent: line 1's glyph top and line 2's glyph bottom
			 * land on the logo's top and bottom */
			int lc = (ltop + lbot) / 2;
			int para = title_vb - title_vt;
			y1 = lc - para / 2 - title_vt;
			y2 = y1 + title_h1;
		} else {
			y1 = ltop + (lbot - ltop - t1->h - t2->h) / 2;
			y2 = y1 + t1->h;
		}
		SDL_Rect r1 = {(Sint16)x, (Sint16)y1, 0, 0};
		SDL_Rect r2 = {(Sint16)x, (Sint16)y2, 0, 0};
		SDL_BlitSurface(t1, NULL, screen, &r1);
		SDL_BlitSurface(t2, NULL, screen, &r2);
		SDL_FreeSurface(t1);
		SDL_FreeSurface(t2);
	}

	/* body block centred in the band below the header.  BODY_LIFT pulls
	 * it slightly above the band's midpoint: the header group sits high
	 * in its band, so a purely geometric centre reads low on the panel
	 * (user feedback 2026-12-15). */
	void body(const std::vector<std::string> &lines, int highlight)
	{
		const int lift = 24;
		int th = text_height(lines);
		int y0 = hdr_h + (h - hdr_h - 24 - th) / 2 - lift;
		if (y0 < hdr_h + 8)
			y0 = hdr_h + 8;
		text(lines, highlight, y0);
	}

	void bar(int pct, int by)
	{
		int bw = w - 200, bh = 18, bx = 100;
		if (pct < 0)
			pct = 0;
		if (pct > 100)
			pct = 100;
		SDL_Rect track = {(Sint16)bx, (Sint16)by, (Uint16)bw, (Uint16)bh};
		SDL_FillRect(screen, &track, SDL_MapRGB(screen->format, 40, 40, 40));
		SDL_Rect fill = {(Sint16)bx, (Sint16)by, (Uint16)(bw * pct / 100), (Uint16)bh};
		SDL_FillRect(screen, &fill, SDL_MapRGB(screen->format, 255, 220, 60));
	}

	/* full frame: dark bg, fixed header, body lines centred, or -- when
	 * pct >= 0 -- the progress layout: phase title above the bar, status
	 * messages below it (user spec 2026-12-15) */
	void frame(const std::vector<std::string> &lines, int highlight = -1, int pct = -1)
	{
		SDL_FillRect(screen, NULL, SDL_MapRGB(screen->format, 20, 20, 30));
		header();
		if (pct >= 0) {
			int bar_y = h - 176;
			std::vector<std::string> top, below;
			if (!lines.empty()) {
				top.push_back(lines[0]);
				if (lines.size() > 1)
					below.assign(lines.begin() + 1, lines.end());
			}
			int th = text_height(top);
			int y0 = hdr_h + (bar_y - 28 - hdr_h - th) / 2;
			if (y0 < hdr_h)
				y0 = hdr_h;
			text(top, highlight == 0 ? 0 : -1, y0);
			bar(pct, bar_y);
			text(below, highlight > 0 ? highlight - 1 : -1,
			     bar_y + 18 + 20, small);
		} else {
			body(lines, highlight);
		}
		SDL_Flip(screen);
	}

	~Ui()
	{
		if (font) TTF_CloseFont(font);
		if (big) TTF_CloseFont(big);
		if (small && small != font) TTF_CloseFont(small);
		if (hdr && hdr != big) TTF_CloseFont(hdr);
		if (logo) SDL_FreeSurface(logo);
		if (screen) SDL_QuitSubSystem(SDL_INIT_VIDEO);
		TTF_Quit();
	}
};

/* ------------------------------------------------------------- the screens */

/* 1. INSTALL / CANCEL.  Returns true on INSTALL confirmed with A.
 * The product title is the fixed header; the question + options form the
 * centred body block.  The title is the question in BOTH modes — an
 * earlier "Boot card detected" variant confused users; the choice is the
 * same either way (install now, or keep booting from the card). */
static bool screen_confirm(Ui &ui, const std::vector<int> &fds)
{
	int sel = 0; /* 0 = INSTALL, 1 = CANCEL */
	for (;;) {
		ui.frame({
			"Install KNULLI to the internal storage?",
			"",
			"  INSTALL KNULLI to internal disk  ",
			"  CANCEL, keep booting from card    ",
			"",
			"Up/Down: choose    A: confirm    B: cancel"
		}, 2 + sel);
		int k = wait_key(fds, -1);
		if (k == K_UP || k == K_LEFT) {
			sel = 0;
		} else if (k == K_DOWN || k == K_RIGHT) {
			sel = 1;
		} else if (k == BTN_PAD_A) {
			if (sel == 0)
				return true;
			return false;
		} else if (k == BTN_PAD_B) {
			return false;
		}
	}
}

/* 2. the double gate: START and only START begins the erase.  Returns true
 * when START was pressed; false on B (back to the menu).  Keys in the first
 * GATE_IGNORE_MS are swallowed so the A that opened this screen cannot leak
 * through (the lesson devsel learned the hard way). */
#define GATE_IGNORE_MS 300
static bool screen_gate(Ui &ui, const std::vector<int> &fds)
{
	ui.frame({
		"Are you sure?",
		"",
		"This ERASES EVERYTHING on the internal disk:",
		"all games, saves and settings there are lost.",
		"You can always restore the stock firmware later.",
		"",
		"Press START to begin the install.",
		"",
		"B: go back"
	}, 6);
	long t0 = now_ms();
	for (;;) {
		int k = wait_key(fds, -1);
		if (!k)
			continue;
		if (now_ms() - t0 < GATE_IGNORE_MS)
			continue; /* bounce / late A */
		if (k == BTN_GATE)
			return true;
		if (k == BTN_PAD_B)
			return false;
		/* anything else: ignored on purpose */
	}
}

/* true when the boot disk sits on the internal eMMC controller (sunxi-mmc
 * @ 4022000 — the same identification the installer uses: by controller
 * address, NOT the removable flag, which the card slot also reports as 0
 * on this kernel).  Defined next to boot_disk_dev(); the update screens
 * need it before that point. */
static bool boot_on_internal_emmc(void);

/* 1b. update confirm screen: UPDATE / CANCEL.  Same controls as the install
 * confirm, but NO START gate follows: an update replaces files and
 * md5-differing boot areas — it never erases the disk, and the archive name
 * is shown on screen.  Cancelling REMOVES the update file from the card
 * (the update file is a transfer artifact: it either gets applied or goes
 * away with the rejection), so the screen says so up front.
 * Returns true on UPDATE confirmed with A. */
static bool screen_confirm_update(Ui &ui, const std::vector<int> &fds,
				  const std::string &archive_name)
{
	int sel = 0; /* 0 = UPDATE, 1 = CANCEL */
	bool internal = boot_on_internal_emmc();
	for (;;) {
		std::string card = "card: " + archive_name;
		ui.frame({
			internal ? "Update the internal KNULLI install?"
			   : "Update the SD card system?",
			"",
			"  UPDATE now  ",
			"  CANCEL, delete the update file  ",
			"",
			card.size() > 60 ? card.substr(0, 60).c_str()
					 : card.c_str(),
			"",
			"Up/Down: choose    A: confirm    B: cancel"
		}, 2 + sel);
		int k = wait_key(fds, -1);
		if (k == K_UP || k == K_LEFT) {
			sel = 0;
		} else if (k == K_DOWN || k == K_RIGHT) {
			sel = 1;
		} else if (k == BTN_PAD_A) {
			if (sel == 0)
				return true;
			return false;
		} else if (k == BTN_PAD_B) {
			return false;
		}
	}
}

/* 1c. card-booted, older internal install: update it from this card. */
static bool screen_confirm_internal(Ui &ui, const std::vector<int> &fds)
{
	int sel = 0;
	for (;;) {
		ui.frame({
			"Update the internal KNULLI install?",
			"",
			"  UPDATE, keep games and saves  ",
			"  CANCEL, keep booting from card  ",
			"",
			"The internal system is older than this card.",
			"",
			"Up/Down: choose    A: confirm    B: cancel"
		}, 2 + sel);
		int k = wait_key(fds, -1);
		if (k == K_UP || k == K_LEFT)
			sel = 0;
		else if (k == K_DOWN || k == K_RIGHT)
			sel = 1;
		else if (k == BTN_PAD_A)
			return sel == 0;
		else if (k == BTN_PAD_B)
			return false;
	}
}

/* The block device /boot lives on (e.g. /dev/mmcblk1) — the card an install
 * ran from.  A p<N> partition suffix is stripped (mmcblk1p1 -> mmcblk1);
 * anything else is left alone (whole-disk /boot does not occur on these
 * devices).  "" when it cannot be determined. */
static std::string boot_disk_dev(void)
{
	FILE *f = fopen("/proc/mounts", "r");
	if (!f)
		return "";
	char line[512], dev[256], mnt[256];
	std::string out;
	while (fgets(line, sizeof(line), f)) {
		if (sscanf(line, "%255s %255s", dev, mnt) == 2 &&
		    strcmp(mnt, "/boot") == 0) {
			out = dev;
			break;
		}
	}
	fclose(f);
	size_t i = out.size();
	size_t j = i;
	while (j > 0 && isdigit((unsigned char)out[j - 1]))
		j--;
	if (j > 0 && out[j - 1] == 'p')
		i = j - 1;
	return out.substr(0, i);
}

/* true when the block device still exists (the card is still inserted).
 * An unknown boot disk yields false: detection must never block the
 * restart itself — the confirmation screen still asks. */
static bool card_still_inserted(const std::string &devpath)
{
	if (devpath.empty())
		return false;
	size_t sl = devpath.rfind('/');
	std::string name = (sl == std::string::npos)
				 ? devpath : devpath.substr(sl + 1);
	return access(("/sys/block/" + name).c_str(), F_OK) == 0;
}

/* true when the boot disk sits on the internal eMMC controller — see the
 * forward declaration above screen_confirm_update for the rationale. */
static bool boot_on_internal_emmc(void)
{
	std::string dev = boot_disk_dev(); /* e.g. /dev/mmcblk0 */
	if (dev.empty())
		return false;
	size_t sl = dev.rfind('/');
	std::string name = (sl == std::string::npos)
				? dev : dev.substr(sl + 1);
	char resolved[PATH_MAX];
	std::string link = std::string("/sys/block/") + name + "/device";
	if (!realpath(link.c_str(), resolved))
		return false;
	return strstr(resolved, "4022000") != NULL;
}

/* Install-completion flow, shared by the real run and the dry run: the SD
 * boot order wins, so a card left in makes the next boot run from the card
 * again (and offer the install a second time) — walk the user through
 * removal plus an explicit confirmation before the restart.  The card's
 * presence is checked live via /sys/block.
 * dry: nothing is rebooted or powered off.
 * Returns: 0 = restart confirmed, 1 = power off. */
static int completion_flow(Ui &ui, const std::vector<int> &fds, bool dry,
			   bool update = false)
{
	std::string bdev = boot_disk_dev();
	for (;;) {
		ui.frame({
			update ? "Update complete!" : "Installation complete!",
			"",
			"Please remove the SD card",
			"and press A to restart.",
			"",
			"The console will boot with",
			"the internal KNULLI install.",
			dry ? "(dry run: disk NOT touched)" : "",
			"",
			"A: restart    B: power off"
		}, 0);
		int k = wait_key(fds, -1);
		if (k == BTN_PAD_B)
			return 1;
		if (k != BTN_PAD_A)
			continue;
		for (;;) {
			if (card_still_inserted(bdev)) {
				ui.frame({
					"SD card still inserted",
					"",
					"Remove it first: with the card",
					"still in, the device boots from",
					"the card again.",
					"",
					"A: check again    B: back"
				}, 0);
				if (wait_key(fds, -1) == BTN_PAD_A)
					continue;
				break; /* back to the completion screen */
			}
			ui.frame({
				"SD card removed",
				"",
				"Restart into the internal",
				"KNULLI install?",
				"",
				dry ? "(dry run: no restart)" : "",
				"A: restart now    B: back"
			}, 0);
			int k2 = wait_key(fds, -1);
			if (k2 == BTN_PAD_A)
				return 0;
			if (k2 == BTN_PAD_B)
				break;
		}
	}
}

/* 3a. dry run: walk the real phase list with simulated timings, draw the
 * same status the real run will show.  Performs no actions.  The phase
 * names mirror install-internal.sh's "== " lines exactly. */
struct Phase {
	const char *name;
	double weight;   /* share of the overall bar */
	double seconds;  /* simulated duration */
	const char *detail;
};

static const Phase dry_phases[] = {
	{"Pre-flight checks",          4,  1.0, "root, arch, payload, target"},
	{"Preparing partition table",  4,  0.8, "GPT, entries pinned @160, backup @end"},
	{"Writing boot0",              4,  0.6, "LBA 16 + 256 (BROM safety copies)"},
	{"Writing boot package",       4,  0.8, "LBA 32800: U-Boot + monitor + scp"},
	{"Formatting KNULLI partition", 3, 0.5, "mkfs.fat -F 32, label KNULLI, 3 GiB"},
	{"Copying system files",      45,  8.0, "2.2 GiB from the SD card"},
	{"Verifying system files",    10,  2.5, "sizes + sha256 of knulli/cores"},
	{"Formatting SHARE partition", 4,  1.0, "mkfs.ext4 -L SHARE, to disk end"},
	{"Final verification",         8,  1.6, "read-back checks"},
	{"Finishing up",               2,  0.6, "sync, cleanup"},
};

static void run_dry(Ui &ui, const std::vector<int> &fds)
{
	const int N = sizeof(dry_phases) / sizeof(Phase);
	double total_w = 0;
	for (int i = 0; i < N; i++)
		total_w += dry_phases[i].weight;
	double done_w = 0;
	long t_start = now_ms();

	for (int i = 0; i < N; i++) {
		const Phase &p = dry_phases[i];
		long t_phase = now_ms();
		for (;;) {
			double el = (now_ms() - t_phase) / 1000.0;
			double frac = p.seconds > 0 ? el / p.seconds : 1.0;
			if (frac >= 1.0) {
				frac = 1.0;
				break;
			}
			int pct = (int)((done_w + p.weight * frac) / total_w * 100);
			char buf[160];
			std::string detail = p.detail;
			if (!strcmp(p.name, "Copying system files")) {
				/* fake a GiB counter under the bar */
				double gib = 2.03 * frac;
				snprintf(buf, sizeof(buf), "%.2f GiB / 2.03 GiB copied", gib);
				detail = buf;
			}
			ui.frame({
				(std::string("Phase ") + std::to_string(i + 1) + "/" +
				 std::to_string(N) + ":  " + p.name).c_str(),
				(detail.c_str()),
				"",
				(std::string("elapsed ") + std::to_string((now_ms() - t_start) / 1000) + " s").c_str(),
				"(dry run -- no actions performed)"
			}, -1, pct);
			/* a stray B aborts even the dry run, like the real one
			 * would before any write happened */
			int k = wait_key(fds, 50);
			if (k == BTN_PAD_B && i <= 2)
				return;
			/* keep the loop honest on time */
			struct timespec ts = {0, 20 * 1000 * 1000};
			nanosleep(&ts, NULL);
		}
		done_w += p.weight;
	}

	/* same completion flow as the real run so the whole thing can be
	 * reviewed end to end; in dry run nothing is rebooted or powered
	 * off -- the flow just ends. */
	completion_flow(ui, fds, true);
}

/* 3b. real run: install-internal.sh with --yes (the gate above IS the
 * confirmation), track its "== phase" lines, "@ <pct> <detail>"
 * fine-grained progress lines and PASS/FAIL counts. */
static int run_real(Ui &ui, const std::vector<int> &fds,
		    const std::string &script, bool update = false)
{
	/* --keep-running: the script does NOT power off at the end -- the
	 * completion screen waits for the user to remove the card and press
	 * A (restart into the fresh eMMC install) or B (power off). */
	std::string cmd = "/bin/sh '" + script + "' --yes --keep-running" +
			  (update ? " --update" : "") + " 2>&1";
	FILE *pp = popen(cmd.c_str(), "r");
	if (!pp) {
		ui.frame({"Cannot start the installer", "", script}, 0);
		return 1;
	}
	std::string phase = "Starting...", last, detail;
	int pass = 0, fail = 0;
	int ov_pct = -1; /* fine-grained "@ <pct>" progress; -1 = none yet */
	char line[512];
	long t_start = now_ms();
	bool quit = false;
	while (fgets(line, sizeof(line), pp)) {
		std::string s(line);
		while (!s.empty() && (s.back() == '\n' || s.back() == '\r'))
			s.pop_back();
		if (s.empty())
			continue;
		last = s;
		if (s.compare(0, 3, "== ") == 0) {
			phase = s.substr(3);
		} else if (s.compare(0, 2, "@ ") == 0) {
			/* fine-grained progress: "@ <pct 0-100 overall> <detail>".
			 * pct drives the bar directly (scripts that emit none fall
			 * back to pass-count progress below); detail replaces the
			 * raw last line as the status under the phase title. */
			size_t sp = s.find(' ', 2);
			if (sp != std::string::npos) {
				int p = atoi(s.substr(2, sp - 2).c_str());
				if (p >= 0 && p <= 100)
					ov_pct = p;
				detail = s.substr(sp + 1);
			}
		} else if (s.compare(0, 7, "[PASS] ") == 0) {
			pass++;
		} else if (s.compare(0, 6, "[FAIL] ") == 0 || s.compare(0, 6, "FATAL ") == 0) {
			fail++;
		}
		/* redraw at most ~10/s */
		static long last_draw = 0;
		if (now_ms() - last_draw > 100) {
			last_draw = now_ms();
			int pct = fail ? 100
				  : (ov_pct >= 0 ? ov_pct : std::min(95, pass * 5));
			/* line 0 = phase title above the bar; line 1 = latest
			 * status ("@" detail when present, else the raw last log
			 * line), then checks and elapsed below */
			std::string st = detail.empty() ? last : detail;
			if (st.size() > 70)
				st = "..." + st.substr(st.size() - 67);
			ui.frame({
				phase.c_str(),
				st.c_str(),
				"",
				(std::string("checks: ") + std::to_string(pass) + " passed" +
				 (fail ? (", " + std::to_string(fail) + " FAILED") : "")).c_str(),
				(std::string("elapsed ") + std::to_string((now_ms() - t_start) / 1000) + " s").c_str()
			}, fail ? 1 : -1, pct);
		}
		if (quit)
			break;
	}
	int rc = pclose(pp);
	rc = WIFEXITED(rc) ? WEXITSTATUS(rc) : 1;
	if (rc == 0 && !fail) {
		/* completion flow: removal + confirmation before the restart
		 * (a card left in would boot the card system again) */
		/* the rootfs leaves with the card: sync and load all our code
		 * now, and run no external program afterwards */
		sync();
		if (mlockall(MCL_CURRENT) != 0)
			perror("mlockall");
		int g = completion_flow(ui, fds, false, update);
		reboot(g == 0 ? RB_AUTOBOOT : RB_POWER_OFF);
		perror("reboot"); /* S09 retries on rc 2 */
		return 2;
	}
	ui.frame({update ? "Update FAILED" : "Install FAILED", "",
		  update ? "Games and saves were not touched."
			 : "The internal disk may be in a",
		  update ? "Restart from this card to try again."
			 : "mixed state -- do NOT power off yet.", "",
		  last.size() > 70 ? last.substr(last.size() - 67).c_str() : last.c_str(),
		  "", "Press B to exit"}, fail ? 0 : 0);
	while (wait_key(fds, -1) != BTN_PAD_B)
		;
	return 1;
}

/* 3c. update mode: knulli-upgrade --file ARCHIVE.  Same line protocol as
 * the installer ("== phase", "@ <pct> <detail>", "[PASS]/[FAIL]"), so the
 * progress display is shared.  knulli-upgrade never reboots by itself --
 * the completion screen below owns power, exactly like the install flow.
 * knulli-upgrade exit codes: 0 = updated, 1 = error, 3 = already up to
 * date (nothing to do). */
static int run_update(Ui &ui, const std::vector<int> &fds,
		      const std::string &archive, const std::string &upgrader)
{
	std::string cmd = "'" + upgrader + "' --file '" + archive + "' 2>&1";
	FILE *pp = popen(cmd.c_str(), "r");
	if (!pp) {
		ui.frame({"Cannot start the upgrader", "", upgrader.c_str()}, 0);
		return 1;
	}
	std::string phase = "Starting...", last, detail;
	int pass = 0, fail = 0;
	int ov_pct = -1;
	char line[512];
	long t_start = now_ms();
	bool quit = false;
	while (fgets(line, sizeof(line), pp)) {
		std::string s(line);
		while (!s.empty() && (s.back() == '\n' || s.back() == '\r'))
			s.pop_back();
		if (s.empty())
			continue;
		last = s;
		if (s.compare(0, 3, "== ") == 0) {
			phase = s.substr(3);
		} else if (s.compare(0, 2, "@ ") == 0) {
			size_t sp = s.find(' ', 2);
			if (sp != std::string::npos) {
				int p = atoi(s.substr(2, sp - 2).c_str());
				if (p >= 0 && p <= 100)
					ov_pct = p;
				detail = s.substr(sp + 1);
			}
		} else if (s.compare(0, 7, "[PASS] ") == 0) {
			pass++;
		} else if (s.compare(0, 6, "[FAIL] ") == 0) {
			fail++;
		}
		/* redraw at most ~10/s */
		static long last_draw = 0;
		if (now_ms() - last_draw > 100) {
			last_draw = now_ms();
			int pct = fail ? 100
				  : (ov_pct >= 0 ? ov_pct : std::min(95, pass * 5));
			std::string st = detail.empty() ? last : detail;
			if (st.size() > 70)
				st = "..." + st.substr(st.size() - 67);
			ui.frame({
				phase.c_str(),
				st.c_str(),
				"",
				(std::string("checks: ") + std::to_string(pass) + " passed" +
				 (fail ? (", " + std::to_string(fail) + " FAILED") : "")).c_str(),
				(std::string("elapsed ") + std::to_string((now_ms() - t_start) / 1000) + " s").c_str()
			}, fail ? 1 : -1, pct);
		}
		if (quit)
			break;
	}
	int rc = pclose(pp);
	rc = WIFEXITED(rc) ? WEXITSTATUS(rc) : 1;
	if (rc == 0 && !fail) {
		/* completion screen: the update is fully staged (rootfs swapped
		 * at boot, raw areas verified) and the update file has already
		 * been removed by knulli-upgrade.  No "remove the card" advice:
		 * for an eMMC install the card is not needed for the reboot,
		 * but for a card-run system it obviously must stay. */
		ui.frame({"Update complete!", "",
			  "The new version will run",
			  "at the next boot.",
			  "",
			  "A: restart    B: power off"}, 0);
		for (;;) {
			int k = wait_key(fds, -1);
			if (k == BTN_PAD_A) {
				sync();
				system("/sbin/reboot");
				break; /* reboot did not take effect */
			}
			if (k == BTN_PAD_B) {
				sync();
				system("/sbin/poweroff");
				break;
			}
		}
		return 2;
	}
	if (rc == 3) {
		/* nothing to do: the installed version is up to date */
		ui.frame({"Already up to date", "",
			  "The update file is not newer",
			  "than the current installation.", "",
			  "Press B to exit"}, 0);
		while (wait_key(fds, -1) != BTN_PAD_B)
			;
		return 0;
	}
	/* knulli-upgrade stages knulli.update atomically and commits the
	 * version record last, so a failed run leaves the installed version
	 * intact — say so, and point at the retry paths. */
	ui.frame({"Update FAILED", "",
		  "The update did not complete.",
		  "The current version is still installed.",
		  "If it does not boot, re-run the",
		  "update or reinstall from the card.", "",
		  last.size() > 70 ? last.substr(last.size() - 67).c_str() : last.c_str(),
		  "", "Press B to exit"}, fail ? 0 : 0);
	while (wait_key(fds, -1) != BTN_PAD_B)
		;
	return 1;
}

/* ------------------------------------------------------------- probe mode */

static const char *key_name(int type, int code)
{
	static const struct { int t, c; const char *n; } names[] = {
		{EV_KEY, BTN_SOUTH, "BTN_SOUTH"},
		{EV_KEY, BTN_EAST,  "BTN_EAST"},
		{EV_KEY, BTN_NORTH, "BTN_NORTH"},
		{EV_KEY, BTN_WEST,  "BTN_WEST"},
		{EV_KEY, BTN_SELECT,"BTN_SELECT"},
		{EV_KEY, BTN_START, "BTN_START"},
		{EV_KEY, BTN_MODE,  "BTN_MODE"},
		{EV_ABS, ABS_HAT0X, "ABS_HAT0X"},
		{EV_ABS, ABS_HAT0Y, "ABS_HAT0Y"},
		{EV_KEY, KEY_UP,    "KEY_UP"},
		{EV_KEY, KEY_DOWN,  "KEY_DOWN"},
		{EV_KEY, KEY_LEFT,  "KEY_LEFT"},
		{EV_KEY, KEY_RIGHT, "KEY_RIGHT"},
		{EV_KEY, KEY_ENTER, "KEY_ENTER"},
		{EV_KEY, KEY_ESC,   "KEY_ESC"},
	};
	for (auto &n : names)
		if (n.t == type && n.c == code)
			return n.n;
	return NULL;
}

static int probe(void)
{
	setvbuf(stdout, NULL, _IONBF, 0);
	printf("input devices with an A-ish button (BTN_EAST 0x131):\n");
	std::vector<int> fds = open_inputs();
	if (fds.empty()) {
		printf("  NONE -- falling back to all event nodes\n");
		DIR *d = opendir("/dev/input");
		struct dirent *e;
		while (d && (e = readdir(d)))
			if (!strncmp(e->d_name, "event", 5))
				printf("  /dev/input/%s\n", e->d_name);
		if (d)
			closedir(d);
		return 1;
	}
	for (size_t i = 0; i < fds.size(); i++) {
		char name[64] = "?";
		ioctl(fds[i], EVIOCGNAME(sizeof(name)), name);
		printf("  fd %d: %s\n", fds[i], name);
	}
	printf("\ndumping events -- press buttons; B (or 180 s) ends:\n");
	long end = now_ms() + 180000;
	for (;;) {
		int left = (int)(end - now_ms());
		if (left <= 0)
			break;
		int k = wait_key(fds, left);
		if (!k)
			continue;
		if (k == BTN_PAD_B)
			break;
		if (k >= 1000) {
			static const char *dirs[] = {"K_UP", "K_DOWN", "K_LEFT", "K_RIGHT"};
			printf("  d-pad: %s\n", dirs[k - 1000]);
		} else {
			const char *n = key_name(EV_KEY, k);
			printf("  key: 0x%x %s\n", k, n ? n : "(unknown code)");
		}
	}
	return 0;
}

/* S09 (rcS) launches this UI before the normal input daemon (S12
 * trimui_inputd) has run, and starts that daemon itself when needed.
 * The uinput device it creates takes a moment to register; --wait-pad
 * polls with the SAME detection the UI uses (an event node with an
 * A-ish button) so "pad ready" means exactly "the UI would work".
 * Exit 0 as soon as a pad appears, 1 on timeout.  No SDL, no fb. */
static int wait_pad(int secs)
{
	long end = now_ms() + (long)secs * 1000;
	for (;;) {
		std::vector<int> fds = open_inputs();
		if (!fds.empty()) {
			for (size_t i = 0; i < fds.size(); i++)
				close(fds[i]);
			return 0;
		}
		if (now_ms() >= end)
			return 1;
		usleep(200 * 1000);
	}
}

/* ------------------------------------------------------------------- main */

/* SDL1's SDL_Init installs its own SIGTERM/SIGINT handlers that do NOT exit
 * the process (verified on-device 2026-12-15: SigCgt showed TERM caught,
 * `kill` was a no-op, only SIGKILL worked -- init-system stop would hang).
 * Reinstall after SDL_Init: terminate outright, fb keeps the last frame. */
static void on_term(int)
{
	_exit(0);
}

/* Cancel at the confirm screen is a persistent user decision: mark it so the
 * rcS auto-install trigger (S09) neither prompts for nor silently performs
 * the install on later boots.  /boot is mounted ro; rcS itself remounts it
 * rw at boot, so the same dance here.  Only mark declines on images that
 * carry the install staging dir (brick family); a failed write is
 * non-fatal — worst case the prompt simply comes back.  The dry-run loop
 * does NOT call this: simulation writes nothing. */
static void write_decline_flag(bool update = false)
{
	if (access("/boot/install", F_OK) != 0)
		return;
	std::string cmd = std::string("mount -o remount,rw /boot 2>/dev/null && "
				      "touch /boot/install/declined") +
			  (update ? "-update" : "") + " 2>/dev/null; "
			  "mount -o remount,ro /boot 2>/dev/null";
	system(cmd.c_str());
}

int main(int argc, char **argv)
{
	bool do_probe = false, dry = false, auto_mode = false;
	bool update_mode = false, update_internal = false;
	int wait_secs = 0;
	std::string script = "/usr/bin/knulli-install-internal";
	std::string upgrader = "/usr/bin/knulli-upgrade";
	std::string archive;

	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--probe"))
			do_probe = true;
		else if (!strcmp(argv[i], "--dry-run"))
			dry = true;
		else if (!strcmp(argv[i], "--auto"))
			auto_mode = true;
		else if (!strcmp(argv[i], "--update-internal"))
			update_internal = true;
		else if (!strcmp(argv[i], "--wait-pad") && i + 1 < argc)
			wait_secs = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--update") && i + 1 < argc) {
			update_mode = true;
			archive = argv[++i];
		}
		else if (!strcmp(argv[i], "--upgrader") && i + 1 < argc)
			upgrader = argv[++i];
		else if (!strcmp(argv[i], "--script") && i + 1 < argc)
			script = argv[++i];
		else {
			fprintf(stderr, "usage: knulli-installui [--probe | --dry-run] [--auto] [--wait-pad SECS] [--script PATH]\n"
					"       knulli-installui --update ARCHIVE [--upgrader PATH]\n");
			return 1;
		}
	}

	if (do_probe)
		return probe();
	if (wait_secs > 0)
		return wait_pad(wait_secs);

	std::vector<int> fds = open_inputs();
	if (fds.empty()) {
		fprintf(stderr, "knulli-installui: no input device with an A button\n");
		return 1;
	}

	Ui ui;
	if (!ui.init()) {
		fprintf(stderr, "knulli-installui: UI init failed\n");
		return 1;
	}
	signal(SIGTERM, on_term); /* after SDL_Init: SDL's handlers do not exit */
	signal(SIGINT, on_term);

	/* --update: confirm once, then knulli-upgrade --file.  No START gate
	 * (an update erases nothing) and no persistent decline flag: the
	 * update file is consumed either way — a rejection deletes it from
	 * the card ( knulli-upgrade --remove handles the read-only-mount
	 * case), a successful or no-op update deletes it too ( knulli-upgrade
	 * consumes it on rc 0/3).  Exit codes mirror the install flow:
	 * 0 = cancelled / already up to date, 1 = error, 2 = update finished
	 * (completion screen owned the reboot). */
	if (update_mode) {
		if (archive.empty()) {
			fprintf(stderr, "knulli-installui: --update needs an archive path\n");
			return 1;
		}
		std::string aname = archive;
		size_t slash = aname.rfind('/');
		if (slash != std::string::npos)
			aname = aname.substr(slash + 1);
		/* the fixed header names the TARGET: an eMMC-booted session
		 * updates the internal install; a card-booted session updates
		 * the running card system (install mode keeps "Internal Flash
		 * Install") */
		TITLE2 = boot_on_internal_emmc() ? "Internal Flash Update"
						: "SDCARD Update";
		if (!screen_confirm_update(ui, fds, aname)) {
			/* rejected: the update file goes away with it */
			std::string rm =
				"'" + upgrader + "' --remove '" + archive + "'";
			bool removed = (system(rm.c_str()) == 0);
			ui.frame({removed ? "Cancelled -- update file removed"
					   : "Cancelled -- update file kept",
				  "",
				  removed ? "The update file was deleted"
					  : "The update file could not be",
				  removed ? "from the card."
					  : "removed — it stays on the card.",
				  "",
				  "Press B to exit"}, 0);
			while (wait_key(fds, -1) != BTN_PAD_B)
				;
			return 0;
		}
		return run_update(ui, fds, archive, upgrader);
	}

	if (update_internal) {
		TITLE2 = "Internal Flash Update";
		if (!screen_confirm_internal(ui, fds)) {
			write_decline_flag(true);
			return 0;
		}
		return run_real(ui, fds, script, true);
	}

	if (dry) {
		/* the dry run walks the SAME guided flow as the real one --
		 * menu, gate -- and only the phase runner is simulated.
		 * B on the gate goes BACK to the menu (the gate screen says
		 * so); only declining the menu itself exits. */
		for (;;) {
			if (!screen_confirm(ui, fds)) {
				ui.frame({auto_mode ? "Cancelled -- continuing SD card boot"
						    : "Cancelled", "", "Press B to exit"}, 0);
				while (wait_key(fds, -1) != BTN_PAD_B)
					;
				return 0;
			}
			if (screen_gate(ui, fds))
				break;
		}
		run_dry(ui, fds);
		return 0;
	}

	for (;;) {
		if (!screen_confirm(ui, fds)) {
			write_decline_flag();
			ui.frame({auto_mode ? "Cancelled -- continuing SD card boot"
					    : "Cancelled", "", "Press B to exit"}, 0);
			while (wait_key(fds, -1) != BTN_PAD_B)
				;
			return 0;
		}
		if (screen_gate(ui, fds))
			break;
	}
	return run_real(ui, fds, script);
}