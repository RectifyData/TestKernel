/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __EROFS_LZ4_PARTIAL_H
#define __EROFS_LZ4_PARTIAL_H
#include <linux/types.h>
int erofs_lz4_decompress_safe_partial(const u8 *src, u8 *dst,
	int compressedSize, int targetOutputSize, int dstCapacity);
#endif
