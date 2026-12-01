"""The presales-proposal Agent Skill: sample library and publishing to the Claude API (design/PROPOSALS.md 11).

The skill's files come from the repo copy (proposals/presales-proposal), or from the newest skill .zip an
admin uploaded. Active samples are added as references/samples/*.md, with an index and a short section
appended to SKILL.md telling the skill how to use them. Publishing uploads all of it as a new skill
version; chats use the newest published version. Samples are switched off, never removed; published
versions are kept.
"""
from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path

from pnl.utils import storage
from pnl.utils.logger import get_logger

log = get_logger(__name__)

SKILL_NAME = 'presales-proposal'
REPO_SKILL = Path(__file__).resolve().parents[1] / 'proposals' / SKILL_NAME
MODULES = ('dataeng', 'ai', 'hybrid', 'any')
MAX_ZIP = 30 * 1024 * 1024
MAX_SAMPLE_CHARS = 80_000
SKIP = re.compile(r'(^|/)(__pycache__|\.DS_Store|__MACOSX)(/|$)|\.pyc$')

SAMPLES_SECTION = """

---

## Sample proposals from this team

`references/samples/` holds approved past proposals, added by the team in the Presales app. Before drafting,
read `references/samples/INDEX.md` and open the one or two samples closest to this engagement. Use them for
tone, depth, section structure and the kind of scope detail reviewers expect. Never copy another client's
name, systems, figures or prices from a sample, and never reuse its commercials.
"""


class SkillError(ValueError):
    """Something the admin can fix (shown as a 400)."""


def available() -> bool:
    if not storage._USE_POSTGRES:
        return False
    with storage._connect() as conn:
        return bool(storage._execute(conn, "SELECT to_regclass('public.proposal_skill_release') AS t").fetchone()['t'])


# ── samples ──────────────────────────────────────────────────────────────

def _sample_out(r, with_body=False):
    out = {'id': r['id'], 'title': r['title'], 'module': r['module'], 'filename': r['filename'],
           'active': r['active'], 'chars': len(r['body']), 'created_by': r['created_by'], 'created_at': str(r['created_at'])}
    if with_body:
        out['body'] = r['body']
    return out


def list_samples() -> list[dict]:
    with storage._connect() as conn:
        rows = storage._execute(conn, "SELECT * FROM proposal_skill_sample ORDER BY created_at DESC, id DESC").fetchall()
    return [_sample_out(r) for r in rows]


def add_sample(title: str, module: str, filename: str, data: bytes, username: str) -> int:
    from pnl.proposals_service import ProposalError, extract_text
    module = (module or 'any').lower()
    if module not in MODULES:
        raise SkillError('Choose Data Engineering, AI, Hybrid or Any.')
    try:
        body = extract_text(filename, data)
    except ProposalError as e:
        raise SkillError(str(e))
    if len(body) < 200:
        raise SkillError("That file has almost no text the skill could learn from. Upload the proposal as Word or PDF.")
    title = (title or Path(filename).stem).strip()[:120]
    with storage._connect() as conn:
        row = storage._execute(conn, "INSERT INTO proposal_skill_sample(title, module, filename, body, created_by) "
                                     "VALUES (?, ?, ?, ?, ?) RETURNING id",
                               (title, module, filename[:200], body[:MAX_SAMPLE_CHARS], username)).fetchone()
        conn.commit()
    return row['id']


def set_sample_active(sample_id: int, active: bool) -> bool:
    with storage._connect() as conn:
        n = storage._execute(conn, "UPDATE proposal_skill_sample SET active = ? WHERE id = ?", (bool(active), sample_id)).rowcount
        conn.commit()
    return bool(n)


# ── building the skill files ─────────────────────────────────────────────

def _slug(s: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:50] or 'sample'


def read_zip(data: bytes) -> dict[str, bytes]:
    """Files of an uploaded skill .zip, keyed by path inside the skill folder. Validates the skill."""
    if len(data) > MAX_ZIP:
        raise SkillError('That .zip is larger than 30 MB.')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SkillError('That file is not a .zip.')
    names = [n for n in z.namelist() if not n.endswith('/') and not SKIP.search(n)]
    skill_md = [n for n in names if n.split('/')[-1] == 'SKILL.md']
    if not skill_md:
        raise SkillError('The .zip has no SKILL.md.')
    top = min(skill_md, key=lambda n: n.count('/'))
    prefix = top[: -len('SKILL.md')]
    files = {}
    for n in names:
        if not n.startswith(prefix):
            continue
        rel = n[len(prefix):]
        if '..' in rel.split('/') or rel.startswith('/'):
            raise SkillError(f'Unsafe path in the .zip: {n}')
        files[rel] = z.read(n)
    m = re.search(r'^name:\s*"?([\w-]+)"?\s*$', files['SKILL.md'].decode('utf-8', 'replace'), re.M)
    if not m or m.group(1) != SKILL_NAME:
        raise SkillError(f'SKILL.md must keep `name: {SKILL_NAME}`, so chats keep working with the same skill.')
    return files


def _repo_files() -> dict[str, bytes]:
    return {str(p.relative_to(REPO_SKILL)): p.read_bytes() for p in sorted(REPO_SKILL.rglob('*'))
            if p.is_file() and not SKIP.search(str(p.relative_to(REPO_SKILL)))}


def _base(conn) -> tuple[str, dict[str, bytes], bytes | None]:
    r = storage._execute(conn, "SELECT base_zip FROM proposal_skill_release WHERE base = 'upload' AND base_zip IS NOT NULL "
                               "ORDER BY id DESC LIMIT 1").fetchone()
    if r:
        return 'upload', read_zip(bytes(r['base_zip'])), bytes(r['base_zip'])
    return 'repo', _repo_files(), None


def build_files(base_files: dict[str, bytes], samples: list[dict]) -> dict[str, bytes]:
    files = dict(base_files)
    if samples:
        index = ['# Sample proposals', '', 'Approved past proposals added in the Presales app. Use them for style and '
                 'structure only; never copy client names, figures or prices.', '',
                 '| File | Title | Module |', '|---|---|---|']
        for s in samples:
            name = f"{s['id']:03d}-{_slug(s['title'])}.md"
            files[f'references/samples/{name}'] = (f"# {s['title']}\n\nModule: {s['module']}. Source file: {s['filename']}.\n\n"
                                                   f"{s['body']}\n").encode('utf-8')
            index.append(f"| {name} | {s['title'].replace('|', '/')} | {s['module']} |")
        files['references/samples/INDEX.md'] = ('\n'.join(index) + '\n').encode('utf-8')
        if b'## Sample proposals from this team' not in files['SKILL.md']:
            files['SKILL.md'] = files['SKILL.md'].rstrip() + SAMPLES_SECTION.encode('utf-8')
    return files


# ── releases ─────────────────────────────────────────────────────────────

def _release_out(r):
    return {'id': r['id'], 'skill_id': r['skill_id'], 'version_id': r['version_id'], 'note': r['note'], 'base': r['base'],
            'samples': len(json.loads(r['sample_ids'] or '[]')), 'file_count': r['file_count'],
            'created_by': r['created_by'], 'created_at': str(r['created_at'])}


def releases() -> list[dict]:
    with storage._connect() as conn:
        rows = storage._execute(conn, "SELECT id, skill_id, version_id, note, base, sample_ids, file_count, created_by, created_at "
                                      "FROM proposal_skill_release ORDER BY id DESC").fetchall()
    return [_release_out(r) for r in rows]


def current() -> dict | None:
    """The skill chats should load: the newest release, else PROPOSAL_SKILL_ID from the environment."""
    if available():
        with storage._connect() as conn:
            r = storage._execute(conn, "SELECT skill_id, version_id FROM proposal_skill_release ORDER BY id DESC LIMIT 1").fetchone()
        if r:
            return {'skill_id': r['skill_id'], 'version': r['version_id']}
    if os.environ.get('PROPOSAL_SKILL_ID'):
        return {'skill_id': os.environ['PROPOSAL_SKILL_ID'], 'version': os.environ.get('PROPOSAL_SKILL_VERSION') or 'latest'}
    return None


def publish(username: str, note: str = '', zip_data: bytes | None = None) -> dict:
    """Upload the skill (base files plus active samples) as a new version on the Claude API."""
    from pnl.assistant import anthropic_api
    new_base = read_zip(zip_data) if zip_data else None
    with storage._connect() as conn:
        samples = [dict(r) for r in storage._execute(conn, "SELECT id, title, module, filename, body FROM proposal_skill_sample "
                                                           "WHERE active ORDER BY id").fetchall()]
        if new_base is not None:
            base, base_files, base_zip = 'upload', new_base, zip_data
        else:
            base, base_files, _ = _base(conn)
            base_zip = None
        prev = storage._execute(conn, "SELECT skill_id FROM proposal_skill_release ORDER BY id DESC LIMIT 1").fetchone()
    files = build_files(base_files, samples)
    upload = [(f'{SKILL_NAME}/{rel}', data) for rel, data in sorted(files.items())]
    client = anthropic_api.get_client()
    skill_id = (prev and prev['skill_id']) or os.environ.get('PROPOSAL_SKILL_ID')
    try:
        if skill_id:
            v = client.skills.versions.create(skill_id, files=upload)
            version_id = v.id
        else:
            s = client.skills.create(files=upload, display_name='Presales proposal')
            skill_id, version_id = s.id, s.latest_version_id
    except Exception as e:                                    # noqa: BLE001 - shown to the admin
        log.exception('Publishing the proposal skill failed')
        raise SkillError(f"The Claude API didn't accept the skill: {str(e)[:300]}")
    with storage._connect() as conn:
        storage._execute(conn, "INSERT INTO proposal_skill_release(skill_id, version_id, note, base, base_zip, sample_ids, "
                               "file_count, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (skill_id, version_id, (note or '').strip()[:300], base, base_zip,
                          json.dumps([s['id'] for s in samples]), len(upload), username))
        conn.commit()
    log.info(f"Proposal skill {skill_id} version {version_id} published by {username} ({len(samples)} samples)")
    return {'skill_id': skill_id, 'version_id': version_id, 'samples': len(samples), 'files': len(upload), 'base': base}


def download_zip() -> tuple[bytes, str]:
    """The current skill files without the samples (they are added at publish time), to edit and upload back."""
    with storage._connect() as conn:
        _, base_files, _ = _base(conn)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for rel, data in sorted(base_files.items()):
            z.writestr(f'{SKILL_NAME}/{rel}', data)
    return buf.getvalue(), f'{SKILL_NAME}.zip'
