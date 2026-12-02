import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password, verify_password
from app.database.database import SessionLocal
from app.main import app
from app.models.calendar import AdminUser, Calendar

client = TestClient(app)


def test_admin_login_and_calendar_can_be_created() -> None:
    response = client.post(
        '/api/auth/admin/login',
        json={'email': 'admin@adventcalendar.local', 'password': 'admin123'},
    )
    assert response.status_code == 200
    assert 'admin_session=' in response.headers.get('set-cookie', '')
    assert 'Path=/' in response.headers.get('set-cookie', '')

    slug = f'calendario-prueba-{uuid.uuid4().hex[:8]}'
    created = client.post(
        '/api/calendars',
        json={
            'name': 'Calendario de prueba',
            'slug': slug,
            'description': 'Prueba de creación',
            'password': 'secret123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
        },
    )
    assert created.status_code == 201
    assert created.json()['slug'] == slug


def test_calendar_creation_defaults_missing_start_and_end_dates() -> None:
    login = client.post('/api/auth/admin/login', json={'email': 'admin@adventcalendar.local', 'password': 'admin123'})
    admin_id = login.json()['admin_id']
    slug = f'calendario-default-dates-{uuid.uuid4().hex[:8]}'

    response = client.post(
        '/api/calendars',
        headers={'X-Admin-Session': str(admin_id)},
        json={
            'name': 'Calendario con fechas por defecto',
            'slug': slug,
            'description': 'Debe crear fechas por defecto',
            'theme': 'romantic',
            'duration_days': 7,
            'is_published': True,
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data['start_date'] is not None
    assert data['end_date'] is not None
    assert datetime.fromisoformat(data['end_date']) >= datetime.fromisoformat(data['start_date'])


def test_https_frontend_receives_cross_site_cookies() -> None:
    response = client.post(
        '/api/auth/admin/login',
        json={'email': 'admin@adventcalendar.local', 'password': 'admin123'},
        headers={'origin': 'https://adventcalendar.franrvguijo.workers.dev'},
    )
    assert response.status_code == 200
    set_cookie = response.headers.get('set-cookie', '').lower()
    assert 'admin_session=' in set_cookie
    assert 'samesite=none' in set_cookie
    assert 'secure' in set_cookie


def test_cors_allows_any_https_origin_for_cross_site_requests() -> None:
    response = client.options(
        '/api/auth/admin/me',
        headers={
            'Origin': 'https://example.com',
            'Access-Control-Request-Method': 'GET',
            'Access-Control-Request-Headers': 'cookie,authorization',
        },
    )
    assert response.status_code == 200
    assert response.headers.get('access-control-allow-origin') == 'https://example.com'
    assert 'GET' in response.headers.get('access-control-allow-methods', '')
    assert 'authorization' in response.headers.get('access-control-allow-headers', '').lower()


def test_admin_session_header_is_accepted_without_cookie() -> None:
    email = f'admin-header-{uuid.uuid4().hex[:8]}@example.com'
    login = client.post('/api/auth/admin/register', json={'name': 'Admin Header', 'email': email, 'password': 'secure-pass-123'})
    assert login.status_code == 200
    admin_id = login.json()['admin_id']

    calendars = client.get('/api/calendars', headers={'X-Admin-Session': str(admin_id)})
    assert calendars.status_code == 200

    me = client.get('/api/auth/admin/me', headers={'X-Admin-Session': str(admin_id)})
    assert me.status_code == 200
    assert me.json()['email'] == email


def test_calendar_access_code_redirects_to_calendar() -> None:
    client.post('/api/auth/admin/login', json={'email': 'admin@adventcalendar.local', 'password': 'admin123'})
    slug = f'calendario-codigo-{uuid.uuid4().hex[:8]}'
    password = 'acceso-unico-123'
    created = client.post(
        '/api/calendars',
        json={
            'name': 'Calendario código',
            'slug': slug,
            'description': 'Prueba de acceso por código',
            'password': password,
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 8,
            'is_published': True,
        },
    )
    assert created.status_code == 201

    response = client.post('/api/auth/calendar/access', json={'password': password})
    assert response.status_code == 200
    assert response.json()['slug'] == slug


def test_public_calendar_access_works_with_fallback_header() -> None:
    login = client.post('/api/auth/admin/login', json={'email': 'admin@adventcalendar.local', 'password': 'admin123'})
    admin_id = login.json()['admin_id']
    slug = f'calendario-cabecera-{uuid.uuid4().hex[:8]}'
    password = 'acceso-header-123'
    created = client.post(
        '/api/calendars',
        headers={'X-Admin-Session': str(admin_id)},
        json={
            'name': 'Calendario cabecera',
            'slug': slug,
            'description': 'Prueba del acceso por cabecera',
            'password': password,
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
        },
    )
    assert created.status_code == 201

    response = client.get(
        f'/api/public/calendars/{slug}/days',
        headers={'X-Calendar-Access': slug},
    )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_calendar_login_exposes_access_headers_for_browser_fallback() -> None:
    slug = f'calendario-header-fallback-{uuid.uuid4().hex[:8]}'
    password = 'fallback-access-456'
    admin_login = client.post('/api/auth/admin/login', json={'email': 'admin@adventcalendar.local', 'password': 'admin123'})
    admin_id = admin_login.json()['admin_id']

    created = client.post(
        '/api/calendars',
        headers={'X-Admin-Session': str(admin_id)},
        json={
            'name': 'Calendario con headers',
            'slug': slug,
            'description': 'Prueba del fallback de navegador',
            'password': password,
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
        },
    )
    assert created.status_code == 201

    response = client.post(
        f'/api/auth/calendar/{slug}/login',
        json={'password': password},
        headers={'origin': 'https://adventcalendar-dyp.pages.dev'},
    )
    assert response.status_code == 200
    assert response.headers.get('x-calendar-access', '').lower() == slug.lower()
    assert 'x-calendar-access' in (response.headers.get('access-control-expose-headers') or '').lower()
    assert 'x-admin-session-id' in (response.headers.get('access-control-expose-headers') or '').lower()


def test_fran_demo_admin_login_works() -> None:
    response = client.post('/api/auth/admin/login', json={'email': 'franrvguijo@gmail.com', 'password': 'fran12345'})
    assert response.status_code == 200
    assert response.json()['message'] == 'Autenticación exitosa'


def test_public_calendar_is_exposed() -> None:
    response = client.get('/api/public/calendars/luchi-demo')
    assert response.status_code == 200
    assert response.json()['name'] == 'Luchi'


def test_known_admin_password_is_not_reseeded_on_startup() -> None:
    email = 'franrvguijo@gmail.com'
    session = SessionLocal()
    admin = session.scalar(select(AdminUser).where(AdminUser.email == email))
    assert admin is not None

    original_hash = admin.password_hash
    custom_password = 'custom-password-123'
    admin.password_hash = hash_password(custom_password)
    session.commit()

    try:
        from app.services.demo_data import ensure_known_admins

        ensure_known_admins(session)
        session.commit()

        refreshed = session.scalar(select(AdminUser).where(AdminUser.email == email))
        assert refreshed is not None
        assert verify_password(custom_password, refreshed.password_hash) is True
    finally:
        admin.password_hash = original_hash
        session.commit()
        session.close()


def test_admin_password_reset_persists_new_password(monkeypatch) -> None:
    email = f'admin-reset-{uuid.uuid4().hex[:8]}@example.com'
    client.post('/api/auth/admin/register', json={'name': 'Reset Admin', 'email': email, 'password': 'old-pass-123'})
    monkeypatch.setattr('app.api.routers.auth.generate_password_reset_token', lambda: 'fixed-reset-token-123')

    response = client.post('/api/auth/admin/request-password-reset', json={'email': email})
    assert response.status_code == 200
    assert response.json()['message'].startswith('Si existe una cuenta')

    admin = SessionLocal().scalar(select(AdminUser).where(AdminUser.email == email))
    assert admin is not None
    assert admin.password_reset_token_hash is not None
    assert admin.password_reset_expires_at is not None

    reset_response = client.post(
        '/api/auth/admin/reset-password',
        json={'token': 'fixed-reset-token-123', 'new_password': 'new-pass-456', 'confirm_password': 'new-pass-456'},
    )
    assert reset_response.status_code == 200
    assert reset_response.json()['message'] == 'Contraseña restablecida correctamente'

    refreshed = SessionLocal().scalar(select(AdminUser).where(AdminUser.email == email))
    assert refreshed is not None
    assert refreshed.password_reset_token_hash is None
    assert refreshed.password_reset_expires_at is None

    login_response = client.post('/api/auth/admin/login', json={'email': email, 'password': 'new-pass-456'})
    assert login_response.status_code == 200
    assert login_response.json()['message'] == 'Autenticación exitosa'


def test_admin_preview_can_access_locked_day_detail() -> None:
    isolated_client = TestClient(app)
    email = f'admin-preview-{uuid.uuid4().hex[:8]}@example.com'
    isolated_client.post('/api/auth/admin/register', json={'name': 'Admin Preview', 'email': email, 'password': 'secure-pass-123'})
    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    slug = f'calendario-preview-{uuid.uuid4().hex[:8]}'
    created = isolated_client.post(
        '/api/calendars',
        json={
            'name': 'Calendario preview',
            'slug': slug,
            'description': 'Debe permitir vista previa para admins',
            'password': 'secret-preview',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': False,
        },
    )
    assert created.status_code == 201

    calendar_id = created.json()['id']
    created_day = isolated_client.post(
        f'/api/calendars/{calendar_id}/days',
        json={
            'day_number': 2,
            'title': 'Día 2',
            'content_type': 'message',
            'content': 'Contenido del día 2',
            'metadata': {'description': 'Mensaje del día 2'},
            'unlock_date': (datetime.utcnow() + timedelta(days=1)).isoformat(),
        },
    )
    assert created_day.status_code == 201

    response = isolated_client.get(f'/api/public/calendars/{slug}/days/2')
    assert response.status_code == 200
    assert response.json()['day_number'] == 2
    assert response.json()['content'] == 'Contenido del día 2'


def test_missing_access_mode_defaults_to_code_protected_even_with_blank_password() -> None:
    isolated_client = TestClient(app)
    email = f'admin-default-protected-{uuid.uuid4().hex[:8]}@example.com'
    isolated_client.post('/api/auth/admin/register', json={'name': 'Admin Default', 'email': email, 'password': 'secure-pass-123'})
    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    slug = f'calendario-por-defecto-{uuid.uuid4().hex[:8]}'
    created = isolated_client.post(
        '/api/calendars',
        json={
            'name': 'Calendario por defecto',
            'slug': slug,
            'description': 'Debe quedar protegido si no hay modo explícito',
            'password': '',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert created.status_code == 201
    calendar_id = created.json()['id']

    isolated_client.cookies.clear()
    response = isolated_client.get(f'/api/public/calendars/{slug}')
    assert response.status_code == 403

    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    updated = isolated_client.put(
        f'/api/calendars/{calendar_id}',
        json={
            'name': 'Calendario por defecto',
            'slug': slug,
            'description': 'Debe seguir protegido',
            'password': '',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()['is_public_without_code'] is False


def test_code_protected_calendar_stays_protected_and_keeps_password_visible() -> None:
    isolated_client = TestClient(app)
    email = f'admin-code-{uuid.uuid4().hex[:8]}@example.com'
    isolated_client.post('/api/auth/admin/register', json={'name': 'Admin Code', 'email': email, 'password': 'secure-pass-123'})
    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    slug = f'calendario-protegido-{uuid.uuid4().hex[:8]}'
    created = isolated_client.post(
        '/api/calendars',
        json={
            'name': 'Calendario protegido',
            'slug': slug,
            'description': 'Debe pedir código',
            'password': 'secret-pass-123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert created.status_code == 201
    payload = created.json()
    assert payload['password'] == 'secret-pass-123'
    assert payload['is_public_without_code'] is False

    isolated_client.cookies.clear()
    response = isolated_client.get(f'/api/public/calendars/{slug}')
    assert response.status_code == 403

    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    updated = isolated_client.put(
        f"/api/calendars/{payload['id']}",
        json={
            'name': 'Calendario protegido',
            'slug': slug,
            'description': 'Debe seguir pidiendo código',
            'password': 'secret-pass-123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert updated.status_code == 200
    updated_payload = updated.json()
    assert updated_payload['password'] == 'secret-pass-123'
    assert updated_payload['is_public_without_code'] is False


def test_code_protected_password_persists_after_update_and_reload() -> None:
    isolated_client = TestClient(app)
    email = f'admin-password-persist-{uuid.uuid4().hex[:8]}@example.com'
    isolated_client.post('/api/auth/admin/register', json={'name': 'Admin Persist', 'email': email, 'password': 'secure-pass-123'})
    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    slug = f'calendario-persistencia-{uuid.uuid4().hex[:8]}'
    created = isolated_client.post(
        '/api/calendars',
        json={
            'name': 'Calendario con persistencia',
            'slug': slug,
            'description': 'Debe seguir guardando la contraseña',
            'password': 'password-viejo',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert created.status_code == 201
    calendar_id = created.json()['id']

    updated = isolated_client.put(
        f'/api/calendars/{calendar_id}',
        json={
            'name': 'Calendario con persistencia',
            'slug': slug,
            'description': 'Debe seguir guardando la contraseña nueva',
            'password': 'password-nuevo',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': False,
        },
    )
    assert updated.status_code == 200
    payload = updated.json()
    assert payload['password'] == 'password-nuevo'
    assert payload['is_public_without_code'] is False

    refetched = isolated_client.get(f'/api/calendars/{calendar_id}')
    assert refetched.status_code == 200
    assert refetched.json()['password'] == 'password-nuevo'

    isolated_client.cookies.clear()
    login = isolated_client.post(f'/api/auth/calendar/{slug}/login', json={'password': 'password-nuevo'})
    assert login.status_code == 200
    public_response = isolated_client.get(f'/api/public/calendars/{slug}')
    assert public_response.status_code == 200


def test_public_without_code_calendar_opens_without_password() -> None:
    isolated_client = TestClient(app)
    email = f'admin-public-{uuid.uuid4().hex[:8]}@example.com'
    isolated_client.post('/api/auth/admin/register', json={'name': 'Admin Public', 'email': email, 'password': 'secure-pass-123'})
    isolated_client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})

    slug = f'calendario-publico-{uuid.uuid4().hex[:8]}'
    created = isolated_client.post(
        '/api/calendars',
        json={
            'name': 'Calendario público',
            'slug': slug,
            'description': 'Abierto sin contraseña',
            'password': '',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
            'is_public_without_code': True,
        },
    )
    assert created.status_code == 201
    assert created.json()['is_public_without_code'] is True

    calendar_id = created.json()['id']
    isolated_client.post(
        f'/api/calendars/{calendar_id}/days',
        json={
            'day_number': 1,
            'title': 'Primero',
            'content_type': 'message',
            'content': 'Hola',
            'metadata': {},
            'is_unlocked_by_admin': True,
        },
    )

    isolated_client.cookies.clear()
    public_resp = isolated_client.get(f'/api/public/calendars/{slug}')
    assert public_resp.status_code == 200
    assert public_resp.json()['slug'] == slug

    days_resp = isolated_client.get(f'/api/public/calendars/{slug}/days')
    assert days_resp.status_code == 200
    assert len(days_resp.json()) > 0


def test_demo_calendar_days_are_public_without_cookie() -> None:
    response = client.get('/api/public/calendars/luchi-demo/days')
    assert response.status_code == 200
    payload = response.json()
    assert len(payload) > 0
    assert payload[0]['title']


def test_admin_calendars_are_isolated_per_account() -> None:
    client.post('/api/auth/admin/register', json={'name': 'Admin A', 'email': 'admin-a@example.com', 'password': 'abc12345'})
    client.post('/api/auth/admin/register', json={'name': 'Admin B', 'email': 'admin-b@example.com', 'password': 'xyz12345'})

    client.post('/api/auth/admin/login', json={'email': 'admin-a@example.com', 'password': 'abc12345'})
    created_for_a = client.post(
        '/api/calendars',
        json={
            'name': 'Calendario A',
            'slug': f'calendario-a-{uuid.uuid4().hex[:8]}',
            'description': 'Solo de A',
            'password': 'a-pass-123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': True,
        },
    )
    assert created_for_a.status_code == 201

    client.post('/api/auth/admin/login', json={'email': 'admin-b@example.com', 'password': 'xyz12345'})
    response_b = client.get('/api/calendars')
    assert response_b.status_code == 200
    items_b = response_b.json()
    demo_b = [item for item in items_b if item['slug'].startswith('demo-ejemplo-')]
    assert len(demo_b) == 1
    assert demo_b[0]['is_published'] is False
    assert demo_b[0]['duration_days'] == 7
    assert all('luchi-demo' not in item['slug'] for item in items_b)
    assert all('calendario-a-' not in item['slug'] for item in items_b)

    client.post('/api/auth/admin/login', json={'email': 'admin-a@example.com', 'password': 'abc12345'})
    response_a = client.get('/api/calendars')
    assert response_a.status_code == 200
    items_a = response_a.json()
    demo_a = [item for item in items_a if item['slug'].startswith('demo-ejemplo-')]
    assert len(demo_a) == 1
    assert any(item['name'] == 'Calendario A' for item in items_a)
    assert demo_a[0]['is_published'] is False
    assert demo_a[0]['duration_days'] == 7


def test_new_admin_receives_personal_example_calendar() -> None:
    email = f'admin-{uuid.uuid4().hex[:8]}@example.com'
    register = client.post('/api/auth/admin/register', json={'name': 'Admin C', 'email': email, 'password': 'secure-pass-123'})
    assert register.status_code == 200

    login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    assert login.status_code == 200

    response = client.get('/api/calendars')
    assert response.status_code == 200
    items = response.json()
    demo_items = [item for item in items if item['slug'].startswith('demo-ejemplo-')]
    assert len(demo_items) == 1
    assert demo_items[0]['is_published'] is False
    assert demo_items[0]['duration_days'] == 7
    assert all('luchi-demo' not in item['slug'] for item in items)


def test_existing_admin_gets_default_template_on_login_when_missing() -> None:
    email = f'admin-existing-{uuid.uuid4().hex[:8]}@example.com'
    register = client.post('/api/auth/admin/register', json={'name': 'Admin D', 'email': email, 'password': 'secure-pass-123'})
    assert register.status_code == 200

    client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    response = client.get('/api/calendars')
    assert response.status_code == 200
    items = response.json()
    demo_items = [item for item in items if item['slug'].startswith('demo-ejemplo-')]
    assert len(demo_items) == 1
    assert demo_items[0]['is_published'] is False
    assert demo_items[0]['duration_days'] == 7


def test_legacy_demo_template_row_is_normalized_for_admin() -> None:
    email = f'admin-legacy-{uuid.uuid4().hex[:8]}@example.com'
    register = client.post('/api/auth/admin/register', json={'name': 'Admin Legacy', 'email': email, 'password': 'secure-pass-123'})
    assert register.status_code == 200

    with SessionLocal() as db:
        admin = db.scalar(select(AdminUser).where(AdminUser.email == email))
        assert admin is not None
        db.add(Calendar(
            admin_id=admin.id,
            name='demo-ejemplo',
            slug='demo-ejemplo-legacy',
            description='Versión antigua',
            password_hash='legacy-hash',
            theme='romantic',
            palette={'primary': '#111111'},
            duration_days=3,
            is_published=False,
            is_demo=True,
        ))
        db.commit()

    login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    assert login.status_code == 200

    response = client.get('/api/calendars')
    assert response.status_code == 200
    items = response.json()
    demo_items = [item for item in items if item['slug'].startswith('demo-ejemplo-')]
    assert len(demo_items) == 1
    assert demo_items[0]['name'] == 'demo-ejemplo'
    assert demo_items[0]['duration_days'] == 7
    assert demo_items[0]['is_published'] is False


def test_calendar_slug_update_changes_public_route_and_keeps_access() -> None:
    email = f'admin-slug-{uuid.uuid4().hex[:8]}@example.com'
    client.post('/api/auth/admin/register', json={'name': 'Admin Slug', 'email': email, 'password': 'slug-pass-123'})
    login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'slug-pass-123'})
    assert login.status_code == 200

    original_slug = f'calendario-viejo-{uuid.uuid4().hex[:8]}'
    created = client.post(
        '/api/calendars',
        json={
            'name': 'Calendario viejo',
            'slug': original_slug,
            'description': 'Ruta anterior',
            'password': 'secret-pass-123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': False,
        },
    )
    assert created.status_code == 201
    calendar_id = created.json()['id']

    updated = client.put(
        f'/api/calendars/{calendar_id}',
        json={
            'name': 'Calendario nuevo',
            'slug': f'calendario-nuevo-{uuid.uuid4().hex[:8]}',
            'description': 'Ruta nueva',
            'password': 'secret-pass-123',
            'theme': 'romantic',
            'palette': {'primary': '#111111'},
            'duration_days': 7,
            'is_published': False,
        },
    )
    assert updated.status_code == 200
    next_slug = updated.json()['slug']

    old_route = client.get(f'/api/public/calendars/{original_slug}')
    assert old_route.status_code == 404

    public_resp = client.get(f'/api/public/calendars/{next_slug}')
    assert public_resp.status_code == 200
    assert public_resp.json()['name'] == 'Calendario nuevo'


def test_admin_can_change_password_confirming_old_password() -> None:
    email = f'admin-password-{uuid.uuid4().hex[:8]}@example.com'
    client.post('/api/auth/admin/register', json={'name': 'Admin Password', 'email': email, 'password': 'old-pass-123'})

    login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'old-pass-123'})
    assert login.status_code == 200

    response = client.post(
        '/api/auth/admin/change-password',
        json={'current_password': 'old-pass-123', 'new_password': 'new-pass-456', 'confirm_password': 'new-pass-456'},
    )
    assert response.status_code == 200
    assert response.json()['message'] == 'Contraseña actualizada'

    old_login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'old-pass-123'})
    assert old_login.status_code == 401

    new_login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'new-pass-456'})
    assert new_login.status_code == 200


def test_admin_can_change_email_after_password_confirmation() -> None:
    email = f'admin-email-{uuid.uuid4().hex[:8]}@example.com'
    new_email = f'admin-email-updated-{uuid.uuid4().hex[:8]}@example.com'
    client.post('/api/auth/admin/register', json={'name': 'Admin Email', 'email': email, 'password': 'secure-pass-123'})

    login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    assert login.status_code == 200

    response = client.post(
        '/api/auth/admin/change-email',
        json={'current_password': 'secure-pass-123', 'email': new_email, 'confirm_email': new_email},
    )
    assert response.status_code == 200
    assert response.json()['message'] == 'Correo actualizado'

    old_login = client.post('/api/auth/admin/login', json={'email': email, 'password': 'secure-pass-123'})
    assert old_login.status_code == 401

    new_login = client.post('/api/auth/admin/login', json={'email': new_email, 'password': 'secure-pass-123'})
    assert new_login.status_code == 200


def test_calendar_login_requires_password() -> None:
    response = client.post('/api/auth/calendar/luchi-demo/login', json={'password': 'wrong-pass'})
    assert response.status_code == 401
