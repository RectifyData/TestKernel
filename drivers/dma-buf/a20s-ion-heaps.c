/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Legacy SDM450 DMA-heap userspace ABI, backed by the original ION
 * allocator. Preserve DMA mapping, accounting and exporter lifetime.
 */
#include <linux/cdev.h>
#include <linux/device.h>
#include <linux/dma-buf.h>
#include <linux/err.h>
#include <linux/file.h>
#include <linux/fs.h>
#include <linux/init.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/msm_ion.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <linux/compat.h>
#include <uapi/linux/dma-heap.h>

static dev_t heap_devt;
static struct cdev heap_cdev;
static struct class *heap_class;
static const char * const heap_names[] = { "system", "system-uncached" };

struct a20s_heap_client {
	struct ion_client *ion;
	unsigned int flags;
};

static int heap_open(struct inode *inode, struct file *file)
{
	struct a20s_heap_client *client;
	unsigned int minor = iminor(inode) - MINOR(heap_devt);

	if (minor >= ARRAY_SIZE(heap_names))
		return -ENODEV;
	client = kzalloc(sizeof(*client), GFP_KERNEL);
	if (!client)
		return -ENOMEM;
	client->ion = msm_ion_client_create(heap_names[minor]);
	if (IS_ERR_OR_NULL(client->ion)) {
		int err = client->ion ? PTR_ERR(client->ion) : -ENODEV;
		kfree(client);
		return err == -EPROBE_DEFER ? -EAGAIN : err;
	}
	client->flags = minor ? 0 : ION_FLAG_CACHED;
	file->private_data = client;
	return nonseekable_open(inode, file);
}

static int heap_release(struct inode *inode, struct file *file)
{
	struct a20s_heap_client *client = file->private_data;
	ion_client_destroy(client->ion);
	kfree(client);
	return 0;
}

static long heap_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct a20s_heap_client *client = file->private_data;
	struct dma_heap_allocation_data data;
	struct ion_handle *handle;
	struct dma_buf *dmabuf;
	void __user *user = (void __user *)arg;
	size_t len;
	int fd;

	if (cmd != DMA_HEAP_IOCTL_ALLOC)
		return -ENOTTY;
	if (copy_from_user(&data, user, sizeof(data)))
		return -EFAULT;
	/* Both heaps export read/write ION buffers. Reject mismatched flags. */
	if (data.fd || data.heap_flags ||
	    (data.fd_flags & ~(O_CLOEXEC | O_ACCMODE)) ||
	    (data.fd_flags & O_ACCMODE) != O_RDWR ||
	    !data.len || data.len > (u64)SIZE_MAX - (PAGE_SIZE - 1))
		return -EINVAL;
	len = PAGE_ALIGN((size_t)data.len);
	handle = ion_alloc(client->ion, len, PAGE_SIZE,
			   ION_HEAP(ION_SYSTEM_HEAP_ID), client->flags);
	if (IS_ERR_OR_NULL(handle))
		return handle ? PTR_ERR(handle) : -ENOMEM;
	dmabuf = ion_share_dma_buf(client->ion, handle);
	ion_free(client->ion, handle);
	if (IS_ERR_OR_NULL(dmabuf))
		return dmabuf ? PTR_ERR(dmabuf) : -ENOMEM;
	fd = get_unused_fd_flags(data.fd_flags);
	if (fd < 0) {
		dma_buf_put(dmabuf);
		return fd;
	}
	data.fd = fd;
	/* No installed descriptor is leaked if copying back fails. */
	if (copy_to_user(user, &data, sizeof(data))) {
		put_unused_fd(fd);
		dma_buf_put(dmabuf);
		return -EFAULT;
	}
	fd_install(fd, dmabuf->file);
	return 0;
}

#ifdef CONFIG_COMPAT
static long heap_compat_ioctl(struct file *file, unsigned int cmd,
			      unsigned long arg)
{
	return heap_ioctl(file, cmd, (unsigned long)compat_ptr(arg));
}
#endif

static const struct file_operations heap_fops = {
	.owner = THIS_MODULE,
	.open = heap_open,
	.release = heap_release,
	.unlocked_ioctl = heap_ioctl,
#ifdef CONFIG_COMPAT
	.compat_ioctl = heap_compat_ioctl,
#endif
	.llseek = no_llseek,
};

static char *heap_devnode(struct device *dev, umode_t *mode)
{
	if (mode)
		*mode = 0600;
	return kasprintf(GFP_KERNEL, "dma_heap/%s", dev_name(dev));
}

static int __init a20s_heaps_init(void)
{
	int ret, i;
	struct device *dev;

	ret = alloc_chrdev_region(&heap_devt, 0, ARRAY_SIZE(heap_names),
				  "dma_heap");
	if (ret)
		return ret;
	cdev_init(&heap_cdev, &heap_fops);
	heap_cdev.owner = THIS_MODULE;
	ret = cdev_add(&heap_cdev, heap_devt, ARRAY_SIZE(heap_names));
	if (ret)
		goto unregister;
	heap_class = class_create(THIS_MODULE, "dma_heap");
	if (IS_ERR(heap_class)) {
		ret = PTR_ERR(heap_class);
		goto del_cdev;
	}
	heap_class->devnode = heap_devnode;
	for (i = 0; i < ARRAY_SIZE(heap_names); i++) {
		dev = device_create(heap_class, NULL, heap_devt + i, NULL,
				    "%s", heap_names[i]);
		if (IS_ERR(dev)) {
			ret = PTR_ERR(dev);
			goto remove_devices;
		}
	}
	return 0;
remove_devices:
	while (i--)
		device_destroy(heap_class, heap_devt + i);
	class_destroy(heap_class);
del_cdev:
	cdev_del(&heap_cdev);
unregister:
	unregister_chrdev_region(heap_devt, ARRAY_SIZE(heap_names));
	return ret;
}
late_initcall(a20s_heaps_init);
