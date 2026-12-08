#!/usr/bin/python3
"""Provision the dedicated lab VM and verify host-to-VM services."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET

import yaml

BASE = Path(__file__).resolve().parent
STATE = BASE / '.state'
VM = BASE / 'vm'
NAME = 'exam-csdl-db'
ADDRESS = '192.168.123.10'
IMAGE = 'noble-server-cloudimg-amd64.img'


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


def virsh(*args, capture=False, input=None):
    cmd = shlex.join(['virsh', '-c', 'qemu:///system', *map(str, args)])
    return run(['sg', 'libvirt', '-c', cmd], text=True, input=input,
               stdout=subprocess.PIPE if capture else None).stdout


def exists(kind, name):
    return name in virsh(kind + '-list', '--all', '--name', capture=True).split()


def private_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(text)
    path.chmod(0o600)


def prepare_cloud_init():
    env = VM / '.env'
    if not env.exists():
        private_write(env, 'POSTGRES_PASSWORD=' + secrets.token_hex(24) + '\n')
    password = env.read_text().strip().split('=', 1)[1]
    private_write(VM / '.pgpass', ''.join(
        f'{host}:{port}:csdl_bench:bench_admin:{password}\n'
        for host, port in [(ADDRESS, 5432), ('127.0.0.1', 5000), ('localhost', 5000),
                           ('100.98.160.116', 5000)]))
    key = STATE / 'id_ed25519'
    if not key.exists():
        run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', NAME, '-f', key])
    guest_files = []
    for src, dst, mode in [
        (VM / 'docker-compose.yml', '/opt/exam-csdl/docker-compose.yml', '0644'),
        (VM / 'pg_hba.conf', '/opt/exam-csdl/pg_hba.conf', '0644'),
        (env, '/opt/exam-csdl/.env', '0600'),
    ]:
        guest_files.append({'path': dst, 'permissions': mode, 'owner': 'root:root',
                            'content': src.read_text()})
    guest_files.append({'path': '/etc/default/prometheus-node-exporter',
                        'permissions': '0644',
                        'defer': True,
                        'content': f'ARGS="--web.listen-address={ADDRESS}:9100"\n'})
    user_data = {
        'hostname': NAME, 'manage_etc_hosts': True, 'ssh_pwauth': False,
        'disable_root': True,
        'users': [{'name': 'lab', 'groups': ['sudo'], 'shell': '/bin/bash',
                   'sudo': ['ALL=(ALL) NOPASSWD:ALL'], 'lock_passwd': True,
                   'ssh_authorized_keys': [(STATE / 'id_ed25519.pub').read_text().strip()]}],
        'package_update': True,
        'packages': ['docker.io', 'docker-compose-v2', 'prometheus-node-exporter',
                     'qemu-guest-agent', 'ufw'],
        'write_files': guest_files,
        'runcmd': [
            ['systemctl', 'enable', '--now', 'docker', 'qemu-guest-agent'],
            ['systemctl', 'enable', 'prometheus-node-exporter'],
            ['systemctl', 'restart', 'prometheus-node-exporter'],
            ['ufw', 'default', 'deny', 'incoming'],
            ['ufw', 'default', 'allow', 'outgoing'],
            ['ufw', 'allow', 'from', '192.168.123.1', 'to', 'any', 'port', '22', 'proto', 'tcp'],
            ['ufw', 'allow', 'from', '192.168.123.1', 'to', 'any', 'port', '9100', 'proto', 'tcp'],
            ['ufw', '--force', 'enable'],
            ['docker', 'compose', '--project-directory', '/opt/exam-csdl', 'up', '-d', '--wait'],
        ],
    }
    cloud = VM / 'cloud-init'
    private_write(cloud / 'user-data', '#cloud-config\n' + yaml.safe_dump(user_data, sort_keys=False))
    private_write(cloud / 'meta-data', yaml.safe_dump({'instance-id': NAME + '-v1', 'local-hostname': NAME}))
    private_write(cloud / 'network-config', yaml.safe_dump({
        'version': 2, 'ethernets': {'labnet': {
            'match': {'macaddress': '52:54:00:ce:cd:10'}, 'set-name': 'ens3',
            'dhcp4': True, 'dhcp6': False}}}))
    run(['cloud-localds', '--network-config=' + str(cloud / 'network-config'),
         STATE / 'seed.iso', cloud / 'user-data', cloud / 'meta-data'])
    (STATE / 'seed.iso').chmod(0o600)


def network():
    if not exists('net', 'exam-csdl'):
        routes = json.loads(subprocess.check_output(['ip', '-j', '-4', 'route'], text=True))
        subnet = ipaddress.ip_network('192.168.123.0/24')
        for route in routes:
            dst = route.get('dst', 'default')
            if dst != 'default' and subnet.overlaps(ipaddress.ip_network(dst, strict=False)):
                raise RuntimeError(f'VM subnet conflicts with host route: {dst}; inspect before proceeding')
        virsh('net-define', VM / 'network.xml')
    xml = ET.fromstring(virsh('net-dumpxml', 'exam-csdl', capture=True))
    if xml.find('ip').get('address') != '192.168.123.1' or xml.find('bridge').get('name') != 'virbr-exam':
        raise RuntimeError('Existing network does not match this deployment')
    if 'exam-csdl' not in virsh('net-list', '--name', capture=True).split():
        virsh('net-start', 'exam-csdl')
    virsh('net-autostart', 'exam-csdl')


def volume(name, path, capacity, fmt):
    if name in virsh('vol-list', 'exam-csdl', capture=True).split():
        raise RuntimeError(f'Volume {name} already exists without VM; refusing to overwrite')
    virsh('vol-create-as', 'exam-csdl', name, capacity, '--format', fmt)
    virsh('vol-upload', '--pool', 'exam-csdl', name, path)


def create_vm():
    if NAME in virsh('list', '--all', '--name', capture=True).split():
        print('Existing VM found; preserving disk and provisioning data.', flush=True)
        if NAME not in virsh('list', '--name', capture=True).split():
            virsh('start', NAME)
        return
    if not exists('pool', 'exam-csdl'):
        virsh('pool-define-as', 'exam-csdl', 'dir', '--target', '/var/lib/libvirt/images/exam-csdl')
        virsh('pool-build', 'exam-csdl')
    if 'exam-csdl' not in virsh('pool-list', '--name', capture=True).split():
        virsh('pool-start', 'exam-csdl')
    virsh('pool-autostart', 'exam-csdl')
    url = 'https://cloud-images.ubuntu.com/noble/current/'
    run(['curl', '-fL', '--retry', '3', '-o', STATE / 'SHA256SUMS', url + 'SHA256SUMS'])
    expected = next(line.split()[0] for line in (STATE / 'SHA256SUMS').read_text().splitlines()
                    if line.split()[-1].lstrip('*') == IMAGE)
    image = STATE / IMAGE
    if not image.exists() or hashlib.file_digest(image.open('rb'), 'sha256').hexdigest() != expected:
        run(['curl', '-fL', '--retry', '3', '-o', image, url + IMAGE])
    with image.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
            raise RuntimeError('Ubuntu image checksum mismatch')
    disk = STATE / 'disk.qcow2'
    run(['qemu-img', 'convert', '-O', 'qcow2', image, disk])
    run(['qemu-img', 'resize', disk, '40G'])
    volume('exam-csdl-db.qcow2', disk, '40GiB', 'qcow2')
    volume('exam-csdl-seed.iso', STATE / 'seed.iso', str((STATE / 'seed.iso').stat().st_size), 'raw')
    args = ['virt-install', '--connect', 'qemu:///system', '--name', NAME,
            '--memory', '8192', '--vcpus', '4,sockets=1,cores=2,threads=2',
            '--cpu', 'host-passthrough', '--memballoon', 'none',
            '--disk', 'vol=exam-csdl/exam-csdl-db.qcow2,bus=virtio,format=qcow2',
            '--disk', 'vol=exam-csdl/exam-csdl-seed.iso,device=cdrom',
            '--network', 'network=exam-csdl,model=virtio,mac=52:54:00:ce:cd:10',
            '--channel', 'unix,target.type=virtio,target.name=org.qemu.guest_agent.0',
            '--osinfo', 'ubuntu24.04', '--graphics', 'none', '--noautoconsole',
            '--import', '--print-xml']
    xml = run(['sg', 'libvirt', '-c', shlex.join(args)], text=True, stdout=subprocess.PIPE).stdout
    root = ET.fromstring(xml)
    # Two physical cores and both sibling threads: confirmed on this host by lscpu.
    tuning = ET.SubElement(root, 'cputune')
    for vcpu, cpu in enumerate([2, 6, 3, 7]):
        ET.SubElement(tuning, 'vcpupin', vcpu=str(vcpu), cpuset=str(cpu))
    ET.SubElement(tuning, 'emulatorpin', cpuset='0,1,4,5')
    private_write(STATE / 'domain.xml', ET.tostring(root, encoding='unicode'))
    virsh('define', STATE / 'domain.xml')
    virsh('autostart', NAME)
    virsh('start', NAME)
    disk.unlink()


def ssh(command, check=True):
    return subprocess.run(['ssh', '-i', str(STATE / 'id_ed25519'),
        '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
        '-o', 'StrictHostKeyChecking=accept-new',
        '-o', 'UserKnownHostsFile=' + str(STATE / 'known_hosts'),
        'lab@' + ADDRESS, command], check=check)


def verify():
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        if ssh('true', check=False).returncode == 0:
            break
        time.sleep(5)
    else:
        raise RuntimeError('VM SSH did not become ready; inspect virsh console ' + NAME)
    ssh('sudo timeout 900 cloud-init status --wait --long')
    ssh('nproc; free -h; sudo docker compose --project-directory /opt/exam-csdl ps; '
        'systemctl is-active prometheus-node-exporter')
    run([BASE / 'benchmark.sh', 'check'])
    run(['curl', '-fsS', '-o', STATE / 'node-metrics.txt', f'http://{ADDRESS}:9100/metrics'])
    run(['docker', 'compose', '-f', BASE / 'prometheus/docker-compose.yml', 'up', '-d'])
    run(['docker', 'compose', '-f', BASE / 'postgres-proxy/docker-compose.yml', 'up', '-d'])
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            response = subprocess.check_output(['curl', '-fsS',
                'http://127.0.0.1:9090/api/v1/targets'], text=True)
            targets = json.loads(response)['data']['activeTargets']
            if any(t['labels'].get('job') == 'exam-csdl-vm' and t['health'] == 'up' for t in targets):
                private_write(STATE / 'targets.json', json.dumps(targets, indent=2))
                print('Prometheus VM target: UP', flush=True)
                return
        except (subprocess.CalledProcessError, ValueError, KeyError):
            pass
        time.sleep(5)
    raise RuntimeError('Prometheus VM target is not UP; inspect /api/v1/targets')


def main():
    os.chdir(BASE)
    for cmd in ['virsh', 'virt-install', 'qemu-img', 'cloud-localds', 'pgbench', 'psql']:
        if not shutil.which(cmd):
            raise SystemExit('Missing ' + cmd + ': run sudo bash exam-csdl/setup-host.sh first')
    STATE.mkdir(exist_ok=True, mode=0o700)
    STATE.chmod(0o700)
    virsh('list', '--all')
    if NAME not in virsh('list', '--all', '--name', capture=True).split():
        prepare_cloud_init()
    network()
    create_vm()
    verify()
    print('Deployment verified. Run ./benchmark.sh init 10 then ./benchmark.sh run.', flush=True)


if __name__ == '__main__':
    main()
