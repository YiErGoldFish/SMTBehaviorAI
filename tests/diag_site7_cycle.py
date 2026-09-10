"""
Site7 周期诊断：逐帧输出状态/PCB中心/区域判定/轨迹事件，定位周期误结算原因
用法: .venv\\Scripts\\python.exe tests\\diag_site7_cycle.py [max_seconds]
"""
import sys
import os

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from ultralytics import YOLO
from config.ConfigManager import ConfigManager
from tools.site_processors import get_site_processor

VIDEO = sys.argv[3] if len(sys.argv) > 3 else os.path.join(
    project_root, 'tests', 'test_video', 'site7_test.mp4')
MAX_SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 70.0
CONF_OVERRIDE = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0  # 0=用config.ini


def main():
    cm = ConfigManager()
    site_cfg = cm.get_site_config(7)
    conf = CONF_OVERRIDE if CONF_OVERRIDE > 0 else site_cfg.get('conf', 0.85)
    model = YOLO(site_cfg['model_path'])
    processor = get_site_processor(7, model, site_cfg, None)

    print(f"== 参数: conf={conf} inspect_min={processor.inspect_min_seconds}s "
          f"cycle_timeout={processor.cycle_timeout_seconds}s "
          f"leave_confirm={processor.leave_confirm_frames} "
          f"max_lost={processor.track_mgr.max_lost_frames} ==")
    print("time_s | state | ccd pcb | pcb_center | inInspect inPass | trackId left lqstreak | dCx(1s)")

    import collections
    hist = collections.deque()  # (t, cx)
    last_pcb = -1

    frame_id = 0
    for result in model.track(source=VIDEO, conf=conf,
                              stream=True, verbose=False, persist=True,
                              tracker='bytetrack.yaml'):
        t = frame_id / 25.0
        if t > MAX_SECONDS:
            break
        state_before = processor.current_state
        processor.process({'raw_results': [result]})

        center = processor._get_pcb_center([result])
        counts = processor._count_classes(
            [model.names[int(c)] for c in (result.boxes.cls.tolist() if result.boxes is not None and result.boxes.cls is not None else [])])
        ii = center is not None and processor._in_inspect_region(center)
        ip = center is not None and processor._in_pass_region(center)
        cstr = f"{center[0]:.2f},{center[1]:.2f}" if center else "  -  "

        # 1秒窗口内cx变化（负=向左移动），用于观察"快速向左递送"的过账动作
        dcx = ""
        dcx_val = None
        if center is not None:
            hist.append((t, center[0]))
            while hist and t - hist[0][0] > 1.0:
                hist.popleft()
            if hist:
                dcx_val = center[0] - max(cx for _, cx in hist)
                dcx = f"{dcx_val:+.3f}"

        # 只打印关键帧：状态迁移 / 进去过账区 / 快速向左移动 / PCB检出数变化
        interesting = (processor.current_state != state_before
                       or ip
                       or (dcx_val is not None and dcx_val <= -0.05))
        if counts['pcb'] != last_pcb:
            interesting = True
            last_pcb = counts['pcb']
        if interesting:
            print(f"{t:6.2f} | {state_before:>12}->{processor.current_state:<12} | "
                  f"{counts['ccd']} {counts['pcb']:2d} | {cstr:11} | "
                  f"{int(ii)} {int(ip)} | {processor._pcb_track_id} "
                  f"{int(processor._pcb_track_left)} {processor._leave_confirm_streak} | {dcx}")
        frame_id += 1

    print("== done ==")


if __name__ == '__main__':
    main()
