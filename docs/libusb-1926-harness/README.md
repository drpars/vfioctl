# Harness for libusb #1925 / PR #1926

Two small programs that reproduce the defect and count what goes on the bus.
They produced the run logs in the parent directory.

- `wraptest.c` — opens a usbfs device node, hands the fd to
  `libusb_wrap_sys_device()`, then reports what libusb believes about the
  active configuration. It never claims an interface, never detaches a kernel
  driver, never resets the device and never sets a configuration.
- `ioctl_spy.c` — an `LD_PRELOAD` interposer that prints every `ioctl()` and
  `openat()`. `USBDEVFS_CONTROL` is the only usbfs ioctl on this path that puts
  a request on the bus, so the trace makes the transfer count checkable.

This is a **published snapshot**, pinned so it matches the logs beside it. It is
not a working copy and is not developed here.

## Build

Against a libusb tree already built in `<tree>/b`:

```sh
gcc -O1 -o wraptest wraptest.c \
    -I<tree>/libusb -L<tree>/b/libusb/.libs -lusb-1.0 \
    -Wl,-rpath,<tree>/b/libusb/.libs
gcc -O1 -shared -fPIC -o ioctl_spy.so ioctl_spy.c -ldl
```

`-Wl,-rpath` matters: it binds each binary to the tree it was built against, so
a patched and an unpatched run cannot silently use the same library. The logs
verify this with `ldd`.

## Run

```sh
LD_PRELOAD=./ioctl_spy.so ./wraptest /dev/bus/usb/BBB/DDD <sysfs-name> nodisc [revorder] [recheck]
```

- `nodisc` sets `LIBUSB_OPTION_NO_DEVICE_DISCOVERY`, the configuration
  `libusb_wrap_sys_device()` exists for. It also silences libusb's init-time
  sysfs scan, so any sysfs access seen afterwards belongs to the path under test.
- `revorder` asks for the config descriptor before `libusb_get_configuration()`.
- `recheck` asks for the descriptor a second time, after
  `libusb_get_configuration()` has run.

A node with no ACL needs root. `wraptest` falls back to `O_RDONLY` and says so
on its own output line; on a read-only fd every usbfs ioctl fails with `EPERM`
and the patch cannot take effect. In the published logs all ten runs report
`O_RDWR`.
