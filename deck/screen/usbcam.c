// Reads the pictures of a USB camera through the file Android opened for us. Android's own Java interface has everything for this but the last step, transfers at a fixed rate.
#include <errno.h>
#include <jni.h>
#include <linux/usbdevice_fs.h>
#include <poll.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
enum { URBS = 16, PACKS = 16, // small ones: after weeks without a restart the projector has no large pieces of memory left
       ROOM = 6 << 20 };

static void hand_over(JNIEnv *e, jobject me, jmethodID m, unsigned char *b, int n) { jbyteArray a = (*e)->NewByteArray(e, n); if (!a) return; (*e)->SetByteArrayRegion(e, a, 0, n, (jbyte *)b); (*e)->CallVoidMethod(e, me, m, a); (*e)->DeleteLocalRef(e, a); }

JNIEXPORT void JNICALL Java_astrid_screen_Main_stream(JNIEnv *e, jobject me, jint fd, jint ep, jint packet) {
    jclass c = (*e)->GetObjectClass(e, me); jmethodID m = (*e)->GetMethodID(e, c, "frame", "([B)V"); jfieldID run = (*e)->GetFieldID(e, c, "run", "Z");
    struct usbdevfs_urb *u[URBS]; unsigned char *pic = malloc(ROOM); int have = 0, side = -1, bad = 0, out = 0, why = 0, turns = 0, full = 0, wrong = 0, last = 0, sent = 0; jmethodID tale = (*e)->GetMethodID(e, c, "tale", "(IIIIIII)V");
    for (int i = 0; i < URBS; i++) {
        u[i] = calloc(1, sizeof **u + PACKS * sizeof(struct usbdevfs_iso_packet_desc)); u[i]->type = USBDEVFS_URB_TYPE_ISO; u[i]->endpoint = ep; u[i]->flags = USBDEVFS_URB_ISO_ASAP; u[i]->buffer = malloc(PACKS * packet); u[i]->buffer_length = PACKS * packet; u[i]->number_of_packets = PACKS;
        for (int k = 0; k < PACKS; k++) u[i]->iso_frame_desc[k].length = packet;
        if (!ioctl(fd, USBDEVFS_SUBMITURB, u[i])) out++; else why = errno;
    }
    (*e)->CallVoidMethod(e, me, tale, out, why, turns, full, wrong, last, sent);
    while (out > 0 && (*e)->GetBooleanField(e, me, run)) {
        struct pollfd p = {fd, POLLOUT, 0}; if (poll(&p, 1, 200) <= 0) { if (++turns % 10 == 0) (*e)->CallVoidMethod(e, me, tale, out, why, turns, full, wrong, last, sent); continue; } if (p.revents & (POLLHUP | POLLERR)) break; // unplugged
        struct usbdevfs_urb *d; if (ioctl(fd, USBDEVFS_REAPURBNDELAY, &d)) { if (errno == EAGAIN) continue; break; }
        for (int k = 0; k < PACKS; k++) {
            struct usbdevfs_iso_packet_desc *q = &d->iso_frame_desc[k]; unsigned char *b = (unsigned char *)d->buffer + k * packet; int n = q->actual_length;
            if (q->status) { bad = 1; wrong++; last = q->status; continue; } if (n > 12) full++; if (n < 2 || b[0] < 2 || b[0] > n) continue;
            if (side >= 0 && (b[1] & 1) != side) { if (have && !bad) { hand_over(e, me, m, pic, have); sent++; } have = bad = 0; } // the frame bit turned: a new picture
            side = b[1] & 1; if (b[1] & 0x40) bad = 1; n -= b[0]; if (have + n <= ROOM) { memcpy(pic + have, b + b[0], n); have += n; } else bad = 1;
        }
        if (ioctl(fd, USBDEVFS_SUBMITURB, d)) { out--; why = errno; } if (++turns % 100 == 0) (*e)->CallVoidMethod(e, me, tale, out, why, turns, full, wrong, last, sent);
    }
    for (int i = 0; i < URBS; i++) ioctl(fd, USBDEVFS_DISCARDURB, u[i]);
    for (int i = 0; i < 50 && out > 0; i++) { struct usbdevfs_urb *d; if (!ioctl(fd, USBDEVFS_REAPURBNDELAY, &d)) out--; else if (errno == EAGAIN) poll(0, 0, 10); else break; }
    if (out <= 0) for (int i = 0; i < URBS; i++) { free(u[i]->buffer); free(u[i]); } // otherwise the kernel may still write there
    free(pic);
}
JNIEXPORT jint JNICALL Java_astrid_screen_Main_giveBack(JNIEnv *e, jobject me, jint fd, jint face) { struct usbdevfs_ioctl i = {face, USBDEVFS_CONNECT, 0}; return ioctl(fd, USBDEVFS_IOCTL, &i) < 0 ? errno : 0; } // the projector's own programs get their camera back
