// Checks etc/polkit-1/rules.d/50-astrid.rules: node check-polkit.js [RULES]
const rules = []; const polkit = { addRule: f => rules.push(f), Result: { YES: 'yes', AUTH_ADMIN: 'ask' } }
eval(require('fs').readFileSync(process.argv[2] ?? __dirname + '/../etc/polkit-1/rules.d/50-astrid.rules', 'utf8'))
const who = (o = {}) => ({ local: true, active: true, isInGroup: g => g === 'wheel', ...o })
const is = (id, s = who()) => { for (const r of rules) { const a = r({ id: 'org.freedesktop.' + id }, s); if (a) return a } return '-' }        // -: as the package says
const want = {
    ask: 'Flatpak.app-install Flatpak.runtime-uninstall Flatpak.install-bundle Flatpak.configure-remote fwupd.update-internal fwupd.update-internal-trusted fwupd.update-hotplug-trusted systemd1.manage-units hostname1.set-hostname machine1.host-shell login1.reboot-ignore-inhibit udisks2.filesystem-mount-system udisks2.open-device NetworkManager.settings.modify.hostname packagekit.package-install',
    yes: 'login1.reboot login1.reboot-multiple-sessions login1.suspend login1.power-off NetworkManager.network-control NetworkManager.settings.modify.system NetworkManager.enable-disable-wifi NetworkManager.wifi.scan',
    '-': 'Flatpak.app-update Flatpak.modify-repo fwupd.refresh-remote fwupd.verify udisks2.filesystem-mount udisks2.modify-device udisks2.eject-media login1.set-reboot-to-boot-loader-entry login1.inhibit-block-shutdown machine1.register-machine NetworkManager.reload-x' }
for (const [a, ids] of Object.entries(want)) for (const id of ids.split(' ')) if (is(id) !== a) throw Error(`${id}: ${is(id)}, not ${a}`)
for (const [id, s] of [['login1.reboot', { active: false }], ['NetworkManager.network-control', { local: false }], ['fwupd.update-internal-trusted', { isInGroup: () => false }]]) if (is(id, who(s)) !== '-') throw Error(id + ' for somebody else')
console.log('polkit ok')
