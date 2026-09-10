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


def check(url, method='GET', data=None, content_type=None):
    try:
        headers = {}
        if content_type:
            headers['Content-Type'] = content_type
        if method == 'GET':
            r = requests.get(f'{BASE}{url}', auth=auth, timeout=5,
                           verify=False, headers=headers)
        elif method == 'PUT':
            r = requests.put(f'{BASE}{url}', auth=auth, headers=headers,
                            data=data, timeout=5, verify=False)
        else:
            r = requests.post(f'{BASE}{url}', auth=auth, headers=headers,
                             data=data, timeout=5, verify=False)

        status_icon = 'OK' if r.status_code == 200 else f'{r.status_code}'
        short_url = url[-60:] if len(url) > 60 else url
        print(f'  [{method}] {short_url} -> {status_icon}')
        if 200 <= r.status_code < 300 and len(r.text) < 2000:
            text = r.text.replace('\n', ' ')[:200]
            print(f'       {text}')
        elif r.status_code >= 400 and len(r.text) < 400:
            print(f'       {r.text[:200]}')
        return r
    except Exception as e:
        print(f'  [ERR] {url[-50:]} -> {e}')
        return None


print('=' * 60)
print('  DS-2PT2D4NBYIW-E3D 音频/报警 深度探测 v2')
print('=' * 60)

print('\n--- A. 能力查询 ---')
check('/ISAPI/Event/notification/alert/capabilities')

print('\n--- B. 报警声音配置 ---')
check('/ISAPI/Event/notification/hostedNotification/alert/sound/capabilities')
check('/ISAPI/Event/notification/hostedNotification/alert/sound')

print('\n--- C. 声音报警触发(尝试) ---')
trigger_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<AlertSoundStatus version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<alertSoundType>Buzzer</alertSoundType>
<enabled>true</enabled>
</AlertSoundStatus>'''
check('/ISAPI/Event/notification/hostedNotification/alert/sound/status', 'PUT', trigger_xml)

print('\n--- D. VoiceTalk 相关 ---')
check('/ISAPI/System/Video/inputs/channels/1/capabilities')
check('/ISAPI/Streaming/channels/101/capabilities')

print('\n--- E. 尝试通过 POST 音频数据到语音通道 ---')
import struct
import math
sample_rate = 8000
duration = 0.5
num_samples = int(sample_rate * duration)
raw_data = b''
for i in range(num_samples):
    t = i / sample_rate
    value = int(32767 * 0.8 * math.sin(2 * math.pi * 880 * t))
    raw_data += struct.pack('<h', value)

try:
    r = requests.post(
        f'{BASE}/ISAPI/AudioInOut/audioOutChannels/1/data',
        auth=auth,
        headers={'Content-Type': 'audio/G711A;rate=8000'},
        data=raw_data,
        timeout=5,
        verify=False
    )
    print(f'  [POST] AudioOut data -> {r.status_code}')
    print(f'         {r.text[:300]}')
except Exception as e:
    print(f'  [ERR] AudioOut post -> {e}')

print('\n--- F. 尝试 G711U 格式 ---')
try:
    r = requests.post(
        f'{BASE}/ISAPI/AudioInOut/audioOutChannels/1/data',
        auth=auth,
        headers={'Content-Type': 'audio/G711U;rate=8000'},
        data=raw_data,
        timeout=5,
        verify=False
    )
    print(f'  [POST] AudioOut(G711U) -> {r.status_code}')
    print(f'         {r.text[:300]}')
except Exception as e:
    print(f'  [ERR] AudioOut G711U -> {e}')

print('\nDone!')
