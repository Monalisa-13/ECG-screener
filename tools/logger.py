# tools/logger.py  (pip install paho-mqtt)
# Usage:  python logger.py                  -> broker on this laptop
#         python logger.py 10.214.233.159   -> broker on Asif's laptop
import csv, json, os, sys, datetime
import paho.mqtt.client as mqtt

BROKER = sys.argv[1] if len(sys.argv) > 1 else 'localhost'
PORT = 1883
os.makedirs('ecg', exist_ok=True)

new_file = not os.path.exists('events.csv') or os.path.getsize('events.csv') == 0
f = open('events.csv', 'a', newline='', encoding='utf-8')
w = csv.writer(f)
if new_file:
    w.writerow(['received_at', 'bed', 'kind', 'result', 'reason', 'hr',
                'battery', 'payload_json'])
    f.flush()


def on_connect(c, userdata, flags, reason_code, properties):
    print('Connected to', BROKER, '-', reason_code)
    c.subscribe('ward1/#')          # subscribe here so it also works after a reconnect


def on_message(c, u, m):
    parts = m.topic.split('/')
    if len(parts) != 3:
        return
    _, bed, kind = parts
    now = datetime.datetime.now().isoformat(timespec='seconds')
    text = m.payload.decode(errors='replace')
    row = [now, bed, kind, '', '', '', '', '']
    try:
        if kind == 'result':
            if m.retain:            # old retained result delivered on connect: not a new event
                return
            r = json.loads(text)
            row[3:7] = [r.get('result'), r.get('reason'), r.get('hr'), r.get('battery', '')]
            row[7] = text
        elif kind == 'hr':
            row[5] = text
        elif kind == 'battery':
            row[6] = text
        elif kind == 'status':
            row[3] = text
        elif kind == 'ecg':
            path = f'ecg/{bed}_{now.replace(":", "-")}.json'
            with open(path, 'w', encoding='utf-8') as g:
                g.write(text)
            row[7] = path
    except Exception as e:
        print('Could not read message on', m.topic, e)
        row[7] = text
    w.writerow(row)
    f.flush()
    print(now, bed, kind, row[3])


c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
c.on_connect = on_connect
c.on_message = on_message
c.connect(BROKER, PORT)
try:
    c.loop_forever()
except KeyboardInterrupt:
    print('Stopped.')
