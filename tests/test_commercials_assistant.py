"""Commercials assistant: proposal in, draft resource plan per phase out (design/COMMERCIALS_ASSISTANT.md).
A scripted fake Claude API client; no network. Migration 0009 is applied inside the test's rolled-back transaction."""
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS

from pg_support import PgAppTestCase

MIGRATION = (Path(__file__).resolve().parents[1] / 'pnl' / 'migrations' / '0009_commercials_chat.sql').read_text()
RATE_CARD = [{'level': 'L1', 'rates': {'Data': 20, 'BI': 18}}, {'level': 'L2', 'rates': {'Data': 30}}]
SNAPSHOT = {'project': {'customer': 'Pathology Asia', 'industry': 'Healthcare'}, '_meta': {'name': 'Data Lake + AI'},
            'resources': [], 'rate_card': RATE_CARD, 'rate_card_version': 1, 'calc_mode': 'v2'}
PROPOSAL = (b'Phase 1 Discovery (month 1): workshops and source analysis.\n'
            b'Phase 2 Build (months 2-4): lakehouse, 12 sources, Power BI reports.\n'
            b'Fabric F64 capacity licence USD 5,000 per month, paid by the client through us.')


class B(dict):
    def to_dict(self):
        return dict(self)


def resp(*blocks, stop='end_turn'):
    return NS(content=[B(b) for b in blocks], stop_reason=stop,
              usage=NS(input_tokens=1000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0))


def text(t):
    return {'type': 'text', 'text': t}


def tool(name, inp, tid='tu1'):
    return {'type': 'tool_use', 'id': tid, 'name': name, 'input': inp}


GOOD = {
    'summary': 'Two phases.', 'hours_per_month': 176, 'assumptions': ['Offshore team'],
    'phases': [{'name': 'Discovery', 'start_month': 1, 'duration_months': 1, 'scope': 'Workshops'},
               {'name': 'Build', 'start_month': 2, 'duration_months': 3, 'scope': 'Lakehouse and reports'}],
    'resources': [
        {'phase': 'Discovery', 'category': 'Data', 'role': 'Data engineer', 'level': 'L2', 'fte': 1, 'months': 1, 'rationale': 'Source analysis'},
        {'phase': 'Build', 'category': 'data', 'role': 'data engineer', 'level': 'l1', 'fte': 2, 'months': 3, 'rationale': '12 sources'},
        {'phase': 'Build', 'category': 'BI', 'role': 'BI developer', 'level': 'L1', 'fte': 0.5, 'months': 2, 'rationale': 'Reports'},
    ],
    'other_costs': [
        {'type': 'license', 'label': 'Fabric F64 capacity', 'amount_usd': 15000, 'license_type': 'Platform', 'source': 'Commercial section'},
        {'type': 'travel', 'label': 'Kick-off travel', 'amount_usd': None, 'license_type': None, 'source': 'Assumed'},
    ],
}


class FakeClaude:
    def __init__(self, *turns):
        self.turns, self.calls, self.uploads = list(turns), [], []
        self.beta = NS(messages=NS(create=self._create))
        self.files = NS(upload=self._upload)

    def _create(self, **kw):
        self.calls.append(json.loads(json.dumps({k: v for k, v in kw.items() if k != 'timeout'})))
        nxt = self.turns.pop(0) if self.turns else resp(text('Done.'))
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    def _upload(self, file):
        self.uploads.append(file)
        return NS(id=f'file_{len(self.uploads)}')


class Case(PgAppTestCase):
    def setUp(self):
        super().setUp()
        self.conn.execute(MIGRATION)
        os.environ['PNL_PROPOSALS_INLINE'] = '1'
        self.auth()
        from pnl import commercials_assistant
        self.ca = commercials_assistant

    def tearDown(self):
        self.ca.set_client(None)
        os.environ.pop('PNL_PROPOSALS_INLINE', None)
        super().tearDown()

    def start(self, fake, filename='proposal.txt', data=PROPOSAL, msg='', status=201):
        import io
        self.ca.set_client(fake)
        form = {'text': msg, 'snapshot': json.dumps(SNAPSHOT), 'project_id': ''}
        if filename:
            form['file'] = (io.BytesIO(data), filename)
        r = self.client.post('/api/commercials-chats', data=form, content_type='multipart/form-data')
        self.assertEqual(r.status_code, status, r.data)
        return r.get_json().get('chat_id')

    def chat(self, cid):
        return self.client.get(f'/api/commercials-chats/{cid}').get_json()

    def say(self, cid, t, status=202):
        r = self.client.post(f'/api/commercials-chats/{cid}/messages', json={'text': t})
        self.assertEqual(r.status_code, status, r.data)
        return self.chat(cid)


class TestCommercialsAssistant(Case):
    def test_questions_then_draft_priced_by_engine(self):
        fake = FakeClaude(
            resp(text('Two things first.'), tool('ask_questions', {'questions': [
                {'question': 'Offshore or onsite?', 'why': 'Changes levels.', 'options': ['Offshore', 'Onsite']}]}), stop='tool_use'),
            resp(tool('propose_draft', GOOD, 'tu2'), stop='tool_use'),
            resp(text('Drafted two phases. Check the build team size.')))
        cid = self.start(fake)
        c = self.chat(cid)
        self.assertEqual(c['status'], 'idle')
        self.assertEqual(c['pending']['questions'][0]['options'], ['Offshore', 'Onsite'])
        self.assertEqual(c['messages'][-1]['questions'][0]['question'], 'Offshore or onsite?')
        self.assertIsNone(c['draft'])

        first = fake.calls[0]
        self.assertEqual(first['model'], 'claude-opus-5-5')
        self.assertEqual(first['fallbacks'], 'default')
        self.assertEqual(first['tool_choice'], {'type': 'auto', 'disable_parallel_tool_use': True})
        self.assertEqual([t['name'] for t in first['tools']], ['ask_questions', 'propose_draft'])
        doc = first['messages'][0]['content'][0]
        self.assertEqual(doc['type'], 'document')
        self.assertIn('Phase 2 Build', doc['source']['data'])
        system = first['system'][0]['text']
        self.assertIn('Data engineer', system)
        self.assertIn('BI: levels L1.', system)                    # BI has no L2 rate, so L2 isn't offered
        self.assertIn('Pathology Asia', system)
        for rate in ('$', 'USD 20', 'USD 30', 'rate_usd'):         # the model never sees rates
            self.assertNotIn(rate, system)

        c = self.say(cid, 'Offshore')
        answer = fake.calls[1]['messages'][2]['content'][0]
        self.assertEqual(answer, {'type': 'tool_result', 'tool_use_id': 'tu1', 'content': 'Offshore'})
        self.assertIsNone(c['pending'])
        d = c['draft']
        self.assertEqual([(l['phase'], l['group'], l['role'], l['level'], l['hours']) for l in d['resources']], [
            ('Discovery', 'Data', 'Data engineer', 'L2', 176),
            ('Build', 'Data', 'Data engineer', 'L1', 1056),           # 2 FTE x 3 months x 176, names matched case-insensitively
            ('Build', 'BI', 'BI developer', 'L1', 176)])
        self.assertEqual([l['cost'] for l in d['resources']], [5280, 21120, 3168])
        self.assertEqual([(p['name'], p['hours'], p['cost']) for p in d['phases']], [('Discovery', 176, 5280), ('Build', 1232, 24288)])
        self.assertEqual(d['totals']['to_confirm'], 1)
        self.assertEqual(d['totals']['months'], 4)
        self.assertEqual(d['other_costs'][1]['amount'], None)
        self.assertEqual(c['messages'][-1]['text'], 'Drafted two phases. Check the build team size.')
        self.assertTrue(c['messages'][-1]['draft'])
        accepted = fake.calls[2]['messages'][-1]['content'][0]
        self.assertIn('Draft accepted', accepted['content'])
        self.assertGreater(c['usage']['cost_usd'], 0)

    def test_rejected_lines_go_back_to_the_model(self):
        bad = json.loads(json.dumps(GOOD))
        bad['resources'][0]['role'] = 'Astronaut'
        bad['resources'][2]['level'] = 'L2'                         # BI has no L2 rate
        bad['resources'][1]['months'] = 5                           # longer than Build
        fake = FakeClaude(resp(tool('propose_draft', bad), stop='tool_use'),
                          resp(tool('propose_draft', GOOD, 'tu2'), stop='tool_use'), resp(text('Fixed.')))
        cid = self.start(fake)
        err = fake.calls[1]['messages'][-1]['content'][0]
        self.assertTrue(err['is_error'])
        self.assertIn('"Astronaut" is not an active role in Data', err['content'])
        self.assertIn('level "L2" has no rate for BI', err['content'])
        self.assertIn('longer than phase "Build"', err['content'])
        c = self.chat(cid)
        self.assertEqual(len(c['draft']['resources']), 3)

    def test_pdf_goes_through_files_api(self):
        fake = FakeClaude(resp(text('Please describe the phases; the PDF has none.')))
        cid = self.start(fake, 'proposal.pdf', b'%PDF-1.4 fake')
        self.assertEqual(fake.uploads[0][0], 'proposal.pdf')
        doc = fake.calls[0]['messages'][0]['content'][0]
        self.assertEqual(doc['source'], {'type': 'file', 'file_id': 'file_1'})
        self.assertEqual(self.chat(cid)['source_name'], 'proposal.pdf')

    def test_text_only_start_and_bad_files(self):
        self.start(FakeClaude(), filename=None, msg='short', status=400)
        self.start(FakeClaude(), filename='deck.pptx', status=400)
        cid = self.start(FakeClaude(resp(text('Ok.'))), filename=None,
                         msg='Three phases: assess for one month, build for four, then two months of support.')
        self.assertEqual(self.chat(cid)['status'], 'idle')

    def test_only_owner_writes_and_failure_can_be_retried(self):
        fake = FakeClaude(RuntimeError('boom'), resp(text('Back again.')))
        cid = self.start(fake)
        c = self.chat(cid)
        self.assertEqual(c['status'], 'failed')
        self.assertIn('Try again', c['error'])
        self.auth('viewer')
        self.say(cid, 'hello', status=400)
        self.assertEqual(self.client.post(f'/api/commercials-chats/{cid}/retry').status_code, 400)
        self.auth('admin')
        self.assertEqual(self.client.post(f'/api/commercials-chats/{cid}/retry').status_code, 202)
        c = self.chat(cid)
        self.assertEqual((c['status'], c['messages'][-1]['text']), ('idle', 'Back again.'))
        self.assertEqual(len(fake.calls[1]['messages']), 1)          # retry adds nothing to the conversation

    def test_project_id_attached_after_first_save_and_listed(self):
        cid = self.start(FakeClaude(resp(text('Hi.'))))
        self.client.post(f'/api/commercials-chats/{cid}/messages', json={'text': 'More detail', 'project_id': 'p1'})
        r = self.client.get('/api/commercials-assistant?project_id=p1').get_json()
        self.assertTrue(r['available'])
        self.assertEqual([c['id'] for c in r['chats']], [cid])

    def test_setup_problems_without_key(self):
        os.environ.pop('ANTHROPIC_API_KEY', None)
        self.assertIn('ANTHROPIC_API_KEY', ' '.join(self.ca.setup_problems()))
        r = self.client.post('/api/commercials-chats', data={'text': 'x' * 40, 'snapshot': json.dumps(SNAPSHOT)},
                             content_type='multipart/form-data')
        self.assertEqual(r.status_code, 503)

    def test_demo_client_round_trip(self):
        os.environ['PNL_COMMERCIALS_FAKE'] = '1'
        try:
            cid = self.start(None)
            self.assertTrue(self.chat(cid)['pending'])
            c = self.say(cid, 'Offshore')
            self.assertEqual([p['name'] for p in c['draft']['phases']], ['Discover', 'Build', 'Hypercare'])
        finally:
            os.environ.pop('PNL_COMMERCIALS_FAKE', None)


PROJECT = {'_meta': {'id': 'pa1', 'name': 'Data Lake + AI'},
           'project': {'customer': 'Pathology Asia', 'status': 'Draft', 'discount_pct': 0},
           'resources': [{'group': 'Data', 'role': 'Data engineer', 'level': 'L2', 'hours': 1000}],
           'rate_card': RATE_CARD, 'cloud4c_margin': 0.30, 'ax_margin': 0.20, 'calc_mode': 'v2'}


def docx_bytes(*paras):
    import io
    import docx
    d = docx.Document()
    for p in paras:
        d.add_paragraph(p)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


class TestUploadedProposals(Case):
    def setUp(self):
        super().setUp()
        self.storage.save_project_record('pa1', PROJECT)
        self.storage.save_project_version('pa1', 'v1', PROJECT)
        from pnl import engine
        self.cv = round(float(engine.calculate(PROJECT).contract_value))      # 30000 / 0.5 = 60,000

    def up(self, name, data, status=201, **form):
        import io
        r = self.client.post('/api/projects/pa1/proposals/upload', data={'file': (io.BytesIO(data), name), 'version_no': '1', **form},
                             content_type='multipart/form-data')
        self.assertEqual(r.status_code, status, r.data)
        return r.get_json()

    def test_word_upload_is_kept_and_checked_against_the_pnl(self):
        self.assertEqual(self.cv, 60000)
        pid = self.up('Pathology Asia proposal.docx', docx_bytes('AutomatonsX proposal for Pathology Asia.',
                                                                 'Total contract value: USD 60,000.'))['proposal_id']
        rows = self.client.get('/api/projects/pa1/proposals').get_json()['proposals']
        p = next(x for x in rows if x['id'] == pid)
        self.assertEqual((p['status'], p['engagement_type'], p['brand'], p['version_no']), ('ready', 'uploaded', 'automatonsx', 1))
        ok = {c['id']: c['ok'] for c in p['checks']}
        self.assertTrue(ok['prices'] and ok['contract_value'] and ok['client_named'])
        self.assertNotIn('style', ok)                                  # house style is only for documents the app writes
        d = self.client.get(f'/api/proposals/{pid}/download')
        self.assertEqual(d.status_code, 200)
        self.assertIn('wordprocessingml', d.headers['Content-Type'])

    def test_wrong_prices_are_flagged_and_bad_files_refused(self):
        pid = self.up('old.docx', docx_bytes('Cloud4C offer for Pathology Asia. Total USD 75,500.'))['proposal_id']
        p = next(x for x in self.client.get('/api/projects/pa1/proposals').get_json()['proposals'] if x['id'] == pid)
        self.assertEqual(p['brand'], 'cloud4c')
        self.assertFalse({c['id']: c['ok'] for c in p['checks']}['prices'])
        self.assertIn('error', self.up('deck.pptx', b'x', status=400))
        self.assertIn('not saved', self.client.post('/api/projects/pa1/proposals/upload', data={
            'file': (__import__('io').BytesIO(b'%PDF'), 'a.pdf'), 'version_no': '9'}, content_type='multipart/form-data').get_json()['error'])

    def test_pdf_upload_downloads_as_pdf(self):
        import io
        from pypdf import PdfWriter
        w, buf = PdfWriter(), io.BytesIO()
        w.add_blank_page(width=200, height=200)
        w.write(buf)
        pid = self.up('scan.pdf', buf.getvalue(), brand='automatonsx')['proposal_id']
        d = self.client.get(f'/api/proposals/{pid}/download')
        self.assertEqual(d.headers['Content-Type'], 'application/pdf')

    def test_commercials_assistant_reads_a_kept_proposal(self):
        pid = self.up('scope.docx', docx_bytes('Phase 1 Discovery for one month, then Build for three months with two data engineers.',
                                               'Pathology Asia, USD 60,000.'))['proposal_id']
        fake = FakeClaude(resp(text('Got it.')))
        self.ca.set_client(fake)
        r = self.client.post('/api/commercials-chats', data={'snapshot': json.dumps(PROJECT), 'project_id': 'pa1', 'proposal_id': str(pid)},
                             content_type='multipart/form-data')
        self.assertEqual(r.status_code, 201, r.data)
        doc = fake.calls[0]['messages'][0]['content'][0]
        self.assertIn('Build for three months', doc['source']['data'])
        other = self.client.post('/api/commercials-chats', data={'snapshot': json.dumps(PROJECT), 'project_id': 'someone-else',
                                                                 'proposal_id': str(pid)}, content_type='multipart/form-data')
        self.assertEqual(other.status_code, 400)
