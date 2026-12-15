// USB serial bridge for Android: exposes a CDC-ACM adapter (the SO-101's CH343) as a pty.
//
// Android only lets apps reach a USB device through a file descriptor that `termux-usb`
// hands over, never through /dev/ttyACM*. This bridge drives the adapter over libusb from
// that descriptor and copies the bytes to and from a pty, which lucy_host finds at
// /tmp/lucy_serial. Build and run it in Termux, see docs/INSTALL_ANDROID.md.
//
//   termux-usb -r -e "usb_serial_bridge <link> <baud>" /dev/bus/usb/BBB/DDD

#include <errno.h>
#include <libusb-1.0/libusb.h>
#include <pthread.h>
#include <pty.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <unistd.h>

#define CDC_COMM_CLASS 0x02
#define CDC_DATA_CLASS 0x0a
#define SET_LINE_CODING 0x20
#define SET_CONTROL_LINE_STATE 0x22
#define USB_TIMEOUT_MS 1000

static libusb_device_handle *usb;
static int pty_master;
static unsigned char ep_in, ep_out;
static const char *link_path;
static char serial_path[512];  // <link>.serial: the adapter's USB iSerial, for Lucy

// The pty goes away with this process: lucy_host sees the adapter as unplugged.
static void die(const char *what, const char *why) {
    fprintf(stderr, "%s: %s\n", what, why);
    unlink(link_path);
    unlink(serial_path);
    _exit(1);
}

static void *usb_to_pty(void *arg) {
    (void)arg;
    unsigned char buf[512];
    for (;;) {
        int n = 0;
        int r = libusb_bulk_transfer(usb, ep_in, buf, sizeof buf, &n, 100);
        if (r != 0 && r != LIBUSB_ERROR_TIMEOUT) die("usb read", libusb_error_name(r));
        for (int off = 0; off < n;) {
            ssize_t w = write(pty_master, buf + off, n - off);
            if (w < 0 && errno != EINTR) die("pty write", strerror(errno));
            off += w > 0 ? w : 0;
        }
    }
}

static void pty_to_usb(void) {
    unsigned char buf[512];
    for (;;) {
        ssize_t n = read(pty_master, buf, sizeof buf);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) die("pty read", strerror(errno));
        int sent = 0;
        int r = libusb_bulk_transfer(usb, ep_out, buf, (int)n, &sent, USB_TIMEOUT_MS);
        if (r != 0) die("usb write", libusb_error_name(r));
    }
}

static int find_interfaces(int *comm, int *data) {
    struct libusb_config_descriptor *cfg;
    if (libusb_get_active_config_descriptor(libusb_get_device(usb), &cfg) != 0) return -1;
    *comm = *data = -1;
    for (int i = 0; i < cfg->bNumInterfaces; i++) {
        const struct libusb_interface_descriptor *alt = &cfg->interface[i].altsetting[0];
        if (alt->bInterfaceClass == CDC_COMM_CLASS) *comm = alt->bInterfaceNumber;
        if (alt->bInterfaceClass != CDC_DATA_CLASS) continue;
        *data = alt->bInterfaceNumber;
        for (int e = 0; e < alt->bNumEndpoints; e++) {
            const struct libusb_endpoint_descriptor *ep = &alt->endpoint[e];
            if ((ep->bmAttributes & 0x03) != LIBUSB_TRANSFER_TYPE_BULK) continue;
            if (ep->bEndpointAddress & LIBUSB_ENDPOINT_IN) ep_in = ep->bEndpointAddress;
            else ep_out = ep->bEndpointAddress;
        }
    }
    libusb_free_config_descriptor(cfg);
    return (*comm < 0 || *data < 0 || !ep_in || !ep_out) ? -1 : 0;
}

static int claim(int iface) {
    libusb_detach_kernel_driver(usb, iface);  // Android's cdc_acm may hold it; failure is fine.
    int r = libusb_claim_interface(usb, iface);
    if (r != 0) fprintf(stderr, "claim interface %d: %s\n", iface, libusb_error_name(r));
    return r;
}

int main(int argc, char **argv) {
    // termux-usb appends the device descriptor as the last argument.
    if (argc != 4) {
        fprintf(stderr, "usage: %s <pty link> <baud> <usb fd>\n", argv[0]);
        return 2;
    }
    link_path = argv[1];
    unsigned baud = (unsigned)strtoul(argv[2], NULL, 10);
    int fd = atoi(argv[3]);

    libusb_context *ctx;
    libusb_set_option(NULL, LIBUSB_OPTION_NO_DEVICE_DISCOVERY);
    if (libusb_init(&ctx) != 0 || libusb_wrap_sys_device(ctx, (intptr_t)fd, &usb) != 0) {
        fprintf(stderr, "cannot open the USB descriptor %d\n", fd);
        return 1;
    }
    int comm, data;
    if (find_interfaces(&comm, &data) != 0) {
        fprintf(stderr, "not a CDC-ACM serial adapter\n");
        return 1;
    }
    if (claim(comm) != 0 || claim(data) != 0) return 1;

    unsigned char coding[7] = {baud, baud >> 8, baud >> 16, baud >> 24, 0, 0, 8};  // 8N1
    if (libusb_control_transfer(usb, 0x21, SET_LINE_CODING, 0, comm, coding, sizeof coding,
                                USB_TIMEOUT_MS) < 0 ||
        libusb_control_transfer(usb, 0x21, SET_CONTROL_LINE_STATE, 0x03, comm, NULL, 0,
                                USB_TIMEOUT_MS) < 0) {
        fprintf(stderr, "cannot set %u baud 8N1\n", baud);
        return 1;
    }

    int slave;  // kept open so the master never reads EIO between lucy_host reconnects
    char name[64];
    if (openpty(&pty_master, &slave, name, NULL, NULL) != 0) {
        perror("openpty");
        return 1;
    }
    struct termios raw;
    tcgetattr(slave, &raw);
    cfmakeraw(&raw);
    tcsetattr(slave, TCSANOW, &raw);

    // The pty has no USB descriptor: hand Lucy the adapter's serial number beside the link.
    unsigned char serial[128] = "";
    struct libusb_device_descriptor desc;
    if (libusb_get_device_descriptor(libusb_get_device(usb), &desc) == 0 && desc.iSerialNumber)
        libusb_get_string_descriptor_ascii(usb, desc.iSerialNumber, serial, sizeof serial);
    snprintf(serial_path, sizeof serial_path, "%s.serial", link_path);
    FILE *f = fopen(serial_path, "w");
    if (!f || fputs((const char *)serial, f) < 0 || fclose(f) != 0) {
        perror(serial_path);
        return 1;
    }

    unlink(link_path);
    if (symlink(name, link_path) != 0) {
        perror("symlink");
        return 1;
    }
    printf("%u baud adapter %s on %s, linked at %s\n", baud, serial, name, link_path);
    fflush(stdout);

    pthread_t reader;
    pthread_create(&reader, NULL, usb_to_pty, NULL);
    pty_to_usb();
}
