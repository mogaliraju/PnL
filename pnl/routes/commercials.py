"""Commercials assistant API (design/COMMERCIALS_ASSISTANT.md). Drafts are applied in the browser as unsaved
changes; these endpoints only read and write commercials_chat rows."""
import json

from flask import Blueprint, jsonify, request, session

from pnl import commercials_assistant as ca
from pnl.utils.auth import login_required

bp = Blueprint('commercials', __name__)


def _guard(fn, *a, **kw):
    try:
        return fn(*a, **kw), None
    except ca.AssistantError as e:
        return None, (jsonify({'error': str(e)}), 400)
    except ca.Unavailable as e:
        return None, (jsonify({'error': str(e)}), 503)


@bp.route('/api/commercials-assistant', methods=['GET'])
@login_required
def overview():
    """Setup state, plus the person's earlier drafts for ?project_id=."""
    problems = ca.setup_problems()
    if not ca.table_ready():
        return jsonify({'available': False, 'setup_problems': problems, 'chats': []})
    rows, err = _guard(ca.list_for_project, request.args.get('project_id') or '', session['user'])
    return err or jsonify({'available': not problems, 'setup_problems': problems, 'chats': rows})


@bp.route('/api/commercials-chats', methods=['POST'])
@login_required
def create():
    """multipart: `file` (the proposal) or `proposal_id` (one kept in the Proposals tab), `text`, `snapshot`
    (the workspace project as JSON), `project_id`."""
    f = request.files.get('file')
    upload = (f.filename, f.read()) if f and f.filename else None
    try:
        snapshot = json.loads(request.form.get('snapshot') or '{}')
    except ValueError:
        return jsonify({'error': 'The project could not be read. Reload the page.'}), 400
    try:
        proposal_id = int(request.form.get('proposal_id') or 0) or None
    except ValueError:
        proposal_id = None
    new_id, err = _guard(ca.create, session['user'], snapshot, request.form.get('project_id') or None,
                         request.form.get('text', ''), upload, proposal_id)
    return err or (jsonify({'chat_id': new_id}), 201)


@bp.route('/api/commercials-chats/<int:chat_id>', methods=['GET'])
@login_required
def get(chat_id):
    row, err = _guard(ca.get, chat_id)
    if err:
        return err
    return jsonify(row) if row else (jsonify({'error': 'Draft chat not found.'}), 404)


@bp.route('/api/commercials-chats/<int:chat_id>/messages', methods=['POST'])
@login_required
def send(chat_id):
    body = request.get_json(silent=True) or {}
    _, err = _guard(ca.send, chat_id, session['user'], body.get('text', ''), body.get('project_id') or None)
    return err or (jsonify({'ok': True}), 202)


@bp.route('/api/commercials-chats/<int:chat_id>/retry', methods=['POST'])
@login_required
def retry(chat_id):
    _, err = _guard(ca.retry, chat_id, session['user'])
    return err or (jsonify({'ok': True}), 202)
