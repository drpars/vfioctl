/* ioctl_spy — LD_PRELOAD interposer that reports every ioctl() and every
 * openat() a process makes, decoding the usbfs ioctl encoding.
 *
 * Purpose: answer "does this code path put a request on the bus?" without
 * strace, without root and without touching the system. USBDEVFS_CONTROL is
 * _IOWR('U', 0, struct usbdevfs_ctrltransfer) — type 'U', nr 0 — and is the
 * only usbfs ioctl that generates bus traffic on the path under test.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <fcntl.h>
#include <string.h>
#include <asm/ioctl.h>
#include <dirent.h>

static int (*real_ioctl)(int, unsigned long, ...);
static int (*real_openat)(int, const char *, int, ...);

int ioctl(int fd, unsigned long request, ...)
{
	va_list ap;
	void *arg;
	unsigned type = _IOC_TYPE(request);
	unsigned nr = _IOC_NR(request);

	if (!real_ioctl)
		real_ioctl = dlsym(RTLD_NEXT, "ioctl");

	va_start(ap, request);
	arg = va_arg(ap, void *);
	va_end(ap);

	if (type == 'U')
		fprintf(stderr, "[spy] ioctl fd=%d USBDEVFS nr=%u size=%u%s\n",
			fd, nr, _IOC_SIZE(request),
			nr == 0 ? "   <-- CONTROL TRANSFER (goes on the bus)" : "");
	else
		fprintf(stderr, "[spy] ioctl fd=%d type='%c' nr=%u\n", fd,
			type ? (char)type : '?', nr);

	return real_ioctl(fd, request, arg);
}

static void note_path(const char *fn, const char *pathname)
{
	if (!pathname)
		return;
	if (!strncmp(pathname, "/sys/", 5) || !strncmp(pathname, "/dev/bus/usb", 12))
		fprintf(stderr, "[spy] %s %s\n", fn, pathname);
}

int openat(int dirfd, const char *pathname, int flags, ...)
{
	va_list ap;
	mode_t mode = 0;

	if (!real_openat)
		real_openat = dlsym(RTLD_NEXT, "openat");

	if (flags & O_CREAT) {
		va_start(ap, flags);
		mode = va_arg(ap, mode_t);
		va_end(ap);
	}

	note_path("openat", pathname);

	return real_openat(dirfd, pathname, flags, mode);
}

/* libusb calls open(), not openat() — hooking only openat() catches nothing.
 * open64 is the same entry point under _FILE_OFFSET_BITS=64. */
static int (*real_open)(const char *, int, ...);
static int (*real_open64)(const char *, int, ...);

int open(const char *pathname, int flags, ...)
{
	va_list ap;
	mode_t mode = 0;

	if (!real_open)
		real_open = dlsym(RTLD_NEXT, "open");

	if (flags & O_CREAT) {
		va_start(ap, flags);
		mode = va_arg(ap, mode_t);
		va_end(ap);
	}

	note_path("open", pathname);

	return real_open(pathname, flags, mode);
}

int open64(const char *pathname, int flags, ...)
{
	va_list ap;
	mode_t mode = 0;

	if (!real_open64)
		real_open64 = dlsym(RTLD_NEXT, "open64");

	if (flags & O_CREAT) {
		va_start(ap, flags);
		mode = va_arg(ap, mode_t);
		va_end(ap);
	}

	note_path("open64", pathname);

	return real_open64(pathname, flags, mode);
}

/* opendir/readdir are how the file already walks SYSFS_DEVICE_PATH, so a
 * sysfs scan must be visible too, not only single-file opens. */
DIR *opendir(const char *name)
{
	static DIR *(*real_opendir)(const char *);

	if (!real_opendir)
		real_opendir = dlsym(RTLD_NEXT, "opendir");

	note_path("opendir", name);

	return real_opendir(name);
}

/* The v3+ patch resolves the wrapped fd via readlink("/sys/dev/char/M:m") —
 * without this interposer that step is invisible and the trace shows only
 * the final bConfigurationValue open, hiding the mechanism under test. */
#include <sys/types.h>

ssize_t readlink(const char *pathname, char *buf, size_t bufsiz)
{
	static ssize_t (*real_readlink)(const char *, char *, size_t);
	ssize_t r;

	if (!real_readlink)
		real_readlink = dlsym(RTLD_NEXT, "readlink");

	r = real_readlink(pathname, buf, bufsiz);

	if (pathname && !strncmp(pathname, "/sys/", 5)) {
		if (r >= 0)
			fprintf(stderr, "[spy] readlink %s -> %.*s\n",
				pathname, (int)r, buf);
		else
			fprintf(stderr, "[spy] readlink %s -> FAILED\n", pathname);
	}

	return r;
}
