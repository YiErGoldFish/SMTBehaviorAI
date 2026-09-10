import requests
import hashlib
import random
import string
import struct
import math
import base64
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


def generate_pcm(freq=880, duration=1.0, volume=0.8, sample_rate=8000):
    num_samples = int(sample_rate * duration)
    raw_data = b''
    for i in range(num_samples):
        t = i / sample_rate
        value = int(32767 * volume * math.sin(2 * math.pi * freq * t))
        raw_data += struct.pack('<h', value)
    return raw_data


print('=' * 60)
print('  DS-2PT2D4NBYIW-E3D ISAPI 音频输出 最终测试')
print('=' * 60)

pcm_data = generate_pcm(freq=880, duration=1.5, volume=0.9)
b64_audio = base64.b64encode(pcm_data).decode('ascii')

print('\n--- 方式A: XML + base64 音频 ---')
xml_with_audio = f'''<?xml version="1.0" encoding="UTF-8"?>
<AudioOutData version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<audioData>{b64_audio}</audioData>
<audioCompressionType>PCM</audioCompressionType>
<audioSamplingRate>8000</audioSamplingRate>
</AudioOutData>'''
try:
    r = requests.put(
        f'{BASE}/ISAPI/AudioInOut/audioOutChannels/1/data',
        auth=auth,
        headers={'Content-Type': 'application/xml'},
        data=xml_with_audio,
        timeout=10,
        verify=False
    )
    print(f'  Status: {r.status_code}')
    print(f'  Response: {r.text[:500]}')
except Exception as e:
    print(f'  Error: {e}')

print('\n--- 方式B: 查询设备完整能力列表 ---')
try:
    r = requests.get(
        f'{BASE}/ISAPI/System/capabilities',
        auth=auth,
        timeout=5,
        verify=False
    )
    print(f'  Status: {r.status_code}')
    if r.status_code == 200:
        text = r.text
        if 'audio' in text.lower() or 'voice' in text.lower() or 'sound' in text.lower() or 'beep' in text.lower():
            for line in text.split('>'):
                if any(kw in line.lower() for kw in ['audio', 'voice', 'sound', 'beep', 'talk']):
                    print(f'  FOUND: {line.strip()[:150]}')
        else:
            print(f'  (no audio keywords found in {len(text)} bytes)')
    else:
        print(f'  {r.text[:300]}')
except Exception as e:
    print(f'  Error: {e}')

print('\n--- 方式C: 尝试预览通道语音对讲(ISAPI标准方式) ---')
try:
    open_talk_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<VoiceTalkChannelStatus version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<id>1</id>
<enabled>true</enabled>
</VoiceTalkChannelStatus>'''
    r = requests.put(
        f'{BASE}/ISAPI/Streaming/channels/101/voiceTalkChannels/1/status/open',
        auth=auth,
        headers={'Content-Type': 'application/xml'},
        data=open_talk_xml,
        timeout=5,
        verify=False
    )
    print(f'  Open voice talk: {r.status_code}')
    print(f'  {r.text[:400]}')

    if r.status_code == 200:
        import time
        time.sleep(0.5)
        b64_g711 = base64.b64encode(pcm_data).decode()
        send_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<VoiceTalkData version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<voiceData>{b64_g711}</voiceData>
</VoiceTalkData>'''
        r2 = requests.put(
            f'{BASE}/ISAPI/Streaming/channels/101/voiceTalkChannels/1/data',
            auth=auth,
            headers={'Content-Type': 'application/xml'},
            data=send_xml,
            timeout=10,
            verify=False
        )
        print(f'  Send voice data: {r2.status_code}')
        print(f'  {r2.text[:400]}')

        time.sleep(0.5)
        close_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<VoiceTalkChannelStatus version="2.0" xmlns="http://www.hikvision.com/ver20/XMLSchema">
<id>1</id>
<enabled>false</enabled>
</VoiceTalkChannelStatus>'''
        r3 = requests.put(
            f'{BASE}/ISAPI/Streaming/channels/101/voiceTalkChannels/1/status/close',
            auth=auth,
            headers={'Content-Type': 'application/xml'},
            data=close_xml,
            timeout=5,
            verify=False
        )
        print(f'  Close voice talk: {r3.status_code}')
except Exception as e:
    print(f'  Error: {e}')

print('\nDone!')
