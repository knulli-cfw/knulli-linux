// knulli-rumble.c
// Usage: knulli-rumble <seconds 0.1-10.0> [magnitude 10-100] [eventX | /dev/input/eventX]
// build: aarch64-linux-gnu-gcc -O3 -pipe -ffunction-sections -fdata-sections -Wl,--gc-sections -s -o knulli-rumble knulli-rumble.c

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <arpa/inet.h>
#include <linux/input.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/stat.h>

#define MIN_SECONDS 0.1
#define MAX_SECONDS 10.0
#define DEFAULT_MAG 75   // default strength

static int parse_seconds_ms(const char *s, int *out_ms)
{
	char *end;
	errno = 0;
	double sec = strtod(s, &end);

	if (errno || end == s || *end != '\0' || !(sec >= MIN_SECONDS && sec <= MAX_SECONDS))
		return -1;

	*out_ms = (int)(sec * 1000.0 + 0.5);
	return 0;
}

static int parse_magnitude(const char *s, int *out_pct)
{
	char *end;
	errno = 0;
	long pct = strtol(s, &end, 10);

	if (errno || end == s || *end != '\0' || pct < 10 || pct > 100)
		return -1;

	*out_pct = (int)pct;
	return 0;
}

static int is_event_name(const char *s)
{
	if (strncmp(s, "event", 5) != 0 || !isdigit((unsigned char)s[5]))
		return 0;

	for (const char *p = s + 6; *p; ++p)
		if (!isdigit((unsigned char)*p))
			return 0;

	return 1;
}

static int normalize_dev_path(const char *arg, char *out, size_t outsz)
{
	if (!arg || !*arg)
		return -1;

	int n;
	if (strchr(arg, '/'))
	{
		n = snprintf(out, outsz, "%s", arg);
	}
	else
	{
		if (!is_event_name(arg))
			return -1;
		n = snprintf(out, outsz, "/dev/input/%s", arg);
	}

	if (n < 0 || (size_t)n >= outsz)
		return -1;

	struct stat st;
	return stat(out, &st) == 0 && S_ISCHR(st.st_mode) ? 0 : -1;
}

static int is_internal_controller(const char *name)
{
	FILE *file = fopen("/usr/share/emulationstation/es_input.cfg", "r");
	if (!file)
		return 0;

	char *line = NULL;
	size_t capacity = 0;
	int internal = 0;
	size_t name_len = strlen(name);

	while (getline(&line, &capacity, file) != -1)
	{
		char *p = line;
		while (isspace((unsigned char)*p))
			++p;

		if (strncmp(p, "<inputConfig ", 13) != 0)
			continue;

		char *end = strchr(p, '>');
		if (!end)
			continue;
		*end = '\0';

		if (!strstr(p, " internal=\"1\""))
			continue;

		char *device = strstr(p, " deviceName=\"");
		if (!device)
			continue;
		device += strlen(" deviceName=\"");

		char *quote = strchr(device, '"');
		if (quote && (size_t)(quote - device) == name_len && memcmp(device, name, name_len) == 0)
		{
			internal = 1;
			break;
		}
	}

	free(line);
	fclose(file);
	return internal;
}

static int find_internal_device(char *out, size_t outsz)
{
	glob_t events = {0};
	int found = -1;

	// Match event devices against the internal controllers in es_input.cfg.
	if (glob("/sys/class/input/event[0-9]*", 0, NULL, &events) != 0)
	{
		globfree(&events);
		return -1;
	}

	for (size_t i = 0; i < events.gl_pathc; ++i)
	{
		char path[512];
		char *name = NULL;
		size_t capacity = 0;

		int n = snprintf(path, sizeof(path), "%s/device/name",
		                 events.gl_pathv[i]);
		if (n < 0 || (size_t)n >= sizeof(path))
			continue;

		FILE *file = fopen(path, "r");
		if (!file)
			continue;

		ssize_t length = getline(&name, &capacity, file);
		fclose(file);

		if (length <= 0)
		{
			free(name);
			continue;
		}

		if (name[length - 1] == '\n')
			name[length - 1] = '\0';

		int internal = is_internal_controller(name);
		free(name);

		if (!internal)
			continue;

		const char *event = strrchr(events.gl_pathv[i], '/');
		n = snprintf(out, outsz, "/dev/input/%s", event + 1);
		if (n >= 0 && (size_t)n < outsz)
		{
			found = 0;
			break;
		}
	}

	globfree(&events);
	return found;
}

static void full_sleep_ms(int ms)
{
	struct timespec ts = {
		.tv_sec = ms / 1000,
		.tv_nsec = (ms % 1000) * 1000000L
	};

	while (nanosleep(&ts, &ts) == -1 && errno == EINTR)
	{
		// Finish sleeping if interrupted.
	}
}

static int read_dt_property(const char *node, const char *property,
                            void *data, size_t size)
{
	char path[PATH_MAX];
	int n = snprintf(path, sizeof(path), "%s/%s", node, property);
	if (n < 0 || (size_t)n >= sizeof(path))
		return -1;

	FILE *file = fopen(path, "rb");
	if (!file)
		return -1;

	int valid = fread(data, 1, size, file) == size &&
	            fgetc(file) == EOF && !ferror(file);

	fclose(file);
	return valid ? 0 : -1;
}

static int dt_property_exists(const char *node, const char *property)
{
	char path[PATH_MAX];
	int n = snprintf(path, sizeof(path), "%s/%s", node, property);

	return n >= 0 && (size_t)n < sizeof(path) &&
	       access(path, F_OK) == 0;
}

static int find_vibrator_pwm(char *chip, size_t chip_size, uint32_t *channel, uint32_t *period)
{
	glob_t nodes = {0}, chips = {0};
	int matches = 0;

	if (glob("/sys/class/pwm/pwmchip*", 0, NULL, &chips) != 0 || glob("/sys/bus/platform/devices/*/of_node", 0, NULL, &nodes) != 0)
		goto done;

	for (size_t i = 0; i < nodes.gl_pathc; ++i)
	{
		const char *node = nodes.gl_pathv[i];
		char compatible[sizeof("pwm-vibrator")];
		uint32_t spec[4];

		if (read_dt_property(node, "compatible", compatible,
		                     sizeof(compatible)) != 0 ||
		    memcmp(compatible, "pwm-vibrator", sizeof(compatible)) != 0 ||
		    read_dt_property(node, "pwms", spec, sizeof(spec)) != 0)
			continue;

		// Only direct, single-channel, active-high vibrators.
		if (ntohl(spec[3]) != 0 || ntohl(spec[2]) == 0 ||
		    dt_property_exists(node, "enable-gpios") ||
		    dt_property_exists(node, "vcc-supply"))
			continue;

		for (size_t j = 0; j < chips.gl_pathc; ++j)
		{
			char provider[PATH_MAX];
			uint32_t phandle, cells;

			int n = snprintf(provider, sizeof(provider),
			                 "%s/device/of_node", chips.gl_pathv[j]);

			if (n < 0 || (size_t)n >= sizeof(provider))
				continue;

			if (read_dt_property(provider, "phandle", &phandle,
			                     sizeof(phandle)) != 0 &&
			    read_dt_property(provider, "linux,phandle", &phandle,
			                     sizeof(phandle)) != 0)
				continue;

			if (phandle != spec[0] ||
			    read_dt_property(provider, "#pwm-cells", &cells,
			                     sizeof(cells)) != 0 ||
			    ntohl(cells) != 3)
				continue;

			n = snprintf(chip, chip_size, "%s", chips.gl_pathv[j]);
			if (n < 0 || (size_t)n >= chip_size)
				continue;

			*channel = ntohl(spec[1]);
			*period = ntohl(spec[2]);
			++matches;
		}
	}

done:
	globfree(&nodes);
	globfree(&chips);

	return matches == 1 ? 0 : -1;
}

static int pwm_write(const char *dir, const char *attribute, const char *value)
{
	char path[PATH_MAX];
	int n = snprintf(path, sizeof(path), "%s/%s", dir, attribute);
	if (n < 0 || (size_t)n >= sizeof(path))
		return -1;

	int fd = open(path, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
	{
		perror(path);
		return -1;
	}

	size_t len = strlen(value);
	ssize_t written;

	do
	{
		written = write(fd, value, len);
	} while (written < 0 && errno == EINTR);

	if (written != (ssize_t)len)
	{
		if (written >= 0)
			errno = EIO;

		perror(path);
		close(fd);
		return -1;
	}

	close(fd);
	return 0;
}

static int pwm_set(const char *pwm, const char *attribute, const char *value)
{
	char path[PATH_MAX], current[32];
	int n = snprintf(path, sizeof(path), "%s/%s", pwm, attribute);
	if (n < 0 || (size_t)n >= sizeof(path))
		return -1;

	FILE *file = fopen(path, "r");
	if (!file)
	{
		perror(path);
		return -1;
	}

	int valid = fgets(current, sizeof(current), file) != NULL;
	fclose(file);

	if (!valid)
		return -1;

	current[strcspn(current, "\r\n")] = '\0';

	return strcmp(current, value) == 0 ? 0 : pwm_write(pwm, attribute, value);
}

static int play_pwm(int ms, int mag_pct)
{
	char chip[PATH_MAX], pwm[PATH_MAX], value[32];
	uint32_t channel = 0, period = 0;

	if (find_vibrator_pwm(chip, sizeof(chip), &channel, &period) != 0)
		return -1;

	int n = snprintf(pwm, sizeof(pwm), "%s/pwm%u", chip, channel);
	if (n < 0 || (size_t)n >= sizeof(pwm))
		return -1;

	int lock = open("/run/knulli-rumble-pwm.lock",
	                O_CREAT | O_RDWR | O_CLOEXEC, 0600);

	if (lock < 0)
	{
		perror("PWM lock");
		return -1;
	}

	if (flock(lock, LOCK_EX) != 0)
	{
		perror("PWM flock");
		close(lock);
		return -1;
	}

	int result = -1;

	sigset_t signals, oldmask;
	sigemptyset(&signals);
	sigaddset(&signals, SIGINT);
	sigaddset(&signals, SIGTERM);
	sigaddset(&signals, SIGHUP);
	sigaddset(&signals, SIGQUIT);

	if (sigprocmask(SIG_BLOCK, &signals, &oldmask) != 0)
	{
		perror("sigprocmask");
		goto done;
	}

	// Export the PWM channel if necessary.
	if (access(pwm, F_OK) != 0)
	{
		snprintf(value, sizeof(value), "%u", channel);

		if (pwm_write(chip, "export", value) != 0)
			goto restore_signals;

		for (int i = 0; i < 20 && access(pwm, F_OK) != 0; ++i)
			full_sleep_ms(5);
	}

	// Disable PWM and clear the duty cycle before configuring it.
	if (pwm_set(pwm, "enable", "0") != 0 ||
	    pwm_set(pwm, "duty_cycle", "0") != 0)
		goto restore_signals;

	// Initialize the period before changing polarity.
	snprintf(value, sizeof(value), "%u", period);

	if (pwm_set(pwm, "period", value) != 0 ||
	    pwm_set(pwm, "polarity", "normal") != 0)
		goto restore_signals;

	// Convert magnitude percentage to PWM duty cycle.
	snprintf(value, sizeof(value), "%llu",
	         (unsigned long long)period * mag_pct / 100);

	if (pwm_write(pwm, "duty_cycle", value) != 0 ||
	    pwm_write(pwm, "enable", "1") != 0)
		goto stop;

	struct timespec duration = {
		.tv_sec = ms / 1000,
		.tv_nsec = (ms % 1000) * 1000000L
	};

	// Termination signals interrupt playback so we can stop the motor.
	int received = sigtimedwait(&signals, NULL, &duration);

	if (received >= 0 || errno == EAGAIN)
		result = 0;
	else
		perror("sigtimedwait");

stop:
	if (pwm_write(pwm, "duty_cycle", "0") != 0)
		result = -1;

	if (pwm_write(pwm, "enable", "0") != 0)
		result = -1;

restore_signals:
	sigprocmask(SIG_SETMASK, &oldmask, NULL);

done:
	close(lock);

	if (result != 0)
		fprintf(stderr, "PWM playback failed for %s\n", pwm);

	return result;
}

static int has_ff_bit(const unsigned char *bits, unsigned int bit)
{
	return (bits[bit / 8] >> (bit % 8)) & 1;
}

static int write_ff_event(int fd, unsigned short code, int value)
{
	struct input_event event = {0};
	event.type = EV_FF;
	event.code = code;
	event.value = value;

	ssize_t written;
	do
	{
		written = write(fd, &event, sizeof(event));
	} while (written < 0 && errno == EINTR);

	if (written == (ssize_t)sizeof(event))
		return 0;

	if (written >= 0)
		errno = EIO;

	return -1;
}

static int upload_and_play(int fd, struct ff_effect *eff, int ms)
{
	eff->id = -1;
	eff->replay.length = (unsigned short)ms;
	eff->replay.delay = 0;

	if (ioctl(fd, EVIOCSFF, eff) < 0)
		return -1;

	if (write_ff_event(fd, (unsigned short)eff->id, 1) < 0)
	{
		int error = errno;
		(void)ioctl(fd, EVIOCRMFF, eff->id);
		errno = error;
		return -1;
	}

	// Keep the effect alive until playback finishes.
	full_sleep_ms(ms + 30);

	(void)write_ff_event(fd, (unsigned short)eff->id, 0);
	(void)ioctl(fd, EVIOCRMFF, eff->id);
	return 0;
}

static int play_force_feedback(const char *devpath, int ms, int mag_pct, int quiet)
{
	int fd = open(devpath, O_RDWR | O_CLOEXEC);
	if (fd < 0)
	{
		if (!quiet)
			perror("open");
		return -1;
	}

	// Check supported effects once.
	unsigned char ff[FF_MAX / 8 + 1] = {0};
	if (ioctl(fd, EVIOCGBIT(EV_FF, sizeof(ff)), ff) < 0)
	{
		if (!quiet)
			perror("EVIOCGBIT(EV_FF)");
		close(fd);
		return -1;
	}

	const int have_rumble = has_ff_bit(ff, FF_RUMBLE);
	const int have_periodic = has_ff_bit(ff, FF_PERIODIC) && has_ff_bit(ff, FF_SINE);

	if (!have_rumble && !have_periodic)
	{
		if (!quiet)
			fprintf(stderr, "Device supports neither rumble nor periodic sine\n");
		close(fd);
		return -1;
	}

	if (has_ff_bit(ff, FF_GAIN))
		(void)write_ff_event(fd, FF_GAIN, 0xFFFF);

	struct ff_effect eff = {0};

	// Prefer rumble
	if (have_rumble)
	{
		eff.type = FF_RUMBLE;
		unsigned short magnitude = (unsigned short)((mag_pct * 0xFFFF) / 100);
		eff.u.rumble.strong_magnitude = magnitude;
		eff.u.rumble.weak_magnitude = magnitude;

		if (upload_and_play(fd, &eff, ms) == 0)
		{
			close(fd);
			return 0;
		}
	}

	// fallback to periodic sine
	if (have_periodic)
	{
		memset(&eff, 0, sizeof(eff));
		eff.type = FF_PERIODIC;
		eff.u.periodic.waveform = FF_SINE;
		eff.u.periodic.magnitude = (short)((mag_pct * 0x7FFF) / 100);
		eff.u.periodic.period = 25; // 40 Hz

		if (upload_and_play(fd, &eff, ms) == 0)
		{
			close(fd);
			return 0;
		}
	}

	int error = errno;
	close(fd);
	if (!quiet)
		fprintf(stderr, "Force-feedback playback failed: %s\n", strerror(error));
	return -1;
}

int main(int argc, char **argv)
{
	if (argc < 2 || argc > 4)
	{
		fprintf(stderr,
			"Usage: %s <seconds %.1f..%.1f> [magnitude 10-100] "
			"[eventX | /dev/input/eventX]\n",
			argv[0], MIN_SECONDS, MAX_SECONDS);
		return 1;
	}

	int ms;
	if (parse_seconds_ms(argv[1], &ms) != 0)
	{
		fprintf(stderr, "Invalid seconds: %s (must be %.1f..%.1f)\n",
			argv[1], MIN_SECONDS, MAX_SECONDS);
		return 1;
	}

	int mag_pct = DEFAULT_MAG;
	if (argc >= 3 && parse_magnitude(argv[2], &mag_pct) != 0)
	{
		fprintf(stderr, "Invalid magnitude: %s (must be 10-100)\n",
			argv[2]);
		return 1;
	}

	char devpath[256];

	if (argc == 4)
	{
		if (normalize_dev_path(argv[3], devpath, sizeof(devpath)) != 0)
		{
			fprintf(stderr, "Invalid input device: %s\n", argv[3]);
			return 1;
		}

		// Respect an explicitly selected input device.
		return play_force_feedback(devpath, ms, mag_pct, 0) == 0 ? 0 : 1;
	}

	// Prefer native force feedback on the internal controller.
	if (find_internal_device(devpath, sizeof(devpath)) == 0 &&
	    play_force_feedback(devpath, ms, mag_pct, 1) == 0)
		return 0;

	// Fall back to direct PWM when force feedback is unavailable.
	if (play_pwm(ms, mag_pct) == 0)
		return 0;

	fprintf(stderr, "No usable rumble backend found\n");
	return 1;
}
