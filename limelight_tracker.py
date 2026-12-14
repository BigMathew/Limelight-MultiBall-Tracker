
import json
import math
import re
import threading
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def host_name(value):
    value = str(value).strip()
    host = urllib.parse.urlsplit(value if '://' in value else 'http://' + value).hostname
    if not host or not re.fullmatch(r'[A-Za-z0-9.-]+', host):
        raise ValueError('Enter a camera IPv4 address or hostname.')
    return host


def finite(value, name):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(name + ' must be finite.')
    return value


def project_targets(payload, settings):
    if not isinstance(payload, dict):
        raise ValueError('Camera JSON must be an object.')
    data = payload.get('Results', payload)
    if not isinstance(data, dict):
        raise ValueError('Camera Results must be an object.')
    height = finite(settings['height'], 'Height')
    radius = finite(settings['radius'], 'Radius')
    tilt = finite(settings['tilt'], 'Tilt')
    forward_offset = finite(settings['forward'], 'Forward offset')
    right_offset = finite(settings['right'], 'Right offset')
    yaw = math.radians(finite(settings['yaw'], 'Yaw'))
    if not 0 <= radius < height or not -89 < tilt < 89:
        raise ValueError('Height must exceed radius; tilt must be between -89 and 89 degrees.')
    expected = int(settings['pipeline'])
    if data.get('pID') != expected:
        raise ValueError(f"Camera pipeline is {data.get('pID', '?')}; expected {expected}. Change it in camera settings.")
    result = {'balls': [], 'warnings': [], 'frame': data.get('fidx'),
              'stamp': data.get('ts_us', data.get('ts')), 'pipeline': expected}
    if not data.get('v'):
        result['warnings'].append('No valid targets (v=0).')
        return result
    source = settings.get('source', 'Auto')
    if source == 'Auto':
        source = 'Detector' if data.get('Detector') else 'Retro'
    targets = data.get(source, [])
    if not isinstance(targets, list):
        raise ValueError(source + ' is not a target array.')
    # Never duplicate the top-level primary target when a multi-target array exists.
    if not targets and settings.get('source', 'Auto') == 'Auto' and not settings.get('class_filter'):
        if 'tx' in data and 'ty' in data:
            targets = [data]
            result['warnings'].append('Only primary-target data available; multi-ball results are absent.')
    beta = math.radians(tilt)
    for i, target in enumerate(targets, 1):
        try:
            if not isinstance(target, dict):
                raise ValueError('Malformed target')
            label = str(target.get('class', ''))
            class_filter = settings.get('class_filter', '').strip()
            if class_filter and label.casefold() != class_filter.casefold():
                continue
            xkey, ykey = ('txnc', 'tync') if settings.get('optical') else ('tx', 'ty')
            if xkey not in target or ykey not in target:
                raise ValueError('Requested angle fields missing; choose tx/ty or update camera firmware')
            tx = finite(target[xkey], 'tx')
            ty = finite(target[ykey], 'ty') * (-1 if settings.get('flip') else 1)
            if abs(tx) >= 89 or abs(ty) >= 89:
                raise ValueError('Target angle outside usable range')
            a, b = math.radians(tx), math.radians(ty)
            denominator = math.sin(beta) - math.tan(b) * math.cos(beta)
            if denominator <= 1e-5:
                raise ValueError('Ray is at/above horizon; check tilt and ty')
            f = (height-radius) * (math.cos(beta) + math.tan(b)*math.sin(beta)) / denominator
            r = (height-radius) * math.tan(a) / denominator
            if f <= 0:
                raise ValueError('Target is behind camera')
            rf = forward_offset + f*math.cos(yaw) - r*math.sin(yaw)
            rr = right_offset + f*math.sin(yaw) + r*math.cos(yaw)
            result['balls'].append(dict(id=i, label=label, tx=tx, ty=ty,
                area=finite(target.get('ta', 0), 'Area'), forward=rf, right=rr,
                camera_distance=math.hypot(f, r), distance=math.hypot(rf, rr)))
        except (ValueError, TypeError, OverflowError) as exc:
            result['warnings'].append(f'Target {i} skipped: {exc}')
    if not result['balls'] and not result['warnings']:
        result['warnings'].append('No matching targets in ' + source + '. Check pipeline and class filter.')
    result['source'] = source
    return result


WEB = Path(__file__).resolve().parent / 'web'
ASSETS = {
    '/': ('index.html', 'text/html'),
    '/style.css': ('style.css', 'text/css'),
    '/tracking.js': ('tracking.js', 'text/javascript'),
    '/coordinates.js': ('coordinates.js', 'text/javascript'),
    '/map.js': ('map.js', 'text/javascript'),
    '/app.js': ('app.js', 'text/javascript'),
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, code, body, kind='application/json'):
        raw = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        asset = ASSETS.get(urllib.parse.urlsplit(self.path).path)
        if asset:
            filename, kind = asset
            self.send(200, (WEB / filename).read_text(encoding='utf-8'), kind)
        else:
            self.send(404, '{}')

    def do_POST(self):
        # Only the local dashboard may submit requests to the local proxy.
        origin = self.headers.get('Origin')
        expected = f'http://127.0.0.1:{self.server.server_port}'
        if origin and origin != expected:
            self.send(403, json.dumps({'error': 'Foreign origin rejected'}))
            return
        if self.path != '/api':
            self.send(404, '{}')
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size < 16384:
                raise ValueError('Invalid request size')
            settings = json.loads(self.rfile.read(size))
            if not isinstance(settings, dict):
                raise ValueError('Settings must be an object')
            if settings.get('demo'):
                import time
                payload = dict(pID=int(settings['pipeline']), fidx=int(time.monotonic()*10), v=1,
                    Retro=[dict(tx=x, ty=y, txnc=x, tync=y, ta=1) for x,y in
                           [(-20, 3), (10, 8), (-8, 15), (20, 12)]])
            else:
                host = host_name(settings['host'])
                request = urllib.request.Request(f'http://{host}:5807/results', headers={'Cache-Control':'no-cache'})
                with urllib.request.urlopen(request, timeout=1.5) as response:
                    payload = json.loads(response.read(2_000_000))
            self.send(200, json.dumps(project_targets(payload, settings), allow_nan=False))
        except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
            self.send(400, json.dumps({'error': str(exc)}))


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    url = f'http://127.0.0.1:{server.server_port}'
    print('Limelight multi-ball tester: ' + url)
    print('Keep this terminal open. Press Ctrl+C to stop. No extra packages required.')
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
