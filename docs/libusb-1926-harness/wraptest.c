/* wraptest — libusb #1925 reproducer.
 *
 * Opens a usbfs device node, hands the fd to libusb_wrap_sys_device(), and
 * reports what libusb then believes about the active configuration.
 *
 * It never claims an interface, never detaches a kernel driver, never resets
 * the device and never sets a configuration. The only bus-visible operation is
 * whatever libusb itself issues inside wrap_sys_device().
 *
 * usage: wraptest /dev/bus/usb/BBB/DDD [sysfs-name] [nodisc] [revorder] [recheck]
 *
 *   nodisc   set LIBUSB_OPTION_NO_DEVICE_DISCOVERY, which is the configuration
 *            libusb_wrap_sys_device() actually exists for (Android, QEMU). It
 *            also silences libusb's init-time sysfs scan, so any sysfs access
 *            seen afterwards belongs to the path under test.
 *   revorder ask for the config descriptor BEFORE get_configuration, since
 *            get_configuration has the side effect of rewriting the cache.
 *   recheck  ask for the config descriptor a SECOND time, after
 *            get_configuration has run. A fix that only corrects the value
 *            cached at wrap time passes the first ask and fails this one,
 *            because get_configuration re-queries the device and writes its
 *            answer back over the cache. Combine with revorder to see both.
 *
 * MARK lines go to stderr unbuffered so an LD_PRELOAD tracer's output can be
 * attributed to a specific libusb call instead of guessed at.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <libusb.h>

static void read_sysfs(const char *name)
{
	char path[256], buf[64];
	const char *attrs[] = { "bConfigurationValue", "bNumConfigurations", NULL };
	int i;

	if (!name)
		return;
	for (i = 0; attrs[i]; i++) {
		FILE *f;
		snprintf(path, sizeof(path), "/sys/bus/usb/devices/%s/%s", name, attrs[i]);
		f = fopen(path, "r");
		if (!f) {
			printf("  sysfs %-20s = <unreadable: %s>\n", attrs[i], strerror(errno));
			continue;
		}
		if (fgets(buf, sizeof(buf), f))
			buf[strcspn(buf, "\n")] = '\0';
		else
			strcpy(buf, "<empty>");
		fclose(f);
		printf("  sysfs %-20s = %s\n", attrs[i], buf);
	}
}

static void mark(const char *what)
{
	fprintf(stderr, "[MARK] ===== %s =====\n", what);
}

static int has_arg(int argc, char **argv, const char *want)
{
	int i;

	for (i = 1; i < argc; i++)
		if (!strcmp(argv[i], want))
			return 1;
	return 0;
}

int main(int argc, char **argv)
{
	libusb_context *ctx = NULL;
	libusb_device_handle *h = NULL;
	struct libusb_config_descriptor *cd = NULL;
	const char *node, *sysname = NULL;
	int fd, r, cfg = -99, rdonly = 0;
	int nodisc, revorder, recheck;

	setvbuf(stdout, NULL, _IONBF, 0);
	setvbuf(stderr, NULL, _IONBF, 0);

	if (argc < 2) {
		fprintf(stderr, "usage: %s /dev/bus/usb/BBB/DDD [sysfs-name] [nodisc] [revorder] [recheck]\n",
			argv[0]);
		return 2;
	}
	node = argv[1];
	if (argc > 2 && strcmp(argv[2], "nodisc") && strcmp(argv[2], "revorder")
	    && strcmp(argv[2], "recheck"))
		sysname = argv[2];
	nodisc = has_arg(argc, argv, "nodisc");
	revorder = has_arg(argc, argv, "revorder");
	recheck = has_arg(argc, argv, "recheck");

	printf("== kernel's view ==\n");
	read_sysfs(sysname);

	fd = open(node, O_RDWR);
	if (fd < 0) {
		printf("\nopen(%s, O_RDWR) failed: %s — retrying O_RDONLY\n",
		       node, strerror(errno));
		fd = open(node, O_RDONLY);
		if (fd < 0) {
			fprintf(stderr, "open(%s, O_RDONLY) failed: %s\n",
				node, strerror(errno));
			return 1;
		}
		rdonly = 1;
	}
	printf("\n== libusb's view (fd %d, %s) ==\n", fd, rdonly ? "O_RDONLY" : "O_RDWR");

	mark(nodisc ? "libusb_init_context (NO_DEVICE_DISCOVERY)" : "libusb_init_context");
	if (nodisc) {
		struct libusb_init_option opt[1];

		opt[0].option = LIBUSB_OPTION_NO_DEVICE_DISCOVERY;
		r = libusb_init_context(&ctx, opt, 1);
	} else {
		r = libusb_init_context(&ctx, NULL, 0);
	}
	if (r != 0) {
		fprintf(stderr, "libusb_init_context: %s\n", libusb_error_name(r));
		return 1;
	}

	mark("libusb_wrap_sys_device");
	r = libusb_wrap_sys_device(ctx, (intptr_t)fd, &h);
	printf("  libusb_wrap_sys_device        -> %d (%s)\n", r, libusb_error_name(r));
	if (r != 0)
		goto out;

	if (revorder) {
		mark("libusb_get_active_config_descriptor");
		r = libusb_get_active_config_descriptor(libusb_get_device(h), &cd);
		printf("  libusb_get_active_config_desc -> %d (%s)", r, libusb_error_name(r));
		if (r == 0) {
			printf(", bConfigurationValue = %u, bNumInterfaces = %u\n",
			       cd->bConfigurationValue, cd->bNumInterfaces);
			libusb_free_config_descriptor(cd);
			cd = NULL;
		} else {
			printf("\n");
		}
	}

	mark("libusb_get_configuration");
	r = libusb_get_configuration(h, &cfg);
	printf("  libusb_get_configuration      -> %d (%s), config = %d\n",
	       r, libusb_error_name(r), cfg);

	if (!revorder) {
		mark("libusb_get_active_config_descriptor");
		r = libusb_get_active_config_descriptor(libusb_get_device(h), &cd);
		printf("  libusb_get_active_config_desc -> %d (%s)", r, libusb_error_name(r));
		if (r == 0) {
			printf(", bConfigurationValue = %u, bNumInterfaces = %u\n",
			       cd->bConfigurationValue, cd->bNumInterfaces);
			libusb_free_config_descriptor(cd);
		} else {
			printf("\n");
		}
	}

	if (recheck) {
		mark("libusb_get_active_config_descriptor (again)");
		r = libusb_get_active_config_descriptor(libusb_get_device(h), &cd);
		printf("  libusb_get_active_config_desc -> %d (%s)", r, libusb_error_name(r));
		if (r == 0) {
			printf(", bConfigurationValue = %u, bNumInterfaces = %u\n",
			       cd->bConfigurationValue, cd->bNumInterfaces);
			libusb_free_config_descriptor(cd);
			cd = NULL;
		} else {
			printf("\n");
		}
	}

	mark("teardown");
out:
	if (h)
		libusb_close(h);
	libusb_exit(ctx);
	close(fd);
	return 0;
}
