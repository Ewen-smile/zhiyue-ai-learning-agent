"""V1.7.3 offline regression tests. No model calls or real learning data.
Run: python -m pytest -q tests/test_mvp.py
Model outputs are controlled fixtures; these tests do not measure AI quality.
"""
from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent
import db
from app import app

GOAL = dict(topic='Python 编程', level='刚开始了解', objective='掌握 Python 基本语法和函数', focus_question='如何使用函数')
PLAN = [dict(title=title, subtitle='学习此模块的基础概念和实践方法',
             core='通过具体示例理解知识概念，练习关键步骤并检查自己的理解是否正确。',
             points=['理解基础概念', '完成实际练习', '总结常见问题'])
        for title in ('Python 变量', '条件语句', '循环结构', '函数定义')]
QUIZ = dict(question='Python 中如何定义一个函数？', options=['class', 'def', 'import', 'while'],
            correct='b', short_question='请说明 Python 函数的定义和调用过程。',
            reference_answer='使用 def 定义函数，设置参数和函数体，使用函数名称和参数调用函数。',
            key_points=['使用 def 定义', '通过函数名调用'])

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(db, 'DB_PATH', tmp_path / 'test.sqlite3')
    monkeypatch.setattr(agent, 'API_KEY', '')
    # Even if a future change invokes a model unexpectedly, do not call the network.
    monkeypatch.setattr(agent, '_client', lambda: pytest.fail('Offline test attempted a real model request'))
    with TestClient(app) as c:
        yield c

@pytest.fixture
def planned(client, monkeypatch):
    monkeypatch.setattr(agent, 'API_KEY', 'offline-test-only')
    monkeypatch.setattr(agent, '_json_model', AsyncMock(return_value={'steps': deepcopy(PLAN)}))
    res = client.post('/api/goal', json=GOAL)
    assert res.status_code == 200, res.text
    return client.get('/api/state').json()['profile']['active_lesson']


def test_empty_initial_state(client):
    s = client.get('/api/state').json()
    assert s['profile']['topic'] == '' and s['profile']['active_lesson'] == ''
    assert s['lessons'] == [] and s['latest_quiz'] is None
    assert s['actual_quiz_count'] == 0 and not s['has_ai_path']
    assert client.get('/api/health').json()['mode'] == 'demo'


def test_disconnected_goal_refused(client):
    assert client.post('/api/goal', json=GOAL).status_code == 503
    assert client.get('/api/state').json()['lessons'] == []


def test_goal_and_refine(client, planned, monkeypatch):
    s = client.get('/api/state').json()
    assert s['profile']['objective'] == GOAL['objective']
    assert len(s['lessons']) == 4 and s['has_ai_path']
    assert client.get('/api/lesson/' + planned).status_code == 200
    old_id = s['plan_id']
    model = AsyncMock(return_value={'steps': deepcopy(PLAN)})
    monkeypatch.setattr(agent, '_json_model', model)
    res = client.post('/api/path/refine', json={'focus_question':'重点学习 Python 函数'})
    assert res.status_code == 200, res.text
    assert res.json()['plan_id'] != old_id
    assert model.await_args.args[1]['focus_question'] == '重点学习 Python 函数'


def test_invalid_plan_preserves_old_path(client, planned, monkeypatch):
    before = client.get('/api/state').json()
    monkeypatch.setattr(agent, '_json_model', AsyncMock(return_value={'steps': []}))
    assert client.post('/api/path/refine', json={'focus_question':'调整学习重点'}).status_code == 502
    after = client.get('/api/state').json()
    assert before['plan_id'] == after['plan_id'] and before['lessons'] == after['lessons']


def test_chat_persistence(client, planned, monkeypatch):
    tutor = AsyncMock(return_value=('这是一个模拟的辅导回答。', 'ai', 1))
    monkeypatch.setattr(agent, 'respond', tutor)
    r = client.post('/api/chat', json={'message':'再讲简单一点','lesson_slug':planned})
    assert r.status_code == 200 and r.json()['tool_count'] == 1
    messages = client.get('/api/state').json()['messages']
    assert [m['role'] for m in messages] == ['user','assistant']
    assert messages[-1]['content'] == '这是一个模拟的辅导回答。'
    assert client.post('/api/chat', json={'message':'你好','lesson_slug':'not-a-lesson'}).status_code == 400


def generate(client, slug, monkeypatch):
    monkeypatch.setattr(agent, '_json_model', AsyncMock(return_value=deepcopy(QUIZ)))
    r = client.post('/api/quiz/generate', json={'lesson_slug':slug})
    assert r.status_code == 200, r.text
    q = r.json()
    assert not {'correct','reference_answer','key_points'}.intersection(q)
    return q['quiz_id']


def grade_fixture(score):
    return dict(short_answer_score=score, concept=80, flow=80, application=80,
                concept_label='概念理解', flow_label='逻辑表达', application_label='应用能力',
                summary='本次学习测验的固定测试反馈', good='已理解函数定义',
                improve='继续练习函数调用', next='对照要点进行练习',
                weak_points=[] if score==60 else ['函数调用步骤不完整'])


def submit(client, slug, monkeypatch, score):
    qid = generate(client, slug, monkeypatch)
    monkeypatch.setattr(agent, '_json_model', AsyncMock(return_value=grade_fixture(score)))
    payload = dict(quiz_id=qid, choice='b', short_answer='使用 def 定义并调用函数', lesson_slug=slug)
    r = client.post('/api/quiz/submit', json=payload)
    assert r.status_code == 200, r.text
    assert client.post('/api/quiz/submit', json=payload).status_code == 409
    return r.json()


def test_quiz_id_and_lesson_required(client, planned, monkeypatch):
    qid = generate(client, planned, monkeypatch)
    payload = dict(choice='b', short_answer='使用 def 定义函数', lesson_slug=planned)
    assert client.post('/api/quiz/submit', json=payload).status_code == 422
    assert client.post('/api/quiz/submit', json=payload | {'quiz_id':qid+999}).status_code == 404
    other = client.get('/api/state').json()['lessons'][1]['slug']
    assert client.post('/api/quiz/submit', json=payload | {'quiz_id':qid,'lesson_slug':other}).status_code == 404


def test_grade_failure_does_not_save_score(client, planned, monkeypatch):
    qid = generate(client, planned, monkeypatch)
    monkeypatch.setattr(agent, '_json_model', AsyncMock(side_effect=RuntimeError('fixture failure')))
    r = client.post('/api/quiz/submit', json=dict(quiz_id=qid,choice='b',short_answer='使用 def 定义函数',lesson_slug=planned))
    assert r.status_code == 502
    assert client.get('/api/state').json()['actual_quiz_count'] == 0


def propose(client, monkeypatch, action):
    # Stub the model/tool orchestration, but use the actual database proposal and decision flow.
    async def fake_recommend():
        ctx = db.latest_quiz_context()
        rec_id = db.save_agent_recommendation(ctx['quiz']['id'],ctx['lesson']['slug'],ctx['plan_id'],action,
                                               '固定测试建议','函数调用' if action=='review' else '', ['练习一次'],2,'fixture')
        return {'id':rec_id,'action':action}
    monkeypatch.setattr(agent,'recommend_next_step',fake_recommend)
    r = client.post('/api/agent/recommend')
    assert r.status_code == 200, r.text
    rid = r.json()['id']
    assert client.post('/api/agent/recommend').json()['reused'] is True
    return f'/api/agent/recommendation/{rid}/decision'


def test_low_score_review_after_confirmation(client, planned, monkeypatch):
    q = submit(client, planned, monkeypatch, 15)
    assert q['score'] == 55 and q['next_action'] == 'review' and q['weak_points']
    s = client.get('/api/state').json()
    assert s['actual_quiz_count'] == 1 and s['lessons'][0]['status'] == '待巩固'
    path = propose(client, monkeypatch, 'review')
    assert client.get('/api/state').json()['review_tasks'] == []
    assert client.post(path, json={'decision':'accept'}).json()['action'] == 'review'
    assert len(client.get('/api/state').json()['review_tasks']) == 1
    assert client.post(path, json={'decision':'accept'}).status_code == 409


@pytest.mark.parametrize('decision', ['accept','reject'])
def test_mastery_requires_user_confirmation(client, planned, monkeypatch, decision):
    q = submit(client, planned, monkeypatch, 60)
    assert q['score'] == 100 and not q['weak_points'] and q['next_action'] == 'continue'
    s = client.get('/api/state').json()
    assert s['lessons'][0]['status'] == '已掌握' and s['profile']['active_lesson'] == planned
    path = propose(client, monkeypatch, 'continue')
    assert client.get('/api/state').json()['profile']['active_lesson'] == planned
    assert client.post(path, json={'decision':decision}).status_code == 200
    after = client.get('/api/state').json()
    assert after['profile']['active_lesson'] == (s['lessons'][1]['slug'] if decision=='accept' else planned)
    assert client.post(path, json={'decision':decision}).status_code == 409
