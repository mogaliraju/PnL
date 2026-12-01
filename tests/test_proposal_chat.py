"""Proposal chat with the presales-proposal skill (Claude API), sample library and skill publishing.
A scripted fake Claude API client; no network. Migration 0008 is applied inside the test's rolled-back transaction."""
import io
import json
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS

from pg_support import PgAppTestCase

PAYLOAD = {
    '_meta': {'id': 'acme1', 'name': 'ACME data platform'},
    'project': {'customer': 'ACME Corp', 'status': 'Draft', 'stage': 'Proposal', 'discount_pct': 0, 'industry': 'Retail'},
    'resources': [{'group': 'Data', 'role': 'Data engineer', 'level': 'L2', 'hours': 1000}],
    'rate_card': [{'level': 'L2', 'rates': {'Data': 30}}],
    'cloud4c_margin': 0.40, 'ax_margin': 0.10, 'fx_rate': 90,
}
MIGRATION = (Path(__file__).resolve().parents[1] / 'pnl' / 'migrations' / '0008_proposal_chat.sql').read_text()


def docx_bytes(*paras):
    import docx
    d = docx.Document()
    for p in paras:
        d.add_paragraph(p)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


class Block(NS):
    def to_dict(self):
        def conv(v):
            if isinstance(v, NS):
                return {k: conv(x) for k, x in vars(v).items()}
            if isinstance(v, list):
                return [conv(x) for x in v]
            return v
        return conv(self)


def reply(text, stop='end_turn', files=()):
    content = [Block(type='text', text=text)]
    for fid in files:
        content.insert(0, Block(type='bash_code_execution_tool_result', tool_use_id='srv1',
                                content=NS(type='bash_code_execution_result', stdout='', stderr='', return_code=0,
                                           content=[NS(type='bash_code_execution_output', file_id=fid)])))
    return NS(content=content, stop_reason=stop, container=NS(id='cntr_1'),
              usage=NS(input_tokens=1000, output_tokens=200))


class FakeClaude:
    def __init__(self, *turns, files=None):
        self.turns, self.calls, self.files_store = list(turns), [], dict(files or {})
        self.uploads, self.skill_calls = [], []
        self.beta = NS(messages=NS(create=self._create))
        self.files = NS(upload=self._upload, retrieve_metadata=self._meta, download=self._download, list=lambda **k: [])
        self.skills = NS(create=self._skill_create, versions=NS(create=self._version_create))

    def _create(self, **kw):
        self.calls.append(json.loads(json.dumps({k: v for k, v in kw.items() if k != 'timeout'})))
        return self.turns.pop(0) if self.turns else reply('Done.')

    def _upload(self, file):
        self.uploads.append(file[0])
        return NS(id=f'file_up_{len(self.uploads)}')

    def _meta(self, fid):
        return NS(filename=self.files_store[fid][0])

    def _download(self, fid):
        return NS(read=lambda: self.files_store[fid][1])

    def _skill_create(self, files, display_name=None):
        self.skill_calls.append(('create', [f[0] for f in files], dict(files)))
        return NS(id='skill_1', latest_version_id='skv_1')

    def _version_create(self, skill_id, files):
        self.skill_calls.append(('version', [f[0] for f in files], dict(files)))
        return NS(id=f'skv_{len(self.skill_calls)}')


STATE = '<proposal_state>\n{"module": "dataeng", "engagement_type": "greenfield", "brand": "automatonsx", "client": "ACME Corp", ' \
        '"stage": "%s", "collected": ["C1"], "missing_blocking": %s, "defaults_assumed": [], "output_file": %s}\n</proposal_state>'


class ChatCase(PgAppTestCase):
    def setUp(self):
        super().setUp()
        self.conn.execute(MIGRATION)
        os.environ['PNL_PROPOSALS_INLINE'] = '1'
        self.auth()
        self.storage.save_project_record('acme1', PAYLOAD)
        self.storage.save_project_version('acme1', 'v1', PAYLOAD)
        from pnl import proposal_chat, proposal_skill
        self.chat, self.skill = proposal_chat, proposal_skill

    def tearDown(self):
        self.chat.set_client(None)
        os.environ.pop('PNL_PROPOSALS_INLINE', None)
        super().tearDown()

    def start(self, fake):
        self.chat.set_client(fake)
        r = self.client.post('/api/projects/acme1/versions/1/proposal-chats')
        self.assertEqual(r.status_code, 201, r.data)
        return r.get_json()['chat_id']

    def say(self, cid, text, **form):
        if form:
            r = self.client.post(f'/api/proposal-chats/{cid}/messages', data={'text': text, **form},
                                 content_type='multipart/form-data')
        else:
            r = self.client.post(f'/api/proposal-chats/{cid}/messages', json={'text': text})
        self.assertEqual(r.status_code, 202, r.data)
        return self.client.get(f'/api/proposal-chats/{cid}').get_json()


class TestProposalChat(ChatCase):
    def test_interview_turn(self):
        fake = FakeClaude(reply('Which brand is this for?\n\n1. AutomatonsX\n2. Cloud4C\n\n' + STATE % ('interview', '["C2"]', 'null')))
        cid = self.start(fake)
        chat = self.say(cid, '/dataeng-proposal Fabric lakehouse for ACME')
        call = fake.calls[0]
        self.assertEqual(call['model'], 'claude-opus-5-5')
        self.assertEqual(call['container']['skills'][0]['type'], 'custom')
        self.assertEqual(call['tools'], [{'type': 'code_execution_20260521', 'name': 'code_execution'}])
        # the skill is told the engine's figures: 1000 h x $30 / (1 - 0.5) = $60,000
        self.assertIn('Total contract value: USD 60,000', call['system'])
        self.assertIn('Client: ACME Corp', call['system'])
        last = chat['messages'][-1]
        self.assertEqual(last['role'], 'assistant')
        self.assertNotIn('proposal_state', last['text'])
        self.assertEqual(chat['state']['missing_blocking'], ['C2'])
        self.assertEqual(chat['status'], 'idle')
        # the next turn sends the whole conversation in the same container
        self.say(cid, '1')
        self.assertEqual(fake.calls[1]['container']['id'], 'cntr_1')
        self.assertEqual([m['role'] for m in fake.calls[1]['messages']], ['user', 'assistant', 'user'])

    def test_build_stores_checked_docx(self):
        good = docx_bytes('ACME Corp: AutomatonsX Techno-Commercial Proposal',
                          'Project Implementation Cost: USD 60,000', 'Advance on PO (30%): USD 18,000')
        fake = FakeClaude(reply('Building now.', stop='pause_turn'),
                          reply('Here is the proposal: ACME_Proposal_V0.1.docx\n' + STATE % ('delivered', '[]', '"ACME_Proposal_V0.1.docx"'),
                                files=['file_doc1', 'file_png']),
                          files={'file_doc1': ('ACME_Proposal_V0.1.docx', good), 'file_png': ('component_arch.png', b'png')})
        cid = self.start(fake)
        chat = self.say(cid, 'go')
        self.assertEqual(len(fake.calls), 2)                          # resumed after pause_turn
        self.assertEqual(fake.calls[0]['output_config'], {'effort': 'high'})
        # two calls of 1,000 in and 200 out at Opus 5.5 prices ($4 and $20 per million) = $0.016
        self.assertEqual(chat['usage'], {'input': 2000, 'output': 400, 'cache_read': 0, 'cache_write': 0, 'cost_usd': 0.016})
        self.assertEqual(chat['messages'][-1]['usage']['cost_usd'], 0.016)
        self.assertEqual(len(chat['proposals']), 1)                   # the png is not a proposal
        checks = {c['id']: c['ok'] for c in chat['proposals'][0]['checks']}
        self.assertTrue(checks['prices'])
        self.assertTrue(checks['contract_value'])
        self.assertTrue(checks['client_named'])
        row = self.q("SELECT brand, status, chat_id, filename FROM proposal WHERE chat_id = %s", (cid,)).fetchone()
        self.assertEqual((row['brand'], row['status'], row['filename']), ('automatonsx', 'ready', 'ACME_Proposal_V0.1.docx'))
        listed = self.client.get('/api/projects/acme1/proposals').get_json()['proposals']
        self.assertEqual(listed[0]['id'], chat['proposals'][0]['id'])
        dl = self.client.get(f"/api/proposals/{listed[0]['id']}/download")
        self.assertEqual(dl.data, good)

    def test_invented_price_is_flagged(self):
        bad = docx_bytes('ACME Corp proposal', 'Total: USD 60,000', 'Optional support: USD 7,500 per month')
        fake = FakeClaude(reply('Done.', files=['f1']), files={'f1': ('ACME.docx', bad)})
        cid = self.start(fake)
        chat = self.say(cid, 'go')
        prices = next(c for c in chat['proposals'][0]['checks'] if c['id'] == 'prices')
        self.assertFalse(prices['ok'])
        self.assertIn('7,500', prices['detail'])

    def test_upload_sample_in_chat(self):
        fake = FakeClaude(reply('Thanks, I will follow that style.'))
        cid = self.start(fake)
        sample = docx_bytes('Sample proposal for Contoso. ' * 40)
        self.say(cid, 'Use this as a style sample', file=(io.BytesIO(sample), 'contoso.docx'), file_kind='sample', save_sample='1')
        content = fake.calls[0]['messages'][0]['content']
        self.assertEqual(content[1], {'type': 'container_upload', 'file_id': 'file_up_1'})
        self.assertIn('sample proposal', content[0]['text'])
        self.assertEqual(fake.uploads, ['contoso.docx'])
        # admins can also add it to the library for future proposals
        self.assertEqual(self.q("SELECT COUNT(*) AS c FROM proposal_skill_sample").fetchone()['c'], 1)

    def test_only_owner_writes_and_one_turn_at_a_time(self):
        cid = self.start(FakeClaude())
        self.q("UPDATE proposal_chat SET created_by = 'someone' WHERE id = %s", (cid,))
        r = self.client.post(f'/api/proposal-chats/{cid}/messages', json={'text': 'hi'})
        self.assertEqual(r.status_code, 400)
        self.q("UPDATE proposal_chat SET created_by = 'admin', status = 'running', updated_at = now() WHERE id = %s", (cid,))
        r = self.client.post(f'/api/proposal-chats/{cid}/messages', json={'text': 'hi'})
        self.assertIn('Wait', r.get_json()['error'])

    def test_failure_is_readable(self):
        fake = FakeClaude()
        fake.beta.messages.create = lambda **kw: (_ for _ in ()).throw(RuntimeError('boom'))
        cid = self.start(fake)
        chat = self.say(cid, 'hi')
        self.assertEqual(chat['status'], 'failed')
        self.assertIn('reference', chat['error'])

    def test_setup_problems_without_key_or_skill(self):
        self.chat.set_client(None)
        os.environ.pop('ANTHROPIC_API_KEY', None)
        j = self.client.get('/api/projects/acme1/proposal-chats').get_json()
        self.assertFalse(j['available'])
        self.assertTrue(any('ANTHROPIC_API_KEY' in p for p in j['setup_problems']))
        self.assertTrue(any('not published' in p for p in j['setup_problems']))


class TestSkillLibrary(ChatCase):
    def test_publish_with_samples_then_new_version(self):
        fake = FakeClaude()
        self.chat.set_client(fake)
        from pnl.assistant import anthropic_api
        anthropic_api.set_client(fake)
        try:
            r = self.client.post('/api/proposal-skill/samples', data={'title': 'Contoso Fabric', 'module': 'dataeng',
                                 'file': (io.BytesIO(docx_bytes('Contoso lakehouse proposal text. ' * 30)), 'contoso.docx')},
                                 content_type='multipart/form-data')
            self.assertEqual(r.status_code, 201, r.data)
            r = self.client.post('/api/proposal-skill/publish', data={'note': 'first'}, content_type='multipart/form-data')
            self.assertEqual(r.status_code, 201, r.data)
            kind, names, files = fake.skill_calls[0]
            self.assertEqual(kind, 'create')
            self.assertIn('presales-proposal/SKILL.md', names)
            self.assertIn('presales-proposal/references/ai/workflow.md', names)
            self.assertIn('presales-proposal/references/samples/INDEX.md', names)
            self.assertIn(b'Sample proposals from this team', files['presales-proposal/SKILL.md'])
            self.assertEqual(self.skill.current(), {'skill_id': 'skill_1', 'version': 'skv_1'})
            # switching the sample off and publishing again makes a new version without it
            sid = self.skill.list_samples()[0]['id']
            self.client.patch(f'/api/proposal-skill/samples/{sid}', json={'active': False})
            self.client.post('/api/proposal-skill/publish', data={}, content_type='multipart/form-data')
            kind, names, _ = fake.skill_calls[1]
            self.assertEqual(kind, 'version')
            self.assertNotIn('presales-proposal/references/samples/INDEX.md', names)
            self.assertEqual(self.skill.current()['version'], 'skv_2')
            # new chats load the newest version
            cid = self.start(fake)
            self.say(cid, 'hi')
            self.assertEqual(fake.calls[-1]['container']['skills'][0], {'type': 'custom', 'skill_id': 'skill_1', 'version': 'skv_2'})
        finally:
            anthropic_api.set_client(None)

    def test_uploaded_zip_replaces_the_skill(self):
        fake = FakeClaude()
        from pnl.assistant import anthropic_api
        anthropic_api.set_client(fake)
        try:
            def make_zip(name):
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w') as z:
                    z.writestr('presales-proposal/SKILL.md', f'---\nname: {name}\ndescription: x\n---\nNew rules.')
                    z.writestr('presales-proposal/references/new.md', 'new reference')
                    z.writestr('__MACOSX/presales-proposal/._SKILL.md', 'junk')
                return buf.getvalue()
            r = self.client.post('/api/proposal-skill/publish', data={'zip': (io.BytesIO(make_zip('other-skill')), 's.zip')},
                                 content_type='multipart/form-data')
            self.assertEqual(r.status_code, 400)
            self.assertIn('name: presales-proposal', r.get_json()['error'])
            r = self.client.post('/api/proposal-skill/publish', data={'zip': (io.BytesIO(make_zip('presales-proposal')), 's.zip')},
                                 content_type='multipart/form-data')
            self.assertEqual(r.status_code, 201, r.data)
            self.assertEqual(sorted(fake.skill_calls[0][1]), ['presales-proposal/SKILL.md', 'presales-proposal/references/new.md'])
            # the uploaded skill stays the base for later publishes, and can be downloaded
            dl = self.client.get('/api/proposal-skill/download')
            self.assertIn('presales-proposal/references/new.md', zipfile.ZipFile(io.BytesIO(dl.data)).namelist())
        finally:
            anthropic_api.set_client(None)

    def test_admin_only(self):
        self.client.post('/api/logout')
        with self.client.session_transaction() as s:
            s.update(user='viewer', role='user', name='Viewer')
        self.assertEqual(self.client.get('/api/proposal-skill').status_code, 403)
        self.assertEqual(self.client.post('/api/proposal-skill/publish').status_code, 403)


def test_cost_includes_cache_tokens():
    from pnl import proposal_chat
    resp = NS(usage=NS(input_tokens=10_000, output_tokens=2_000, cache_read_input_tokens=50_000, cache_creation_input_tokens=8_000))
    u = proposal_chat.usage_of(resp, 'claude-opus-5-5')
    # 10k x $4 + 2k x $20 + 50k x $0.20 + 8k x $5, per million
    assert u['cost_usd'] == round((40_000 + 40_000 + 10_000 + 40_000) / 1e6, 4)
