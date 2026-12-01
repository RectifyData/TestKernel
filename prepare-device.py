#!/usr/bin/env python3
"""Inspect a boot dump and resolve a conservative source/build plan."""
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
import zlib

def fail(message):
    raise SystemExit(message)

def load_repacker():
    spec = importlib.util.spec_from_file_location('repack', Path(__file__).with_name('repack-boot.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def extract_kernel(payload):
    if not payload.startswith(b'\x1f\x8b'):
        fail('This generic workflow currently supports gzip ARM64 kernels only.')
    obj = zlib.decompressobj(16 + zlib.MAX_WBITS)
    raw = obj.decompress(payload, 256 * 1024 * 1024 + 1)
    if not obj.eof or len(raw) > 256 * 1024 * 1024 or raw[56:60] != b'ARM\x64':
        fail('Invalid or oversized gzip ARM64 kernel.')
    return raw, obj.unused_data

def extract_config(raw):
    start = raw.find(b'IKCFG_ST')
    if start < 0:
        return None
    end = raw.find(b'IKCFG_ED', start+8)
    if end < 0:
        fail('Malformed embedded IKCONFIG')
    z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = z.decompress(raw[start+8:end], 4*1024*1024+1)
    if not z.eof or z.unused_data or len(out) > 4*1024*1024:
        fail('Malformed/oversized IKCONFIG')
    return out

def resolve(repo, sha):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or not re.fullmatch(r'[0-9a-f]{7,40}',sha):
        fail('Invalid kernel source repository or commit identifier')
    # An abbreviated hash must resolve uniquely; never substitute a nearby version.
    req = urllib.request.Request(f'https://api.github.com/repos/{repo}/commits/{sha}',
                                 headers={'Accept':'application/vnd.github+json','User-Agent':'boot-patch-workflow'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resolved = json.load(r)['sha']
    except (OSError, KeyError, ValueError) as exc:
        fail(f'Cannot resolve matching kernel source {repo}@{sha}: {exc}. Supply device.json with the exact source commit.')
    if not resolved.startswith(sha) or not re.fullmatch(r'[0-9a-f]{40}',resolved):
        fail('Source commit resolution mismatch')
    return resolved

def translator_profile(branch, metadata, series, default_repo):
    catalog = json.loads(Path(__file__).with_name('devices.json').read_text())
    if catalog.get('scope') != 'translator-only':
        fail('Unexpected translator catalog scope')
    profiles = {entry['codename']:entry for entry in catalog['devices']}
    branch = branch.lower()
    for prefix in ('devices/', 'device/', 'dumps/', 'dump/', 'dump-', 'device-'):
        if branch.startswith(prefix):
            branch = branch[len(prefix):]
            break
    codename = metadata.get('device', branch)
    if not isinstance(codename,str):
        fail('device must be a codename string')
    profile = profiles.get(codename.lower())
    repo = metadata.get('source_repo', profile['source_repo'] if profile else default_repo)
    if profile and not metadata.get('source_repo') and profile['kernel_series'] != series:
        fail(f"Detected kernel series does not match translator profile {profile['codename']}; provide exact source_repo/source_commit for custom kernels")
    return profile, repo


def kernelsu_track(major, minor):
    """Independent of translator catalog membership."""
    return 'legacy' if (major,minor) < (5,10) else 'stable'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dump', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--repo', required=True)
    p.add_argument('--branch', default='')
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    boot = a.dump/'boot.img'
    if not boot.is_file() or boot.is_symlink():
        fail('Selected branch must contain a regular boot.img')
    meta = a.dump/'device.json'
    if meta.is_symlink():
        fail('device.json cannot be a symlink')
    d = json.loads(meta.read_text()) if meta.is_file() else {}
    if not isinstance(d, dict):
        fail('device.json must be an object')
    size = d.get('boot_partition_bytes',boot.stat().st_size)
    if type(size) is not int or not 4096 <= size <= 512*1024*1024 or not 0 < boot.stat().st_size <= size:
        fail('Invalid boot partition limit')
    data = boot.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if 'boot_sha256' in d and d['boot_sha256'] != digest:
        fail('Boot dump checksum mismatch')
    version, page, _, parts, _ = load_repacker().parse(data)
    raw, trailer = extract_kernel(parts[0])
    banner = re.search(rb'Linux version ([0-9]+\.[0-9]+\.[0-9]+[^\x00 \n]{0,200})[^\x00\n]{0,1024}',raw)
    if not banner:
        fail('Cannot identify Linux kernel release in boot dump')
    release = banner.group(1).decode('ascii','strict')
    banner_text = banner.group(0).decode('ascii','replace')
    nums = re.match(r'(\d+)\.(\d+)\.(\d+)',release)
    major,minor,patch = map(int,nums.groups())
    profile, repo = translator_profile(a.branch, d, f'{major}.{minor}', a.repo)
    source = d.get('source_commit')
    detected = re.search(r'-g([0-9a-f]{7,40})(?:[^0-9a-f]|$)',release)
    if not source:
        if not detected:
            fail('No source commit in Linux banner. Supply matching source_repo/source_commit in device.json.')
        source = detected.group(1)
    if not isinstance(repo,str) or not isinstance(source,str):
        fail('Invalid source metadata')
    if detected and not (source.startswith(detected.group(1)) or detected.group(1).startswith(source)):
        fail('Explicit source commit disagrees with boot kernel Git version')
    commit = resolve(repo,source)
    if detected and not commit.startswith(detected.group(1)):
        fail('Resolved source commit disagrees with boot kernel Git version')
    conf = extract_config(raw)
    config_file = a.dump/'kernel.config'
    if config_file.is_symlink():
        fail('kernel.config cannot be a symlink')
    if config_file.is_file():
        supplied = config_file.read_bytes()
        if conf and supplied != conf:
            fail('Supplied kernel.config differs from embedded IKCONFIG')
        conf = supplied
    if not conf:
        fail('No embedded IKCONFIG. Supply exact device kernel.config.')
    # Validate the exact config that will be handed to Kconfig, including
    # conflicting duplicate assignments, before any build is attempted.
    spec = importlib.util.spec_from_file_location('verify_config', Path(__file__).with_name('verify-config.py'))
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    try:
        parsed = checker.parse_config(conf.decode('utf-8'))
    except (ValueError, UnicodeError) as exc:
        fail(f'Invalid original kernel config: {exc}')
    if parsed.get('CONFIG_ARM64') != 'y':
        fail('Not an ARM64 kernel config')
    if parsed.get('CONFIG_ARM64_SVE') == 'y' or parsed.get('CONFIG_ARM64_SME') == 'y':
        fail('Native SVE/SME support present; legacy translator integration requires manual review')
    enable = d.get('enable_emulation',False)
    if type(enable) is not bool:
        fail('enable_emulation must be boolean')
    if enable and (d.get('boot_sha256') != digest or d.get('accept_experimental_translator') is not True or 'boot_partition_bytes' not in d):
        fail('Activation requires exact boot_sha256, boot_partition_bytes and accept_experimental_translator=true')
    if re.search(rb'(?:^|[\s\"])a20s\.(?:mops|sve)=',conf,re.M):
        fail('Existing translator boot flags in kernel config require manual review')
    if enable and parsed.get('CONFIG_CMDLINE_FORCE') == 'y':
        fail('Forced kernel command line can suppress boot flags; device-specific review required')
    adapter = a.dump/'build-patched-kernel.sh'
    if adapter.is_symlink():
        fail('Build adapter cannot be a symlink')
    if re.search(r'gcc version 4\.9|GCC 4\.9|gcc.*4\.9',banner_text,re.I):
        compiler = 'gcc49'
    elif 'clang' in banner_text.lower():
        compiler = 'clang'
    else:
        compiler = 'adapter-required'
    plan = dict(device=profile['codename'] if profile else None,device_name=profile['name'] if profile else None,
                source_repo=repo,source_commit=commit,kernel_release=release,
                kernel_series=f'{major}.{minor}',kernel_version=f'{major}.{minor}.{patch}',
                compiler=compiler,ksu_track=kernelsu_track(major,minor),
                translator_catalog_match=bool(profile),
                boot_header_version=version,page_size=page,partition_size=size,
                original_boot_sha256=digest,enable=enable,custom_adapter=adapter.is_file(),
                dump_commit=subprocess.check_output(['git','-C',str(a.dump),'rev-parse','HEAD'],text=True).strip())
    (a.out/'kernel.config').write_bytes(conf)
    (a.out/'kernel-trailer.bin').write_bytes(trailer)
    (a.out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    with open(os.environ['GITHUB_OUTPUT'],'a') as f:
        for k in ('source_repo','source_commit','partition_size','enable','ksu_track','compiler','custom_adapter','kernel_version'):
            v=plan[k]
            f.write(f'{k}={str(v).lower() if isinstance(v,bool) else v}\n')
    print(json.dumps(plan,indent=2))

if __name__=='__main__': main()
