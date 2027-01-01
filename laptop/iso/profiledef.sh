#!/usr/bin/env bash
# shellcheck disable=SC2034
iso_name=astrid-os
iso_label="ASTRID_$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y%m)"
iso_publisher="Astrid OS <https://github.com/ankurCES/astrid-os>"
iso_application="Astrid OS for laptops: start from the stick, and install"
iso_version=$(date --date="@${SOURCE_DATE_EPOCH:-$(date +%s)}" +%Y.%m.%d)
install_dir=arch
buildmodes=(iso)
bootmodes=(uefi.systemd-boot)
arch=x86_64
pacman_conf=pacman.conf
airootfs_image_type=squashfs
airootfs_image_tool_options=(-comp zstd -Xcompression-level 15 -b 1M)
file_permissions=([/etc/shadow]=0:0:400 [/root]=0:0:750 [/root/.ssh]=0:0:700 [/root/.ssh/authorized_keys]=0:0:600 [/usr/local/bin/astrid-install]=0:0:755)
