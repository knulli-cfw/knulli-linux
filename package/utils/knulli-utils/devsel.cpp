/*
 * knulli-devsel: first-boot device selection for the single H700 image.
 *
 * Left/Right switches the panel live (disp2 lcd_panel, or the AW_DRM panel's
 * anbernic_panel), A then A confirms a readable one, then
 * a menu of the devices with that panel.  Writes nothing to /boot: the choice
 * goes to an RTC general purpose register as a one-shot for U-Boot, which
 * boots /extlinux/try-<index>.conf once.  Exit 0 with the device on stdout.
 *
 *   knulli-devsel <panels.conf> <devices.conf>
 *   knulli-devsel --held    exit 0 when Select+Start are held
 */
#include <SDL/SDL.h>
#include <SDL/SDL_ttf.h>
#include <SDL/SDL_rotozoom.h>
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/fb.h>
#include <poll.h>
#include <stdint.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <fstream>
#include <algorithm>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#define BTN_PAD_A BTN_EAST    /* 0x131, keya in the joypad node */
#define BTN_PAD_B BTN_SOUTH   /* 0x130 */
#define CONFIRM_MS 2000
#define BLANK_MS 3000
#define LCD_PANEL "/sys/class/disp/disp/attr/lcd_panel"
#define LCD_PANEL_DRM "/sys/bus/platform/devices/panel/anbernic_panel"
static const char *lcd_panel = LCD_PANEL;
static bool drm;
/* RTC GPR 7 (kernel: GPR 0 access check, GPR 6 reboot flag), read by U-Boot */
#define RTC_BASE 0x07000000
#define RTC_TRY_OFF 0x11c
#define TRY_MAGIC 0x4b4e0000

struct Dev { std::string cls, name, label; };
struct Panel { std::string name, group, label; int w, h; std::vector<std::string> devices; };

static std::vector<int> open_inputs()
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

static bool test_bit(const unsigned long *b, int n)
{
	return b[n / (8 * sizeof(long))] & (1UL << (n % (8 * sizeof(long))));
}

/* Select+Start down on any pad; the polled joypad reports only while open */
static int held(void)
{
	std::vector<int> fds = open_inputs();
	usleep(150000);
	int ret = 1;
	for (int fd : fds) {
		unsigned long keys[KEY_MAX / 8 / sizeof(long) + 1] = {0};
		if (ioctl(fd, EVIOCGKEY(sizeof(keys)), keys) >= 0 &&
		    test_bit(keys, BTN_SELECT) && test_bit(keys, BTN_START))
			ret = 0;
		close(fd);
	}
	return ret;
}

/* short rumble on the first pad with FF_RUMBLE, as feedback */
static bool put(const std::string &path, const std::string &val)
{
	int fd = open(path.c_str(), O_WRONLY);
	if (fd < 0)
		return false;
	bool ok = write(fd, val.c_str(), val.size()) == (ssize_t)val.size();
	close(fd);
	return ok;
}

/* motor on PI13 (pwm3) for these panel groups, joypad force feedback on PH2
 * (pwm2) otherwise; PH2 is the RGB MCU uart there */
static bool motor_pwm3(const std::string &group)
{
	return group == "40xx" || group == "cubexx";
}

#define PWM3 "/sys/class/pwm/pwmchip0/pwm3/"
struct Haptic {
	int fd = -1, id = -1;
	void init(const std::vector<int> &fds)
	{
		for (int f : fds) {
			unsigned long ff[FF_MAX / 8 / sizeof(long) + 1] = {0};
			if (ioctl(f, EVIOCGBIT(EV_FF, sizeof(ff)), ff) >= 0 && test_bit(ff, FF_RUMBLE)) {
				fd = f;
				return;
			}
		}
	}
	/* pwm3 through sysfs; blocks for ms */
	static void pulse_pwm3(int ms)
	{
		if (access(PWM3 "enable", W_OK) != 0)
			put("/sys/class/pwm/pwmchip0/export", "3");
		if (!put(PWM3 "period", "1000000") || !put(PWM3 "duty_cycle", "500000") ||
		    !put(PWM3 "enable", "1"))
			return;
		usleep(ms * 1000);
		put(PWM3 "enable", "0");
	}
	/* wait: block until done (the effect stops when the fd closes) */
	void pulse(const std::string &group, int ms, bool wait = false)
	{
		if (motor_pwm3(group)) {
			pulse_pwm3(ms);
			return;
		}
		if (fd < 0)
			return;
		struct ff_effect e = {};
		e.type = FF_RUMBLE;
		e.id = id;
		e.u.rumble.strong_magnitude = 0xffff;
		e.replay.length = ms;
		if (ioctl(fd, EVIOCSFF, &e) < 0)
			return;
		id = e.id;
		struct input_event ev = {};
		ev.type = EV_FF;
		ev.code = id;
		ev.value = 1;
		if (write(fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev) && wait)
			usleep(ms * 1000 + 50000);
	}
};

/* one-shot for U-Boot: boot device <idx> once */
static bool write_try(unsigned idx)
{
	int fd = open("/dev/mem", O_RDWR | O_SYNC);
	if (fd < 0)
		return false;
	void *m = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, RTC_BASE);
	close(fd);
	if (m == MAP_FAILED)
		return false;
	volatile uint32_t *r = (volatile uint32_t *)((char *)m + RTC_TRY_OFF);
	*r = TRY_MAGIC | idx;
	bool ok = *r == (TRY_MAGIC | idx);
	munmap(m, 4096);
	return ok;
}

enum { K_UP = 1000, K_DOWN, K_LEFT, K_RIGHT };

/* next key press: a button code, K_* for the d-pad, 0 on timeout */
static long now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000L + t.tv_nsec / 1000000;
}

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
					return ev.code;
				}
			}
		}
	}
}

/* backlight off after BLANK_MS idle (sunxi /dev/disp, or bl_power under
 * AW_DRM); the key that wakes it is swallowed */
#define DISP_LCD_SET_BRIGHTNESS 0x102
#define DISP_LCD_GET_BRIGHTNESS 0x103
#define DISP_LCD_BACKLIGHT_ENABLE 0x104
#define DISP_LCD_BACKLIGHT_DISABLE 0x105
struct Blanker {
	bool off = false;
	unsigned long level = 0;
	static long disp(unsigned long cmd, unsigned long val = 0)
	{
		int fd = open("/dev/disp", O_RDWR);
		if (fd < 0)
			return -1;
		unsigned long a[3] = {0, val, 0};
		long r = ioctl(fd, cmd, a);
		close(fd);
		return r;
	}
	static void bl_power(int v)
	{
		DIR *d = opendir("/sys/class/backlight");
		struct dirent *e;
		while (d && (e = readdir(d))) {
			if (e->d_name[0] == '.')
				continue;
			std::ofstream f(std::string("/sys/class/backlight/") + e->d_name + "/bl_power");
			f << v << std::endl;
		}
		if (d)
			closedir(d);
	}
	void set(bool o)
	{
		if (o == off)
			return;
		off = o;
		if (drm) {
			bl_power(o ? 4 : 0);
			return;
		}
		if (o) {
			long l = disp(DISP_LCD_GET_BRIGHTNESS);
			level = l > 0 ? l : 128;
			disp(DISP_LCD_SET_BRIGHTNESS, 0);
			disp(DISP_LCD_BACKLIGHT_DISABLE);
		} else {
			disp(DISP_LCD_BACKLIGHT_ENABLE);
			disp(DISP_LCD_SET_BRIGHTNESS, level);
		}
	}
	/* wait_key with the idle blanking around it */
	int key(const std::vector<int> &fds, int timeout_ms)
	{
		long end = now_ms() + timeout_ms;
		for (;;) {
			int t = off ? -1 : BLANK_MS;
			if (timeout_ms >= 0) {
				int left = (int)(end - now_ms());
				if (left <= 0)
					return 0;
				if (t < 0 || left < t)
					t = left;
			}
			int k = wait_key(fds, t);
			if (k && off) {
				set(false);
				if (timeout_ms >= 0)
					end = now_ms() + timeout_ms;
				continue;
			}
			if (k)
				return k;
			if (timeout_ms < 0 || now_ms() < end)
				set(true);
		}
	}
};

struct Ui {
	SDL_Surface *screen = NULL, *canvas = NULL; /* canvas: landscape drawing surface when the fb is portrait */
	TTF_Font *font = NULL, *big = NULL;
	int w = 0, h = 0;
	/* (re)open the SDL surface at the size of the panel that is up now:
	 * SDL sets the fb geometry, the disp layer follows the fb.  A portrait
	 * panel (rg28xx) is drawn landscape and rotated 90 degrees left. */
	bool mode(int pw, int ph, bool reinit = false)
	{
		if (screen && pw == w && ph == h && !reinit)
			return true;
		if (font) TTF_CloseFont(font);
		if (big) TTF_CloseFont(big);
		if (canvas) { SDL_FreeSurface(canvas); canvas = NULL; }
		/* kms: the switched panel's mode only shows up on a fresh probe */
		if (reinit) {
			SDL_QuitSubSystem(SDL_INIT_VIDEO);
			SDL_InitSubSystem(SDL_INIT_VIDEO);
			SDL_ShowCursor(SDL_DISABLE);
		}
		screen = SDL_SetVideoMode(pw, ph, 32, SDL_SWSURFACE);
		if (!screen || screen->w != pw) {
			SDL_QuitSubSystem(SDL_INIT_VIDEO);
			SDL_InitSubSystem(SDL_INIT_VIDEO);
			SDL_ShowCursor(SDL_DISABLE);
			screen = SDL_SetVideoMode(pw, ph, 32, SDL_SWSURFACE);
		}
		w = pw; h = ph;
		if (screen && pw < ph)
			canvas = SDL_CreateRGBSurface(SDL_SWSURFACE, ph, pw, 32,
						      screen->format->Rmask, screen->format->Gmask,
						      screen->format->Bmask, 0);
		int lh = pw < ph ? pw : ph;
		font = TTF_OpenFont("/usr/share/fonts/dejavu/DejaVuSans.ttf", lh >= 640 ? 26 : 20);
		big = TTF_OpenFont("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", lh >= 640 ? 34 : 26);
		return screen && font && big;
	}
	void draw(const std::vector<std::string> &lines, int highlight = -1)
	{
		SDL_Surface *dst = canvas ? canvas : screen;
		SDL_FillRect(dst, NULL, SDL_MapRGB(dst->format, 20, 20, 30));
		SDL_Color white = {255, 255, 255, 0}, yellow = {255, 220, 60, 0};
		int y = 30;
		for (size_t i = 0; i < lines.size(); i++) {
			TTF_Font *f = i == 0 ? big : font;
			if (lines[i].empty()) { y += 14; continue; }
			SDL_Surface *t = TTF_RenderUTF8_Blended(f, lines[i].c_str(), (int)i == highlight ? yellow : white);
			if (!t) continue;
			SDL_Rect r = {(Sint16)((dst->w - t->w) / 2), (Sint16)y, 0, 0};
			SDL_BlitSurface(t, NULL, dst, &r);
			y += t->h + 6;
			SDL_FreeSurface(t);
		}
		if (canvas) {
			SDL_Surface *rot = rotozoomSurface(canvas, 90, 1.0, 0); /* 90 = counter-clockwise */
			if (rot) {
				SDL_Rect r = {(Sint16)((screen->w - rot->w) / 2), (Sint16)((screen->h - rot->h) / 2), 0, 0};
				SDL_BlitSurface(rot, NULL, screen, &r);
				SDL_FreeSurface(rot);
			}
		}
		SDL_Flip(screen);
	}
};

static std::string sysfs_read(const char *path)
{
	std::ifstream f(path);
	std::string s;
	std::getline(f, s);
	return s;
}

/* re-init the lcd with another panel's timings and init table */
static bool set_panel(const std::string &name)
{
	std::ofstream f(lcd_panel);
	f << name << std::endl;
	f.close();
	if (!f) {
		std::cerr << "knulli-devsel: " << lcd_panel << " <- " << name << " failed\n";
		return false;
	}
	std::cerr << "knulli-devsel: panel " << name << "\n";
	return true;
}

static std::vector<std::string> split(const std::string &s, char sep)
{
	std::vector<std::string> v;
	std::stringstream ss(s);
	std::string x;
	while (std::getline(ss, x, sep))
		v.push_back(x);
	return v;
}

int main(int argc, char **argv)
{
	if (argc == 2 && !strcmp(argv[1], "--held"))
		return held();
	if (argc < 3) {
		std::cerr << "usage: knulli-devsel <panels.conf> <devices.conf>\n";
		return 1;
	}
	std::vector<Panel> panels;
	std::ifstream pconf(argv[1]);
	std::string line;
	while (std::getline(pconf, line)) {
		if (line.empty() || line[0] == '#')
			continue;
		auto f = split(line, '|');
		if (f.size() < 5)
			continue;
		Panel p;
		p.name = f[0]; p.group = f[1]; p.label = f[3]; p.devices = split(f[4], ',');
		if (sscanf(f[2].c_str(), "%dx%d", &p.w, &p.h) != 2)
			continue;
		panels.push_back(p);
	}
	std::vector<Dev> devs;
	std::ifstream dconf(argv[2]);
	while (std::getline(dconf, line)) {
		if (line.empty() || line[0] == '#')
			continue;
		auto f = split(line, '|');
		if (f.size() >= 3)
			devs.push_back({f[0], f[1], f[2]});
	}
	if (panels.empty()) {
		std::cerr << "knulli-devsel: no panels in " << argv[1] << "\n";
		return 1;
	}

	std::vector<int> fds = open_inputs();
	if (fds.empty()) {
		std::cerr << "knulli-devsel: no input device with an A button\n";
		return 1;
	}
	if (SDL_Init(SDL_INIT_VIDEO) < 0 || TTF_Init() < 0) {
		std::cerr << "SDL init failed: " << SDL_GetError() << "\n";
		return 1;
	}
	SDL_ShowCursor(SDL_DISABLE);
	Haptic haptic;
	haptic.init(fds);
	Blanker blank;

	/* the panel that is up now: the lcd0 node of the select DT (= the first
	 * entry, with the id pin deciding the variant) unless already switched */
	drm = access(LCD_PANEL_DRM, W_OK) == 0;
	if (drm)
		lcd_panel = LCD_PANEL_DRM;
	std::string applied = sysfs_read(lcd_panel);
	size_t cur = 0;
	for (size_t i = 0; i < panels.size(); i++)
		if (panels[i].name == applied)
			cur = i;
	Ui ui;
	int fb = open("/dev/fb0", O_RDONLY);
	struct fb_var_screeninfo vinfo = {};
	if (fb >= 0) { ioctl(fb, FBIOGET_VSCREENINFO, &vinfo); close(fb); }
	if (!ui.mode(vinfo.xres ? vinfo.xres : 640, vinfo.yres ? vinfo.yres : 480)) {
		std::cerr << "SDL video/font failed: " << SDL_GetError() << "\n";
		return 1;
	}

	for (;;) {
		/* 1. step through every panel (one flat list: a board whose second
		 * controller is the one fitted must be reachable by Left/Right alone) */
		int code;
		for (;;) {
			const Panel &p = panels[cur];
			ui.draw({"KNULLI first boot", "",
				 "Screen " + std::to_string(cur + 1) + "/" + std::to_string(panels.size()) + ":",
				 p.label, "",
				 "Can you read this?  Press A", "",
				 "Left/Right: try another screen"});
			code = blank.key(fds, -1);
			if (code == BTN_PAD_A)
				break;
			if (code == K_LEFT || code == K_UP) cur = (cur + panels.size() - 1) % panels.size();
			else if (code == K_RIGHT || code == K_DOWN) cur = (cur + 1) % panels.size();
			else continue;
			const Panel &n = panels[cur];
			bool switched = n.name != applied && set_panel(n.name);
			if (switched) {
				applied = n.name;
				haptic.pulse(n.group, 80);
			}
			ui.mode(n.w, n.h, switched && drm);
		}

		/* 2. confirm (an A meant for a screen that was not readable) */
		ui.draw({"KNULLI first boot", "", "Screen readable?", "Press A again to confirm.", "",
			 "(" + std::to_string(CONFIRM_MS / 1000) + " s)"});
		if (blank.key(fds, CONFIRM_MS) != BTN_PAD_A)
			continue;

		/* 3. which of the devices with this panel */
		const Panel &p = panels[cur];
		std::vector<Dev> menu;
		for (auto &name : p.devices) {
			Dev d = {"", name, name};
			for (auto &x : devs)
				if (x.name == name)
					d = x;
			menu.push_back(d);
		}
		size_t sel = 0;
		bool back = false;
		for (;;) {
			std::vector<std::string> lines = {"Which device is this?", ""};
			for (auto &d : menu)
				lines.push_back(d.label);
			lines.push_back("");
			lines.push_back("Up/Down: choose    A: confirm    B: back");
			ui.draw(lines, 2 + (int)sel);
			code = blank.key(fds, -1);
			if (code == K_UP && sel > 0) sel--;
			else if (code == K_DOWN && sel + 1 < menu.size()) sel++;
			else if (code == BTN_PAD_A) break;
			else if (code == BTN_PAD_B) { back = true; break; }
		}
		if (back)
			continue;
		size_t idx = 0;
		while (idx < devs.size() && devs[idx].name != menu[sel].name)
			idx++;
		if (idx == devs.size() || !write_try(idx)) {
			std::cerr << "knulli-devsel: cannot hand " << menu[sel].name << " to U-Boot\n";
			ui.draw({"Cannot save the choice", "", menu[sel].label});
			SDL_Delay(3000);
			continue;
		}
		blank.set(false);
		ui.draw({"Starting...", "", menu[sel].label});
		haptic.pulse(p.group, 250, true);
		std::cout << menu[sel].name << std::endl;
		TTF_Quit();
		SDL_Quit();
		return 0;
	}
}
