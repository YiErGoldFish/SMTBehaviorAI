# -*- coding: utf-8 -*-
"""
临时分析脚本：采集 site7_test.mp4 中 PCB 框中心分布（每5帧采样），
用于标定 INSPECT/PASS 区域阈值。分析完可删除。
"""
import csv
import sys

sys.path.insert(0, '.')

from ultralytics import YOLO

VIDEO = r'tests\test_video\site7_test.mp4'
MODEL = './model/site7-v8n-20260805.pt'
OUT = r'tests\pcb_centers_site7_test.csv'

model = YOLO(MODEL)

centers = []
frame_id = 0
for result in model.track(source=VIDEO, conf=0.85, stream=True, verbose=False,
                           persist=True, tracker='bytetrack.yaml'):
    if frame_id % 5 == 0 and result.boxes is not None and len(result.boxes.cls) > 0:
        h, w = result.orig_shape
        for i, cls in enumerate(result.boxes.cls):
            name = model.names[int(cls)]
            if name not in ('PCB-Front', 'PCB-Back'):
                continue
            x1, y1, x2, y2 = result.boxes.xyxy[i].tolist()
            tid = int(result.boxes.id[i]) if result.boxes.id is not None else -1
            centers.append({
                'frame': frame_id, 't_s': round(frame_id / 25.0, 2),
                'cls': name, 'tid': tid,
                'cx': round((x1 + x2) / 2 / w, 3),
                'cy': round((y1 + y2) / 2 / h, 3),
            })
    frame_id += 1

with open(OUT, 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=['frame', 't_s', 'cls', 'tid', 'cx', 'cy'])
    writer.writeheader()
    writer.writerows(centers)

print(f'total sampled PCB boxes: {len(centers)}, frames: {frame_id}')
print(f'saved: {OUT}')
