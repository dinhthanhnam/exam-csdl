#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -ne 0 || -z ${SUDO_USER:-} || $SUDO_USER == root ]]; then
  echo 'Run with sudo from your normal user account.' >&2
  exit 1
fi
export DEBIAN_FRONTEND=noninteractive
# Scope this operation to Ubuntu's signed repository. Unrelated third-party
# sources (for example an expired Cloudflare signing key) must not block setup.
apt_ubuntu=(apt-get -o Dir::Etc::sourcelist=/etc/apt/sources.list.d/ubuntu.sources -o Dir::Etc::sourceparts=-)
"${apt_ubuntu[@]}" update
"${apt_ubuntu[@]}" install -y qemu-kvm libvirt-daemon-system libvirt-clients virtinst \
  cloud-image-utils curl ca-certificates python3-yaml postgresql-client-16
systemctl enable --now libvirtd
usermod -aG libvirt,kvm "$SUDO_USER"
# pgbench is shipped in Ubuntu's server package. Extract only this client binary;
# do not install or start a second PostgreSQL server on the host.
work_dir=$(mktemp -d)
trap 'rm -rf -- "$work_dir"' EXIT
chmod 755 "$work_dir"
(
  cd "$work_dir"
  "${apt_ubuntu[@]}" download postgresql-16
  dpkg-deb -x ./postgresql-16_*.deb extracted
  install -m 755 extracted/usr/lib/postgresql/16/bin/pgbench /usr/local/bin/pgbench
)
pgbench --version
echo 'Host ready. The deployment can continue using the libvirt group.'
