#!/usr/bin/env bash
set -euo pipefail
umask 077
base=https://t3-project.github.io/packages
pin=EB2A222EDC43DDBF276A0DAF99BBEA16A5241423
fail() { printf 'T3: %s\n' "$*" >&2; exit 1; }
confirm() {
  local answer
  read -r -p "$1 [y/N] " answer && [[ $answer == [yY] || $answer == yes ]]
}
root=()
if (( EUID )); then root=(sudo); fi
for tool in pacman pacman-key pacman-conf curl gpg bsdtar awk flock cmp vercmp "${root[@]}"; do
  command -v "$tool" >/dev/null || fail "Missing $tool"
done
grep -qx 'ID=arch' /etc/os-release && [[ $(uname -m) == x86_64 && $(pacman-conf Architecture) == x86_64 ]] ||
  fail 'Requires Arch Linux x86_64'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GNUPGHOME=$tmp
get() { curl --proto '=https' --proto-redir '=https' -fsSL --max-time 120 -o "$tmp/$2" "$base/$1"; }
get keys/t3.asc key
grep -q '^-----BEGIN PGP PUBLIC KEY BLOCK-----' "$tmp/key" || fail 'Expected public key'
info=$(gpg --batch --with-colons --show-keys "$tmp/key")
actual=$(awk -F: '
  $1=="sec" || $1=="ssb" {exit 1}
  $1=="pub" {if ($2 ~ /[erdi]/ || ($7 && $7 <= systime())) exit 1; primary=1}
  primary && $1=="fpr" {print $10; primary=0}' <<< "$info") || fail 'Unusable key'
[[ $actual == "$pin" ]] || fail 'Fingerprint mismatch'
printf 'T3 OpenPGP fingerprint  %s\n' "$pin"
gpg --batch --quiet --import "$tmp/key"
gpg --batch --armor --export "$pin" > "$tmp/public.asc"

# Check a real package and the signature embedded by repo-add before trusting the key.
get arch/x86_64/t3.db db
entries=$(bsdtar -tf "$tmp/db")
desc=$(awk '
  /^[a-z0-9][a-z0-9-]*-[0-9.]+-1\/desc$/ && !first {first=$0}
  /^rs-notes-[0-9.]+-1\/desc$/ {notes=$0; count++}
  END {if (count>1) exit 1; print (notes ? notes : first)}' <<< "$entries")
[[ $desc =~ ^([a-z0-9][a-z0-9-]*)-([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+-1)/desc$ ]] || fail 'Invalid package entry'
name=${BASH_REMATCH[1]}
version=${BASH_REMATCH[2]}
record=$(bsdtar -xOf "$tmp/db" "$desc")
field() { awk -v key="%$1%" '$0==key {getline; print}' <<< "$record"; }
file="$name-$version-x86_64.pkg.tar.zst"
[[ $(field NAME) == "$name" && $(field ARCH) == x86_64 && $(field VERSION) == "$version" &&
   $(field FILENAME) == "$file" ]] || fail 'Invalid database'
get "arch/x86_64/$file" package
[[ $(field SHA256SUM) == "$(sha256sum < "$tmp/package" | cut -d' ' -f1)" ]] || fail 'Checksum mismatch'
field PGPSIG | base64 -d > "$tmp/signature"
gpg --batch --verify "$tmp/signature" "$tmp/package"
[[ $(pacman -Qp "$tmp/package") == "$name $version" ]] || fail 'Invalid package'

conf=/etc/pacman.conf
[[ -f $conf && ! -L $conf ]] || fail 'Expected a regular pacman.conf'
cp "$conf" "$tmp/original"
repos=$(pacman-conf --repo-list)
migrate=no
if grep -Fxq rs-notes <<< "$repos"; then
  [[ $name == rs-notes ]] || fail 'T3 does not provide rs-notes'
  old=$(pacman-conf -r rs-notes Server)
  [[ $old == https://lehs-dev.github.io/rs_notes/x86_64 ||
     $old == https://t3-project.github.io/rs_notes/x86_64 ]] || fail 'Custom rs-notes server. Review manually.'
  if installed=$(pacman -Q rs-notes 2>/dev/null); then
    [[ $(vercmp "$version" "${installed#* }") != -1 ]] || fail 'T3 version is older than installed package'
  fi
  confirm 'Switch [rs-notes] to [t3]?' || { echo 'No changes.'; exit 0; }
  migrate=yes
fi

# Only transform a recognized top-level section. Never edit included files.
transform() {
  awk -v migrate="$migrate" '
    /^[[:space:]]*\[/ {
      legacy = /^[[:space:]]*\[rs-notes\][[:space:]]*(#.*)?$/
      if (legacy) count++
    }
    {if (legacy && migrate=="yes") print "# T3 migration " $0; else print}
    END {if (migrate=="yes" && count!=1) exit 1}' "$conf"
  if ! grep -Fxq t3 <<< "$repos"; then
    cat <<'REPO'

[t3]
SigLevel = Required DatabaseOptional
Server = https://t3-project.github.io/packages/arch/$arch
REPO
  fi
}
transform > "$tmp/proposed"
check_config() {
  local list
  list=$(pacman-conf --config "$1" --repo-list) || return 1
  [[ $(grep -Fxc t3 <<< "$list") == 1 ]] &&
    ! grep -Fxq rs-notes <<< "$list" &&
    [[ $(pacman-conf --config "$1" -r t3 Server) == "$base/arch/x86_64" &&
       $(pacman-conf --config "$1" -r t3 SigLevel) == $'PackageRequired\nPackageTrustedOnly\nDatabaseOptional\nDatabaseTrustedOnly' ]]
}
check_config "$tmp/proposed" || fail 'Conflicting or included repository. Check pacman.conf manually.'
keyring=$(pacman-conf GPGDir)
trusted() {
  "$@" gpg --batch --no-auto-check-trustdb --lock-never --no-permission-warning \
    --homedir "$keyring" --with-colons --list-keys "$pin" 2>/dev/null |
    awk -F: -v pin="$pin" '$1=="pub"{valid=($2=="f" || $2=="u")} valid && $1=="fpr"{ok=($10==pin); valid=0} END{exit !ok}'
}
if ! trusted; then
  if (( EUID )); then sudo -v || fail 'Cannot access Pacman keyring via sudo'; fi
  if ! trusted "${root[@]}"; then
    confirm 'Trust this fingerprint for package signing?' || fail 'Trust declined'
    "${root[@]}" pacman-key --add "$tmp/public.asc"
    "${root[@]}" pacman-key --lsign-key "$pin"
    trusted "${root[@]}" || fail 'Key is not fully trusted'
  fi
fi
if ! cmp -s "$conf" "$tmp/proposed"; then
  if (( EUID )); then sudo -v || fail 'Cannot update pacman.conf via sudo'; fi
  # Lock, compare against the original, and replace atomically on the same filesystem.
  "${root[@]}" bash -eu -s -- "$tmp/original" "$tmp/proposed" <<'ROOT'
conf=/etc/pacman.conf
exec 9>/run/t3-install.lock
flock -n 9
cmp -s "$conf" "$1" || { echo 'Configuration changed. Retry.' >&2; exit 1; }
backup=$(mktemp /etc/pacman.conf.t3-backup.XXXXXXXX)
cp -p "$conf" "$backup"
echo "Backup $backup"
stage=$(mktemp /etc/.pacman-t3.XXXXXXXX)
trap 'rm -f "$stage"' EXIT
cp -p "$conf" "$stage"
cat "$2" > "$stage"
pacman-conf --config "$stage" --repo-list >/dev/null
mv -fT "$stage" "$conf"
if ! pacman-conf -r t3 Server | grep -Fxq 'https://t3-project.github.io/packages/arch/x86_64'; then
  cp -p "$backup" "$stage"
  mv -fT "$stage" "$conf"
  exit 1
fi
ROOT
fi
echo 'T3 configured. To install, run sudo pacman -Syu rs-notes'
