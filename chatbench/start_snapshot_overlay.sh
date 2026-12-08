#!/usr/bin/env bash
set -euo pipefail
domain=exam-csdl-db
volume=${1:?Pass the unique volume name}
[[ $volume =~ ^[a-zA-Z0-9_-]+\.qcow2$ ]]
group=()
if ! id -nG | tr ' ' '\n' | grep -qx libvirt; then
  group=(sg libvirt -c)
fi
v() {
  if (( ${#group[@]} )); then
    local command
    printf -v command '%q ' virsh -c qemu:///system "$@"
    "${group[@]}" "$command"
  else
    virsh -c qemu:///system "$@"
  fi
}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
v snapshot-dumpxml "$domain" heavy-baseline-a > "$work/snapshot.xml"
v dumpxml "$domain" --inactive > "$work/old.xml"
base=$(python3 - "$work/snapshot.xml" <<'PY'
import sys, xml.etree.ElementTree as ET
xml = ET.parse(sys.argv[1])
disk = next(d for d in xml.findall('domain/devices/disk') if d.find('target').get('dev') == 'vda')
print(disk.find('source').get('file'))
PY
)
state=$(v domstate "$domain")
[[ $state == running || $state == 'shut off' ]]
v pool-refresh exam-csdl
capacity=$(v domblkinfo "$domain" vda | awk '/^Capacity:/ {print $2}')
[[ $capacity =~ ^[0-9]+$ ]]
v vol-create-as exam-csdl "$volume" "$capacity" --allocation 0 --format qcow2 --backing-vol "$base" --backing-vol-format qcow2
new=$(v vol-path --pool exam-csdl "$volume")
python3 - "$work/old.xml" "$work/new.xml" "$new" <<'PY'
import sys, xml.etree.ElementTree as ET
src, dst, disk_path = sys.argv[1:]
xml = ET.parse(src)
disk = next(d for d in xml.findall("./devices/disk") if d.find("target").get("dev") == "vda")
disk.find("source").set("file", disk_path)
for backing in disk.findall("backingStore"):
    disk.remove(backing)
xml.write(dst, encoding="unicode")
PY
if [[ $state == running ]]; then
  v shutdown "$domain"
fi
for ((i=0;i<90;i++)); do
  [[ $(v domstate "$domain") == 'shut off' ]] && break
  sleep 1
done
[[ $(v domstate "$domain") == 'shut off' ]]
if ! v define "$work/new.xml" || ! v start "$domain"; then
  v define "$work/old.xml"
  v start "$domain"
  exit 1
fi
for ((i=0;i<120;i++)); do
  if pg_isready -q -h 192.168.123.10 -p 5432 -t 1; then exit 0; fi
  sleep 1
done
exit 1
