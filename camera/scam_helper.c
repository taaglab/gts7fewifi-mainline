// SPDX-License-Identifier: GPL-2.0
// SCAM 2 helper: fast pixel work on the camera's RGBX frames (bytes R,G,B,X).
// Build: gcc -O3 -march=armv8.2-a -shared -fPIC -o libscam2.so scam_helper.c
#include <stdint.h>
#include <string.h>

/*
 * Crop (cx, cy, cw, ch) out of src and scale it to dw x dh into dst (packed RGBX).
 * Each output pixel averages a 2x2 block at the mapped position: cheap, and enough
 * filtering to avoid shimmering when a 3272-wide frame is shown ~1280 wide.
 */
void scam_scale_rgbx(const uint8_t *src, int sw, int sh, int sstride,
		     int cx, int cy, int cw, int ch,
		     uint8_t *dst, int dw, int dh)
{
	uint32_t fx = ((uint32_t)cw << 16) / (uint32_t)dw;
	uint32_t fy = ((uint32_t)ch << 16) / (uint32_t)dh;

	for (int y = 0; y < dh; y++) {
		int sy = cy + (int)(((uint32_t)y * fy) >> 16);
		int sy1 = sy + 1 < sh ? sy + 1 : sy;
		const uint8_t *r0 = src + (size_t)sy * sstride;
		const uint8_t *r1 = src + (size_t)sy1 * sstride;
		uint8_t *o = dst + (size_t)y * dw * 4;

		for (int x = 0; x < dw; x++) {
			int sx = cx + (int)(((uint32_t)x * fx) >> 16);
			int sx1 = sx + 1 < sw ? sx + 1 : sx;
			const uint8_t *a = r0 + sx * 4, *b = r0 + sx1 * 4;
			const uint8_t *c = r1 + sx * 4, *d = r1 + sx1 * 4;

			o[0] = (uint8_t)((a[0] + b[0] + c[0] + d[0] + 2) >> 2);
			o[1] = (uint8_t)((a[1] + b[1] + c[1] + d[1] + 2) >> 2);
			o[2] = (uint8_t)((a[2] + b[2] + c[2] + d[2] + 2) >> 2);
			o[3] = 255;
			o += 4;
		}
	}
}

/* Copy rows of a strided frame into a packed buffer (for the video encoder). */
void scam_pack_rgbx(const uint8_t *src, int w, int h, int sstride, uint8_t *dst)
{
	for (int y = 0; y < h; y++)
		memcpy(dst + (size_t)y * w * 4, src + (size_t)y * sstride, (size_t)w * 4);
}

/*
 * Focus metric for contrast autofocus: average the green channel over 4x4 blocks
 * inside the region (x0, y0, rw, rh) - which suppresses sensor noise at high gain -
 * then sum the squared horizontal and vertical differences between blocks.
 * At most 256 x 256 blocks are used (the region is subsampled beyond that).
 */
uint64_t scam_focus_metric(const uint8_t *src, int w, int h, int stride,
			   int x0, int y0, int rw, int rh)
{
	static uint32_t g[256 * 256];
	int bw, bh, sx, sy;
	uint64_t e = 0;

	if (x0 < 0) x0 = 0;
	if (y0 < 0) y0 = 0;
	if (x0 + rw > w) rw = w - x0;
	if (y0 + rh > h) rh = h - y0;
	bw = rw / 4; bh = rh / 4;
	sx = bw > 256 ? (bw + 255) / 256 : 1;
	sy = bh > 256 ? (bh + 255) / 256 : 1;
	bw /= sx; bh /= sy;
	if (bw < 2 || bh < 2)
		return 0;

	for (int by = 0; by < bh; by++) {
		for (int bx = 0; bx < bw; bx++) {
			const uint8_t *p = src + (size_t)(y0 + by * sy * 4) * stride + (size_t)(x0 + bx * sx * 4) * 4 + 1;
			uint32_t s = 0;
			for (int k = 0; k < 4; k++, p += stride)
				s += p[0] + p[4] + p[8] + p[12];
			g[by * bw + bx] = s;
		}
	}
	for (int by = 0; by + 1 < bh; by++) {
		for (int bx = 0; bx + 1 < bw; bx++) {
			int64_t a = g[by * bw + bx];
			int64_t dx = (int64_t)g[by * bw + bx + 1] - a;
			int64_t dy = (int64_t)g[(by + 1) * bw + bx] - a;
			e += (uint64_t)(dx * dx + dy * dy);
		}
	}
	return e;
}
