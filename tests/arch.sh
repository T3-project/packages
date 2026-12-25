#!/usr/bin/env bash
# Run only in a disposable Arch container, with the dry-run snapshot at /root/site.
set -euo pipefail
[[ $EUID == 0 && -f /root/site/arch/x86_64/t3.db && ${T3_DISPOSABLE:-} == yes ]]
cd /root
cp /etc/pacman.conf clean.conf
mkdir -p /tmp/mock
cat >/tmp/mock/curl <<'MOCK'
#!/bin/bash
set -eu
while [[ $1 != -o ]]; do shift; done
[[ $3 == https://t3-project.github.io/packages/* ]]
cp "/root/site/${3#https://t3-project.github.io/packages/}" "$2"
MOCK
chmod +x /tmp/mock/curl
install_repo() { PATH=/tmp/mock:$PATH bash /src/install.sh; }
reject() {
  if install_repo <<< "${2:-y}"; then echo "Unexpected success $1"; exit 1; fi
  cmp clean.conf /etc/pacman.conf
}
db=site/arch/x86_64/t3.db
mv "$db" "$db.off"
reject missing
mv "$db.off" "$db"
mv site/keys/t3.asc site/keys/real
gpg --homedir /etc/pacman.d/gnupg --armor --export "$(gpg --homedir /etc/pacman.d/gnupg --with-colons --list-keys | awk -F: '$1=="fpr" && !a++ {print $10}')" > site/keys/t3.asc
reject fingerprint
mv site/keys/real site/keys/t3.asc
cp "$db" "$db.orig"
mkdir -p tamper
bsdtar -xf "$db" -C tamper
sed -i '/^%PGPSIG%$/{n;s/^..../AAAA/;}' tamper/*/desc
(cd tamper && bsdtar -czf ../"$db" -- *)
reject signature
mv "$db.orig" "$db"
if ! pacman-key --list-keys EB2A222EDC43DDBF276A0DAF99BBEA16A5241423 >/dev/null 2>&1; then
  reject declined n
fi
install_repo <<< y
cp /etc/pacman.conf fresh
install_repo </dev/null
cmp fresh /etc/pacman.conf
# shellcheck disable=SC2016
grep -Fx 'Server = https://t3-project.github.io/packages/arch/$arch' fresh
[[ $(pacman-conf --repo-list | grep -Fxc t3) == 1 ]]

# Redirect only this container's Pacman to the snapshot via loopback.
python -m http.server 8091 --bind 127.0.0.1 --directory site >/tmp/server.log 2>&1 &
pid=$!
trap 'kill "$pid"' EXIT
sleep 1
use_local() { sed -i 's|https://t3-project.github.io/packages/|http://127.0.0.1:8091/|' /etc/pacman.conf; }
use_local
pacman -Syu rs-notes --noconfirm
pacman -Qk rs-notes
test -x /usr/bin/rs_notes
ldd /usr/bin/rs_notes | tee /tmp/libraries
! grep -q "not found" /tmp/libraries || exit 1
mkdir -p /home/test/notes /home/test/.local/share/dev.moc.notes
echo 'unchanged' >/home/test/notes/test.md
echo data >/home/test/.local/share/dev.moc.notes/test
pacman -R --noconfirm rs-notes
grep -Fx unchanged /home/test/notes/test.md
grep -Fx data /home/test/.local/share/dev.moc.notes/test

# A minimal older local package, without running application code.
mkdir -p lower/usr/bin
echo fixture >lower/usr/bin/rs_notes
cat >lower/.PKGINFO <<'META'
pkgname = rs-notes
pkgver = 0.1.7.1-1
pkgdesc = Old local fixture
arch = x86_64
size = 8
META
bsdtar --zstd -cf lower.pkg.tar.zst -C lower .PKGINFO usr
pacman -U --noconfirm lower.pkg.tar.zst
for domain in lehs-dev t3-project; do
  cp clean.conf /etc/pacman.conf
  cat >>/etc/pacman.conf <<CONF
[rs-notes]
SigLevel = Required DatabaseOptional
Server = https://$domain.github.io/rs_notes/\$arch
[options]
# preserve this
CONF
  cp /etc/pacman.conf old.conf
  install_repo <<< n
  cmp old.conf /etc/pacman.conf
  install_repo <<< y
  if pacman-conf --repo-list | grep -Fx rs-notes; then exit 1; fi
  grep -Fx '# preserve this' /etc/pacman.conf
  cp /etc/pacman.conf migrated.conf
  install_repo </dev/null
  cmp migrated.conf /etc/pacman.conf
  pacman -Q rs-notes | grep -Fx 'rs-notes 0.1.7.1-1'
done
use_local
pacman -Syu rs-notes --noconfirm
[[ $(pacman -Q rs-notes) == "$(pacman -Qp /fixture/*.zst)" ]]
pacman -Qk rs-notes
pacman -R --noconfirm rs-notes
grep -Fx unchanged /home/test/notes/test.md
grep -Fx data /home/test/.local/share/dev.moc.notes/test
