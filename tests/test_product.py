"""Regression coverage for the working application and deterministic validation."""
import pytest
from pydantic import ValidationError
from app.schemas import ReadingIn
from app.config import get_settings

# Small deterministic unit tests: one input schema, one expected result.
def test_reading_accepts_valid_values():
    assert ReadingIn(heart_rate=72, oxygen=97).heart_rate == 72

@pytest.mark.parametrize('values', [{'heart_rate': 0, 'oxygen': 97}, {'heart_rate': 72, 'oxygen': 101}])
def test_reading_rejects_invalid_values(values):
    with pytest.raises(ValidationError):
        ReadingIn(**values)

async def test_product_routes_and_privacy(api):
    assert (await api.http.get('/')).headers['location'] == '/ui/product/index.html'
    assert (await api.http.get('/ui/product/index.html')).status_code == 200
    assert (await api.http.get('/readings/history')).status_code == 401
    assert (await api.http.get('/readings/history', headers=api.samira)).status_code == 403
    data = (await api.http.get('/readings/history', headers=api.aalia)).json()
    assert data[0]['heart_rate'] == 72

async def test_new_patient_registration_and_persistence(api):
    r = await api.http.post('/auth/register', json={'name':'Test Patient','phone':'+212600000040','email':'new@example.com','password':'Classroom-test-123'})
    assert r.status_code == 201
    headers={'Authorization':'Bearer '+r.json()['access_token']}
    assert (await api.http.get('/readings/history',headers=headers)).json() == []
    assert (await api.http.put('/me/profile',headers=headers,json={'name':'Updated Patient','phone':'+212600000041'})).status_code == 200
    assert (await api.http.get('/auth/me',headers=headers)).json()['name'] == 'Updated Patient'
    await api.http.post('/readings',headers=headers,json={'heart_rate':75,'oxygen':98})
    rows=(await api.http.get('/readings/history',headers=headers)).json()
    assert len(rows)==1 and rows[0]['heart_rate']==75
    assert len((await api.http.get('/readings/history',headers=api.aalia)).json())==1

async def test_new_caregiver_needs_login_password(api):
    r=await api.http.post('/me/caregivers',headers=api.aalia,json={'name':'New Caregiver','email':'care@example.com','phone':'+212600000020'})
    assert r.status_code==422

async def test_global_demo_controls_disabled_for_product(api):
    s=get_settings();old=s.enable_global_demo_tools;s.enable_global_demo_tools=False
    try:
        assert (await api.http.post('/simulator/reset',headers=api.aalia)).status_code==403
        assert (await api.http.post('/simulator/skip',headers=api.aalia)).status_code==403
        assert (await api.http.get('/simulator/outbox',headers=api.aalia)).status_code==403
        assert (await api.http.post('/simulator/reading',headers=api.aalia,json={'heart_rate':72,'oxygen':97})).status_code==201
    finally:
        s.enable_global_demo_tools=old

async def test_model_failure_falls_back_to_caregiver_support(api):
    from app.agent import orchestrator as orch
    from tests.conftest import trigger, state
    class UnavailableModel:
        async def next(self, facts):
            raise RuntimeError('Provider unavailable')
    orch.set_model(UnavailableModel())
    await trigger(api)
    alert=(await state(api))['alert']
    assert alert['outcome']=='notify_caregiver'
    assert alert['state']=='awaiting_approval'
    assert alert['uncertain'] is True
