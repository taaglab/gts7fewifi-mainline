/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * s7fe-dmlinear: create one device-mapper "linear" device from whole block
 * devices, concatenated in the order given. Used by the SM-T733 BOOT initramfs
 * to join userdata + super + prism + cache into the root device.
 *
 *   s7fe-dmlinear NAME DEV [DEV...]
 *
 * Each DEV is mapped from its sector 0 for its full size. Creating the mapping
 * reads and writes nothing on the devices. Built static on the tablet:
 *   gcc -static -O2 -Wall -o s7fe-dmlinear s7fe-dmlinear.c
 */
#include <fcntl.h>
#include <linux/dm-ioctl.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>

#define MAXDEV 8
#define BUFSZ 16384

static void init_hdr(struct dm_ioctl *io, size_t size, const char *name)
{
	memset(io, 0, size);
	io->version[0] = DM_VERSION_MAJOR;
	io->version[1] = 0;
	io->version[2] = 0;
	io->data_size = size;
	io->data_start = sizeof(*io);
	strncpy(io->name, name, sizeof(io->name) - 1);
}

int main(int argc, char **argv)
{
	static uint64_t buf[BUFSZ / 8];
	struct dm_ioctl *io = (struct dm_ioctl *)buf;
	uint64_t start = 0;
	int ctl, i, n = argc - 2;

	if (argc < 3 || n > MAXDEV || strlen(argv[1]) >= DM_NAME_LEN) {
		fprintf(stderr, "usage: %s NAME DEV [DEV...] (max %d)\n", argv[0], MAXDEV);
		return 2;
	}
	ctl = open("/dev/mapper/control", O_RDWR);
	if (ctl < 0) {
		perror("/dev/mapper/control");
		return 1;
	}

	init_hdr(io, sizeof(*io), argv[1]);
	if (ioctl(ctl, DM_DEV_CREATE, io)) {
		perror("DM_DEV_CREATE");
		return 1;
	}

	init_hdr(io, BUFSZ, argv[1]);
	io->target_count = n;
	size_t off = sizeof(*io);
	for (i = 0; i < n; i++) {
		struct stat st;
		uint64_t bytes;
		int fd = open(argv[i + 2], O_RDONLY);

		if (fd < 0 || fstat(fd, &st) || !S_ISBLK(st.st_mode) ||
		    ioctl(fd, BLKGETSIZE64, &bytes) || bytes % 512) {
			fprintf(stderr, "%s: not a usable block device\n", argv[i + 2]);
			goto undo;
		}
		close(fd);

		struct dm_target_spec *sp = (struct dm_target_spec *)((char *)buf + off);
		char *params = (char *)(sp + 1);
		int len = snprintf(params, 64, "%u:%u 0", major(st.st_rdev), minor(st.st_rdev));
		size_t next = (sizeof(*sp) + len + 1 + 7) & ~(size_t)7;

		sp->sector_start = start;
		sp->length = bytes / 512;
		sp->status = 0;
		strcpy(sp->target_type, "linear");
		sp->next = next;
		printf("%s: %llu+%llu %s (%s)\n", argv[1], (unsigned long long)start,
		       (unsigned long long)sp->length, params, argv[i + 2]);
		start += sp->length;
		off += next;
		if (off + 128 > BUFSZ)
			goto undo;
	}
	if (ioctl(ctl, DM_TABLE_LOAD, io)) {
		perror("DM_TABLE_LOAD");
		goto undo;
	}

	init_hdr(io, sizeof(*io), argv[1]);
	if (ioctl(ctl, DM_DEV_SUSPEND, io)) { /* no DM_SUSPEND_FLAG: resume = activate */
		perror("DM_DEV_SUSPEND(resume)");
		goto undo;
	}
	printf("%s: active, %llu sectors, dm minor %u\n", argv[1],
	       (unsigned long long)start, minor(io->dev));
	return 0;

undo:
	init_hdr(io, sizeof(*io), argv[1]);
	ioctl(ctl, DM_DEV_REMOVE, io);
	return 1;
}
