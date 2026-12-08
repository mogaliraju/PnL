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
