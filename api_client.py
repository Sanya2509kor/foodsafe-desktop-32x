# api_client.py
import threading
import time

import requests


class ApiError(Exception):
    pass


class ApiClient:
    def __init__(self, base_url, api_key):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        # requests.Session не потокобезопасен, а клиент используется и из GUI-потока,
        # и из пула потоков (опрос печати, синхронизация) — держим отдельную сессию на поток.
        self._local = threading.local()

    def _session(self) -> requests.Session:
        s = getattr(self._local, 'session', None)
        if s is None:
            s = requests.Session()
            self._local.session = s
        return s

    @staticmethod
    def _handle_response(r):
        if r.status_code == 401:
            raise ApiError('Неверный или отозванный ключ')
        if r.status_code == 403:
            raise ApiError('Нет доступа')
        if not r.ok:
            raise ApiError(f'Ошибка сервера: {r.status_code}')
        try:
            data = r.json()
        except ValueError:
            raise ApiError('Некорректный ответ сервера')
        if not isinstance(data, dict):
            raise ApiError('Некорректный ответ сервера')
        if not data.get('success'):
            raise ApiError(data.get('error', 'Неизвестная ошибка'))
        return data

    def _request(self, method, url, data=None, params=None,
                 timeout=20, retries=3):
        last_error = None
        for attempt in range(retries):
            try:
                session = self._session()
                if method == 'GET':
                    r = session.get(url, params=params, timeout=timeout)
                else:
                    r = session.post(url, data=data, timeout=timeout)
                return self._handle_response(r)
            except requests.RequestException as e:
                last_error = e
                if attempt < retries - 1:
                    time.sleep(0.5 + attempt * 0.5)  # 0.5, 1.0 сек
                    continue
                raise ApiError(f'Нет связи с сервером: {last_error}')

    def _get(self, path, **params):
        url = f'{self.base_url}{path}'
        return self._request('GET', url, params=params)

    def _get_fast(self, path, **params):
        """GET без ретраев и с коротким таймаутом (для фонового опроса)."""
        url = f'{self.base_url}{path}'
        return self._request('GET', url, params=params, timeout=3, retries=1)

    def _post(self, url, data, timeout=20, retries=3):
        return self._request('POST', url, data=data,
                             timeout=timeout, retries=retries)

    # ---------- API ----------

    def me(self):
        return self._get('/api/me/', key=self.api_key)

    def labels(self, establishment_id, category=None):
        params = {'key': self.api_key}
        if category is not None:
            params['category'] = category
        return self._get(f'/api/establishments/{establishment_id}/labels/', **params)

    def categories(self, establishment_id):
        return self._get(f'/api/establishments/{establishment_id}/categories/',
                         key=self.api_key)

    def employees(self, establishment_id):
        return self._get(f'/api/establishments/{establishment_id}/employees/',
                         key=self.api_key)

    def cart(self, establishment_id):
        return self._get(f'/api/establishments/{establishment_id}/cart/',
                         key=self.api_key)

    def ping(self):
        """Быстрая проверка, что сервер доступен и ключ валиден."""
        return self.me()

    def label_create(self, establishment_id, name, storage_duration,
                     duration_unit='hours', storage_temperature=None,
                     category_id=None, employee_id=None):
        """Создаёт новую маркировку на сервере."""
        url = f'{self.base_url}/api/establishments/{establishment_id}/labels/create/'
        data = {
            'key': self.api_key,
            'name': name,
            'storage_duration': storage_duration,
            'duration_unit': duration_unit,
        }
        if storage_temperature is not None:
            data['storage_temperature'] = storage_temperature
        if category_id is not None:
            data['category_id'] = category_id
        if employee_id is not None:
            data['employee_id'] = employee_id
        return self._post(url, data)

    # ---------- Сотрудники ----------

    def employee_create(self, establishment_id, name, position=''):
        url = f'{self.base_url}/api/establishments/{establishment_id}/employees/create/'
        data = {'key': self.api_key, 'name': name, 'position': position}
        return self._post(url, data)

    def employee_update(self, establishment_id, employee_id, name, position=''):
        url = f'{self.base_url}/api/establishments/{establishment_id}/employees/{employee_id}/update/'
        data = {'key': self.api_key, 'name': name, 'position': position}
        return self._post(url, data)

    def employee_delete(self, establishment_id, employee_id):
        url = f'{self.base_url}/api/establishments/{establishment_id}/employees/{employee_id}/delete/'
        return self._post(url, {'key': self.api_key})

    def employee_toggle(self, establishment_id, employee_id):
        url = f'{self.base_url}/api/establishments/{establishment_id}/employees/{employee_id}/toggle/'
        return self._post(url, {'key': self.api_key})

    # ---------- Категории ----------

    def category_create(self, establishment_id, name, color='#6c757d', order=0):
        url = f'{self.base_url}/api/establishments/{establishment_id}/categories/create/'
        data = {'key': self.api_key, 'name': name, 'color': color, 'order': order}
        return self._post(url, data)

    def category_update(self, establishment_id, category_id, name, color, order):
        url = f'{self.base_url}/api/establishments/{establishment_id}/categories/{category_id}/update/'
        data = {'key': self.api_key, 'name': name, 'color': color, 'order': order}
        return self._post(url, data)

    def category_delete(self, establishment_id, category_id):
        url = f'{self.base_url}/api/establishments/{establishment_id}/categories/{category_id}/delete/'
        return self._post(url, {'key': self.api_key})

    def category_toggle(self, establishment_id, category_id):
        url = f'{self.base_url}/api/establishments/{establishment_id}/categories/{category_id}/toggle/'
        return self._post(url, {'key': self.api_key})

    # ---------- Удалённая печать ----------

    def print_pending(self, establishment_id):
        return self._get(f'/api/establishments/{establishment_id}/print/pending/',
                         key=self.api_key)

    def print_complete(self, job_id, status, error=''):
        url = f'{self.base_url}/api/print/{job_id}/complete/'
        data = {'key': self.api_key, 'status': status}
        if error:
            data['error'] = error
        return self._post(url, data, timeout=8, retries=2)

    def print_pending_fast(self, establishment_id):
        """Быстрый опрос pending-заданий без retry и с коротким таймаутом."""
        return self._get_fast(
            f'/api/establishments/{establishment_id}/print/pending/',
            key=self.api_key,
        )

    def me_fast(self):
        """Проверка ключа без retry и с коротким таймаутом."""
        return self._get_fast('/api/me/', key=self.api_key)
