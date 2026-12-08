"""Proposal generation API (design/PROPOSALS.md 5.2)."""
import json
import os
from io import BytesIO

from flask import Blueprint, jsonify, request, send_file, session

from pnl import proposal_chat as chat
from pnl import proposal_skill as skill
from pnl import proposals_service as svc
from pnl.utils import storage
from pnl.utils.auth import admin_required, login_required

bp = Blueprint('proposals', __name__)


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw), None
    except (svc.ProposalError, chat.ProposalError, skill.SkillError) as e:
        return None, (jsonify({'error': str(e)}), 400)
    except (svc.Unavailable, chat.Unavailable) as e:
        return None, (jsonify({'error': str(e)}), 503)


@bp.route('/api/projects/<pid>/proposals', methods=['GET'])
@login_required
def list_proposals(pid):
    rows, err = _guard(svc.list_for_project, pid)
    return err or jsonify({'proposals': rows, 'setup_problems': svc.setup_problems()})


@bp.route('/api/projects/<pid>/proposals/defaults', methods=['GET'])
@login_required
def proposal_defaults(pid):
    if not storage.load_project_record(pid):
        return jsonify({'error': 'Project not found.'}), 404
    return jsonify(svc.defaults_for(pid))


@bp.route('/api/projects/<pid>/versions/<int:version_no>/proposals', methods=['POST'])
@login_required
def create_proposal(pid, version_no):
    """multipart: `intake` (JSON text) and an optional `document` (BRD or SOW). Plain JSON also works."""
    if request.files or request.form:
        try:
            intake = json.loads(request.form.get('intake') or '{}')
        except ValueError:
            return jsonify({'error': 'The form data could not be read.'}), 400
        f = request.files.get('document')
        if f and f.filename:
            text, err = _guard(svc.extract_text, f.filename, f.read())
            if err:
                return err
            intake['document_text'] = text
            intake['document_name'] = f.filename
    else:
        intake = request.get_json(silent=True) or {}
    new_id, err = _guard(svc.create, pid, version_no, intake, session['user'])
    return err or (jsonify({'proposal_id': new_id}), 202)


@bp.route('/api/proposals/<int:proposal_id>', methods=['GET'])
@login_required
def get_proposal(proposal_id):
    row, err = _guard(svc.get, proposal_id, request.args.get('content') == '1')
    if err:
        return err
    return jsonify(row) if row else (jsonify({'error': 'Proposal not found.'}), 404)


@bp.route('/api/proposals/<int:proposal_id>/intake', methods=['GET'])
@login_required
def proposal_intake(proposal_id):
    got, err = _guard(svc.intake_of, proposal_id)
    if err:
        return err
    return jsonify(got) if got else (jsonify({'error': 'Proposal not found.'}), 404)


@bp.route('/api/proposals/<int:proposal_id>/download', methods=['GET'])
@login_required
def download_proposal(proposal_id):
    got, err = _guard(svc.download, proposal_id)
    if err:
        return err
    if not got:
        return jsonify({'error': 'That proposal is not ready.'}), 404
    data, filename = got
    pdf = (filename or '').lower().endswith('.pdf')
    return send_file(BytesIO(data), as_attachment=True, download_name=filename,
                     mimetype='application/pdf' if pdf else 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')


@bp.route('/api/projects/<pid>/proposals/upload', methods=['POST'])
@login_required
def upload_proposal(pid):
    """multipart: `file` (.docx or .pdf), `version_no`, optional `brand`. Keeps an existing proposal with the project."""
    f = request.files.get('file')
    if not f or not f.filename:
        return jsonify({'error': 'Choose the proposal file.'}), 400
    try:
        version_no = int(request.form.get('version_no') or 0)
    except ValueError:
        return jsonify({'error': 'Choose the PnL version.'}), 400
    new_id, err = _guard(svc.upload, pid, version_no, f.filename, f.read(), session['user'], request.form.get('brand') or None)
    return err or (jsonify({'proposal_id': new_id}), 201)


@bp.route('/api/proposals/capabilities', methods=['GET'])
@login_required
@admin_required
def proposal_capabilities():
    return jsonify(svc.capabilities())


# ── proposal chat (presales-proposal skill on the Claude API, design/PROPOSALS.md 11) ──

def _is_admin():
    return session.get('role') == 'admin'


@bp.route('/api/projects/<pid>/proposal-chats', methods=['GET'])
@login_required
def list_chats(pid):
    problems = chat.setup_problems()
    if not chat.table_ready():
        return jsonify({'chats': [], 'setup_problems': problems, 'available': False, 'is_admin': _is_admin()})
    rows, err = _guard(chat.list_for_project, pid)
    return err or jsonify({'chats': rows, 'setup_problems': problems, 'available': not problems, 'is_admin': _is_admin()})


@bp.route('/api/projects/<pid>/versions/<int:version_no>/proposal-chats', methods=['POST'])
@login_required
def create_chat(pid, version_no):
    new_id, err = _guard(chat.create, pid, version_no, session['user'])
    return err or (jsonify({'chat_id': new_id}), 201)


@bp.route('/api/proposal-chats/<int:chat_id>', methods=['GET'])
@login_required
def get_chat(chat_id):
    row, err = _guard(chat.get, chat_id)
    if err:
        return err
    return jsonify(row) if row else (jsonify({'error': 'Chat not found.'}), 404)


@bp.route('/api/proposal-chats/<int:chat_id>/messages', methods=['POST'])
@login_required
def send_chat_message(chat_id):
    """multipart: `text`, optional `file`, `file_kind` (client | sample), `save_sample` (admins). JSON {text} also works."""
    if request.files or request.form:
        text = request.form.get('text', '')
        f = request.files.get('file')
        upload = (f.filename, f.read()) if f and f.filename else None
        kind = 'sample' if request.form.get('file_kind') == 'sample' else 'client'
        save = request.form.get('save_sample') in ('1', 'true', 'on')
    else:
        text, upload, kind, save = (request.get_json(silent=True) or {}).get('text', ''), None, 'client', False
    _, err = _guard(chat.send, chat_id, session['user'], text, upload, kind, save, _is_admin())
    return err or (jsonify({'ok': True}), 202)


# ── the skill: samples and published versions (admins) ──

@bp.route('/api/proposal-skill', methods=['GET'])
@login_required
@admin_required
def skill_overview():
    if not skill.available():
        return jsonify({'error': 'The proposal skill needs database migration 0008. Run scripts/migrate.py.'}), 503
    return jsonify({'current': skill.current(), 'releases': skill.releases(), 'samples': skill.list_samples(),
                    'api_key': bool(chat._client is not None or os.environ.get('ANTHROPIC_API_KEY'))})


@bp.route('/api/proposal-skill/samples', methods=['POST'])
@login_required
@admin_required
def skill_add_sample():
    f = request.files.get('file')
    if not f or not f.filename:
        return jsonify({'error': 'Choose a sample proposal file.'}), 400
    new_id, err = _guard(skill.add_sample, request.form.get('title', ''), request.form.get('module', 'any'),
                         f.filename, f.read(), session['user'])
    return err or (jsonify({'id': new_id}), 201)


@bp.route('/api/proposal-skill/samples/<int:sample_id>', methods=['PATCH'])
@login_required
@admin_required
def skill_sample_active(sample_id):
    ok = skill.set_sample_active(sample_id, bool((request.get_json(silent=True) or {}).get('active')))
    return jsonify({'ok': True}) if ok else (jsonify({'error': 'Sample not found.'}), 404)


@bp.route('/api/proposal-skill/publish', methods=['POST'])
@login_required
@admin_required
def skill_publish():
    """multipart: optional `zip` (a replacement skill folder) and `note`."""
    f = request.files.get('zip')
    out, err = _guard(skill.publish, session['user'], request.form.get('note', ''), f.read() if f and f.filename else None)
    return err or (jsonify(out), 201)


@bp.route('/api/proposal-skill/download', methods=['GET'])
@login_required
@admin_required
def skill_download():
    data, name = skill.download_zip()
    return send_file(BytesIO(data), as_attachment=True, download_name=name, mimetype='application/zip')
