# tools/fake_publisher.py  (pip install paho-mqtt)
# Pretends to be bed2 and bed3 so the dashboard shows several beds.
# Usage:  python fake_publisher.py                  -> broker on this laptop
#         python fake_publisher.py 10.214.233.159   -> broker on Asif's laptop
import array, base64, datetime, json, math, random, sys, time
import paho.mqtt.client as mqtt

BROKER = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
BEDS = ['bed2', 'bed3']
FS = 300


def now_iso():
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def fake_ecg(kind):
    """30 s synthetic strip, 12-bit counts around 2048. DOCTOR = irregular, RETAKE = noisy."""
    peaks, t = [], 0.4
    while t < 31:
        peaks.append(t)
        t += random.uniform(0.45, 1.1) if kind == 'SEE A DOCTOR' else 60 / 72
    out = array.array('H')
    for i in range(30 * FS):
        ts = i / FS
        v = 2048 + random.uniform(-4, 4)
        for p in peaks:
            d = ts - p
            if -0.3 < d < 0.6:
                v += 600 * math.exp(-((d / 0.012) ** 2) / 2) + 130 * math.exp(-(((d - 0.25) / 0.05) ** 2) / 2)
        if kind == 'RETAKE':
            v += random.uniform(-300, 300)
        out.append(max(0, min(4095, int(v))))
    if sys.byteorder == 'big':
        out.byteswap()
    return base64.b64encode(out.tobytes()).decode()


def make_result():
    kind = random.choices(['NORMAL', 'SEE A DOCTOR', 'RETAKE'], weights=[70, 20, 10])[0]
    r = {'result': kind, 'secs': 30, 'time': now_iso(), 'simulated': True}
    if kind == 'NORMAL':
        r.update(reason='Regular rhythm', hr=random.randint(60, 85), cv=0.04, rmssd_ms=32, ai=0.08)
    elif kind == 'SEE A DOCTOR':
        r.update(reason='Irregular rhythm', hr=random.randint(85, 120), cv=0.21, rmssd_ms=88, ai=0.91)
    else:
        r.update(reason='Too much noise. Hold still and retake.', hr=70, cv=0.31, rmssd_ms=120, ai=None)
    r['beats'] = round(r['hr'] * 30 / 60)
    return kind, r


def on_connect(c, userdata, flags, reason_code, properties):
    c.publish(userdata['t'] + '/status', 'online', retain=True)


clients = {}
for bed in BEDS:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='fake-' + bed)
    c.user_data_set({'t': f'ward1/{bed}'})
    c.will_set(f'ward1/{bed}/status', 'offline', retain=True)     # last will
    c.on_connect = on_connect
    c.connect(BROKER, 1883, keepalive=60)
    c.loop_start()
    clients[bed] = c
print('Publishing for', BEDS, 'to', BROKER, '- Ctrl+C to stop')

tick = 0
try:
    while True:
        for bed, c in clients.items():
            t = f'ward1/{bed}'
            if tick % 5 == 0:
                c.publish(t + '/hr', str(random.randint(64, 80)))
            if tick % 60 == 0:
                c.publish(t + '/battery', str(random.randint(60, 95)), retain=True)
                kind, r = make_result()
                c.publish(t + '/result', json.dumps(r), retain=True)
                print(now_iso(), bed, kind)
                if kind != 'NORMAL':
                    c.publish(t + '/ecg', json.dumps({'time': r['time'], 'fs': FS, 'samples': fake_ecg(kind)}))
        tick += 1
        time.sleep(1)
except KeyboardInterrupt:
    for bed, c in clients.items():                     # a clean exit sends no last will, so say it
        c.publish(f'ward1/{bed}/status', 'offline', retain=True).wait_for_publish()
        c.loop_stop(); c.disconnect()
    print('Stopped.')
