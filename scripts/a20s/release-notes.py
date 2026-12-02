#!/usr/bin/env python3
"""Only changes since the most recent published A20s prerelease."""
import json
import subprocess
import os

def api(path):
    return json.loads(subprocess.check_output(['gh','api',path],text=True))

repo=os.environ['GITHUB_REPOSITORY']
head=os.environ['GITHUB_SHA']
previous=next((x for x in api(f'repos/{repo}/releases?per_page=100') if not x['draft'] and x['tag_name'].startswith('a20s-kernel-')),None)
if not previous:
    raise SystemExit('No previous A20s release to establish changelog baseline')
ref=api(f"repos/{repo}/git/ref/tags/{previous['tag_name']}")['object']
while ref['type']=='tag':
    ref=api(f"repos/{repo}/git/tags/{ref['sha']}")['object']
if ref['type']!='commit':
    raise SystemExit('Previous release does not resolve to a commit')
base=ref['sha']
if base==head:
    raise SystemExit('This source revision is already released')
comparison=api(f'repos/{repo}/compare/{base}...{head}')
if comparison['status']!='ahead' or len(comparison['commits'])!=comparison['total_commits']:
    print(f"**History warning:** source {head} is not a verified linear successor to release {previous['tag_name']} ({base}).")
    print(f"Comparison: {comparison['status']}; {comparison['ahead_by']} commits ahead, {comparison['behind_by']} behind. A complete forward changelog cannot be established.")
    print("This is an experimental build of the stated source revision, not an assurance that prior changes are retained. Device boot untested.")
    print(f"Source comparison: https://github.com/{repo}/compare/{base}...{head}")
    raise SystemExit(0)
changes=[]
for item in comparison['commits']:
    message=item['commit']['message']
    if item['sha']=='c6b4098a74cafda98d6bfb9bcb2eb0fdb891ca22':
        changes.extend(['Expanded MOPS emulation to all 108 non-MTE instruction encodings.',
                        'Added tagged userspace pointer handling.',
                        'Disabled SVE/SVE2 emulation in the A20s configuration.'])
        continue
    lines=[line.removeprefix('Changelog: ').strip() for line in message.splitlines() if line.startswith('Changelog: ')]
    if lines:
        changes.extend(lines)
    elif not message.startswith(('CI:','docs:','Merge ')):
        changes.append(message.splitlines()[0])
if not changes:
    raise SystemExit('No user-facing changes to publish')
print('\n'.join('- '+line for line in dict.fromkeys(changes)))
