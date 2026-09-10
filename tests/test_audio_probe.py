import requests
import hashlib
import random
import string
from urllib.parse import urlparse
from requests.auth import AuthBase


class HikDigestAuth(AuthBase):

    def __init__(self, username, password):
        self.username = username
        self.password = password
        self.nonce = None
        self.realm = None
        self.qop = None
        self.opaque = None
        self._count = 1

    def __call__(self, r):
        r.register_hook('response', self.handle_401)
        return r

    def handle_401(self, response, **kwargs):
        if response.status_code != 401:
            return response
        if hasattr(response.request, 'hooked') and response.request.hooked:
            return response

        www_auth = response.headers.get('WWW-Authenticate', '')
        if not www_auth.startswith('Digest'):
            return response

        parts = {}
        for item in www_auth[7:].split(','):
            key, val = item.strip().split('=', 1)
            parts[key.strip()] = val.strip().strip('"')

        self.nonce = parts.get('nonce', '')
        self.realm = parts.get('realm', '')
        self.qop = parts.get('qop', 'auth')
        self.opaque = parts.get('opaque', '')

        response.request.hooked = True
        response.request.headers['Authorization'] = self.build_auth_header(
            response.request.method, response.request.url
        )
        return response.connection.send(response.request, **kwargs)

    def build_auth_header(self, method, uri):
        ha1 = hashlib.md5(f'{self.username}:{self.realm}:{self.password}'.encode()).hexdigest()
        parsed = urlparse(uri)
        path = parsed.path or '/'
        if parsed.query:
            path += f'?{parsed.query}'
        ha2 = hashlib.md5(f'{method}:{path}'.encode()).hexdigest()
        cnonce = ''.join(random.choices(string.hexdigits, k=8))
        nc = f'{self._count:08x}'
        self._count += 1
        resp_hash = hashlib.md5(
            f'{ha1}:{self.nonce}:{nc}:{cnonce}:{self.qop}:{ha2}'.encode()
        ).hexdigest()

        header_parts = [
            f'Digest username="{self.username}"',
            f'realm="{self.realm}"',
            f'nonce="{self.nonce}"',
            f'uri="{path}"',
            f'qop={self.qop}',
            f'nc={nc}',
            f'cnonce="{cnonce}"',
            f'response="{resp_hash}"',
        ]
        if self.opaque:
            header_parts.append(f'opaque="{self.opaque}"')
        header_parts.append('algorithm="MD5"')
        return ', '.join(header_parts)


auth = HikDigestAuth('admin', 'P_ss0001')
BASE = 'http://192.168.1.65'


def check(url, method='GET', data=None):
    try:
        if method == 'GET':
            r = requests.get(f'{BASE}{url}', auth=auth, timeout=5, verify=False)
        else:
            headers = {'Content-Type': 'application/xml'}
            r = requests.put(f'{BASE}{url}', auth=auth, headers=headers,
                           data=data, timeout=5, verify=False)
        status_icon = 'OK' if r.status_code == 200 else f'{r.status_code}'
        print(f'  [{method}] {url} -> {status_icon}')
        if r.status_code == 200 and len(r.text) < 2000:
            print(f'       {r.text[:1500]}')
        elif r.status_code != 200 and len(r.text) < 500:
            print(f'       {r.text[:300]}')
        return r
    except Exception as e:
        print(f'  [ERR] {url} -> {e}')
        return None


print('=' * 60)
print('  DS-2PT2D4NBYIW-E3D 音频能力深度探测')
print('=' * 60)

print('\n--- 1. 蜂鸣器/报警相关 ---')
check('/ISAPI/System/IO/inputs')
check('/ISAPI/System/IO/outputs')

print('\n--- 2. 各种音频通道路径尝试 ---')
paths = [
    '/ISAPI/AudioInOut/audioOutChannels',
    '/ISAPI/AudioInOut/audioInChannels',
    '/ISAPI/AudioInOut/channels',
    '/ISAPI/AudioInOut/talkChannels',
    '/ISAPI/AudioInOut/VoiceTalkChannels',
    '/ISAPI/AudioInOut/voiceChannels',
]
for p in paths:
    check(p)

print('\n--- 3. 音频参数配置 ---')
check('/ISAPI/System/Audio/configurations')
check('/ISAPI/System/Audio')

print('\n--- 4. 尝试触发蜂鸣器(BEEP) ---')
beep_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<BeepStatus version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<beepEnabled>true</beepEnabled>
</BeepStatus>'''
check('/ISAPI/System/IO/inputs/1/status', 'PUT', beep_xml)

print('\n--- 5. 声音报警配置 ---')
check('/ISAPI/Event/notification/hostedNotification/alert/sound')

print('\nDone! Check above results.')
