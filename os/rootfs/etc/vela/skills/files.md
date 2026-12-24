# files-and-system
- Rootfs is read-only squashfs. Writable: /run (tmpfs), /root (tmpfs).
- Convo log: /run/vela-convo.log. Agent log: /run/vela-agent/agent.log. Vault: /etc/vela/vault.bin (device-bound).
- SSH/tailscale: ssh root@<name of this phone in the tailnet>. Kernel 6.11.3 sdm670-mainline.
- /var/vault: LUKS2-encrypted 49 GB userdata partition (mmcblk0p72, aes-xts-plain64/argon2id,
  device-bound sealed keyfile /etc/vela/luks.key decrypted at boot by init via ai-runtimed
  vault-open). Mounted at /var/vault; /var/vela/{Pictures,Notes,maps,img} are symlinks into it.
  cryptsetup runtime lives in /var/vela/sysroot (Alpine musl: LD_LIBRARY_PATH=/var/vela/sysroot/lib:/var/vela/sysroot/usr/lib).
- Permissions: /var/vela/settings allow_shell / allow_camera / allow_location (0 denies tool/device);
  Settings screen toggles them.
