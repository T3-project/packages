FROM archlinux:base@sha256:4d20337386fe97f8da4f9815250ea19adbb813db31a8e2cf47d9c8dceefd6c7b
RUN pacman -Syu --needed --noconfirm pacman gnupg diffutils coreutils libarchive zstd python gawk curl util-linux && \
    pacman -Qo pacman pacman-key pacman-conf repo-add vercmp gpg gpgv cmp sha256sum base64 bsdtar zstd python awk curl flock
WORKDIR /src
