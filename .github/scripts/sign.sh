#!/usr/bin/env bash
# Run on the trusted host after offline validation, never inside the archive parser.
set +x
set -euo pipefail
: "${ARCH_GPG_PRIVATE_KEY:?Missing signing key}" "${ARCH_GPG_PASSPHRASE:?Missing passphrase}"
key=$ARCH_GPG_PRIVATE_KEY
passphrase=$ARCH_GPG_PASSPHRASE
unset ARCH_GPG_PRIVATE_KEY ARCH_GPG_PASSPHRASE
umask 077
GNUPGHOME=$(mktemp -d)
export GNUPGHOME
trap 'gpgconf --kill gpg-agent || true; rm -rf "$GNUPGHOME"' EXIT
pin=EB2A222EDC43DDBF276A0DAF99BBEA16A5241423
printf '%s\n' "$key" | gpg --batch --quiet --import 2>/dev/null
unset key
fingerprint=$(gpg --batch --with-colons --list-secret-keys | awk -F: '
  $1=="sec" {primary=1; if ($2 ~ /[redi]/) exit 1}
  primary && $1=="fpr" {print $10; primary=0}')
[[ $fingerprint == "$pin" ]] || { echo 'Unexpected signing key'; exit 1; }
for pkg in work/*.pkg.tar.zst; do
  [[ -f $pkg && ! -L $pkg ]]
  if [[ ! -e $pkg.sig ]]; then
    printf '%s\n' "$passphrase" | gpg --batch --pinentry-mode loopback --passphrase-fd 0 \
      --local-user "$pin" --detach-sign "$pkg"
    chmod 644 "$pkg.sig"
    gpg --batch --verify "$pkg.sig" "$pkg"
  fi
done
unset passphrase
