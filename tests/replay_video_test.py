"""
离线视频回放测试 - 用标准视频验证站点算法是否合理

原理：
    用 cv2 读取本地标准视频，按视频原始帧率"等实时"回放，
    逐帧走与线上完全一致的链路：YOLO推理（track/predict与线上一致）
    -> processor.process() -> 记录状态迁移时间线 + 周期统计，
    最后与预期结果比对，输出CSV时间线供人工复盘。

为什么必须按原始帧率回放：
    算法内多处依赖墙钟时间（如 site5 INSPECT 的 60s 结算计时、
    transition_min_dwell 最短驻留），加速回放会扭曲这些判定，
    导致测出的行为与产线真实行为不一致。

用法（在项目根目录执行）：
    .venv\\Scripts\\python.exe tests\\replay_video_test.py --site 5 --video D:\\videos\\site5_ok.mp4
    .venv\\Scripts\\python.exe tests\\replay_video_test.py --site 5 --video xx.mp4 --expect total=1,correct=1,error=0
    .venv\\Scripts\\python.exe tests\\replay_video_test.py --site 6 --video xx.mp4 --no-record --max-frames 900

参数：
    --site        站点索引（默认5）
    --video       标准视频文件路径（必填，可用 log/videos 下的 OK_/ERROR_ 历史视频）
    --expect      预期统计，格式 total=N,correct=N,error=N（给出则做断言，不符退出码1）
    --speed       回放速度倍率（默认1.0，非1会警告：时间类逻辑将失真）
    --max-frames  最多回放帧数（默认全部）
    --no-record   关闭回放期间的周期视频录制（默认开启，可直接看带水印回放片）
    --csv         时间线CSV输出路径（默认 tests/replay_timeline_<site>_<时间戳>.csv）
    --signal-at   在指定视频时间点注入ModBus输入信号（模拟硬件触发，逗号分隔多个时间点，
                  如 --signal-at 0 或 --signal-at 0,45；站点4等由信号触发流程的站点必用）

判定"算法是否合理"的方法：
    1. 看控制台状态迁移时间线：每个状态跳转的视频时间点是否与人工标注的SOP节点吻合
    2. 看最终统计：OK片应 correct+1 无error；NG片应 error+1 且 error 信息与违规事实一致
    3. 看CSV中的逐帧检测类别：状态跳转前是否有足够证据帧，是否存在抖动误触发
    4. 同一视频反复回放结果必须一致（确定性）；修复前后对比同一视频可验证回归
"""

import sys
import os
import csv
import time
import argparse
from datetime import datetime
from unittest.mock import MagicMock

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

import cv2
from config.ConfigManager import ConfigManager
from tools.site_processors import get_site_processor


def parse_args():
    parser = argparse.ArgumentParser(description="离线视频回放测试")
    parser.add_argument('--site', type=int, default=5, help='站点索引（默认5）')
    parser.add_argument('--video', type=str, required=True, help='标准视频文件路径')
    parser.add_argument('--expect', type=str, default='', help='预期统计 total=N,correct=N,error=N')
    parser.add_argument('--speed', type=float, default=1.0, help='回放速度倍率（默认1.0）')
    parser.add_argument('--max-frames', type=int, default=0, help='最多回放帧数（0=全部）')
    parser.add_argument('--no-record', action='store_true', help='关闭回放期间的周期视频录制')
    parser.add_argument('--csv', type=str, default='', help='时间线CSV输出路径')
    parser.add_argument('--signal-at', type=str, default='',
                        help='在指定视频时间点注入ModBus输入信号（逗号分隔，如 0 或 0,45）')
    parser.add_argument('--conf', type=float, default=0.0,
                        help='覆盖推理置信度阈值（0=使用config.ini站点配置值）')
    return parser.parse_args()


def parse_expect(expect_str):
    """解析 --expect 参数为字典 {'total': 1, 'correct': 1, 'error': 0}"""
    expect = {}
    if not expect_str:
        return expect
    for part in expect_str.split(','):
        if '=' not in part:
            continue
        key, val = part.split('=', 1)
        key = key.strip().lower()
        if key in ('total', 'correct', 'error'):
            expect[key] = int(val.strip())
    return expect


def pick_device():
    """与 ImageDealThread._get_optimal_device 保持一致的设备选择"""
    try:
        import torch
        if torch.cuda.is_available() and torch.cuda.device_count() > 0:
            return "cuda:0"
    except Exception:
        pass
    return "cpu"


class Inferencer:
    """与 ImageDealThread._process_frame 完全一致的推理参数"""

    def __init__(self, model, conf, use_track, device):
        self.model = model
        self.conf = conf
        self.use_track = use_track
        self.device = device

    def __call__(self, frame):
        if self.use_track:
            kwargs = dict(
                source=frame, device=self.device, conf=self.conf,
                verbose=False, persist=True, tracker="bytetrack.yaml", imgsz=640,
            )
            if self.device != "cpu":
                kwargs['half'] = True
            return self.model.track(**kwargs)
        kwargs = dict(
            source=frame, device=self.device, conf=self.conf,
            verbose=False, line_width=2, imgsz=640, stream=False,
        )
        if self.device != "cpu":
            kwargs['half'] = True
        return self.model.predict(**kwargs)


def main():
    args = parse_args()

    if not os.path.isfile(args.video):
        print(f"[错误] 视频文件不存在: {args.video}")
        return 2
    if abs(args.speed - 1.0) > 1e-6:
        print(f"[警告] 回放速度={args.speed}x：算法含墙钟时间逻辑（结算计时/最短驻留），"
              f"非1倍速测出的行为不代表产线真实行为！")

    # ---- 加载配置与模型（与线上一致的来源） ----
    config = ConfigManager()
    site_config = config.get_site_config(args.site)
    if not site_config.get('model_path'):
        print(f"[错误] config.ini 中没有站点{args.site}的配置")
        return 2
    model_path = site_config['model_path']
    if not os.path.isabs(model_path):
        model_path = os.path.join(project_root, model_path)
    if not os.path.isfile(model_path):
        print(f"[错误] 模型文件不存在: {model_path}（请核对 config.ini 中 model_path{args.site}）")
        return 2
    print(f"[信息] 站点{args.site}（{site_config.get('name')}） 模型: {model_path} "
          f"conf={site_config.get('conf')} 工序: {site_config.get('process')}")

    from ultralytics import YOLO
    model = YOLO(model_path)

    use_track = config.get_tracking_config().get('use_track', True)
    device = pick_device()
    print(f"[信息] 设备: {device} | 目标跟踪: {'开启(ByteTrack)' if use_track else '关闭(predict)'}")
    infer_conf = args.conf if args.conf > 0 else site_config.get('conf', 0.85)
    if args.conf > 0:
        print(f"[信息] 已覆盖置信度: {args.conf}（config.ini 原值 {site_config.get('conf')}）")
    infer = Inferencer(model, infer_conf, use_track, device)

    # ---- 构建处理器（ModBus is_use=False 时为模拟模式，不会触发真实继电器） ----
    modbus_cfg = config.get_modbus_config(site_index=args.site)
    processor = get_site_processor(args.site, model, site_config, modbus_cfg)

    if args.no_record:
        # 替换视频记录器，回放期间不产出周期视频
        processor.video_logger = MagicMock()
        processor.video_logger.start_cycle.return_value = False

    # 捕获UI事件（步骤条/统计），用于时间线复盘
    ui_events = []

    def ui_callback(event_type, data):
        ui_events.append((event_type, data))

    processor.set_ui_callback(ui_callback)

    # ---- 打开视频 ----
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        print(f"[错误] 无法打开视频: {args.video}")
        return 2
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    frame_interval = 1.0 / (fps * args.speed)
    print(f"[信息] 视频帧率: {fps:.1f} FPS | 总帧数: {total_frames} | 回放间隔: {frame_interval*1000:.1f}ms")

    csv_path = args.csv or os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        f"replay_timeline_site{args.site}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")

    transitions = []       # (视频时间, 旧状态, 新状态, 触发工序)
    settle_results = []    # 每次 finish_cycle 后的快照
    last_total = 0

    # ModBus信号注入点（模拟硬件上升沿，用于信号触发型站点如站点4）
    signal_times = sorted({float(t) for t in args.signal_at.split(',') if t.strip()} if args.signal_at else set())
    signal_idx = 0
    if signal_times and not hasattr(processor, '_on_modbus_signal'):
        print(f"[警告] 站点{args.site}处理器不支持ModBus信号注入（无_on_modbus_signal），--signal-at 无效")

    start_wall = time.time()
    frame_idx = 0

    csv_file = open(csv_path, 'w', newline='', encoding='utf-8-sig')
    writer = csv.writer(csv_file)
    writer.writerow(['frame', 'video_time_s', 'classes', 'state_before', 'state_after',
                     'process', 'error', 'warning'])

    try:
        while True:
            if args.max_frames and frame_idx >= args.max_frames:
                print(f"[信息] 达到最大帧数限制 {args.max_frames}，停止回放")
                break
            loop_start = time.time()

            ret, frame = cap.read()
            if not ret:
                break

            video_time = frame_idx / fps
            # 到达注入时间点则模拟ModBus输入信号上升沿
            while signal_idx < len(signal_times) and video_time >= signal_times[signal_idx]:
                if hasattr(processor, '_on_modbus_signal'):
                    processor._on_modbus_signal('0', True)
                    print(f"  [{video_time:7.2f}s 帧{frame_idx:>5}] <<< 注入ModBus输入信号（模拟硬件触发）")
                signal_idx += 1

            results = infer(frame)
            state_before = processor.current_state
            classes_names = processor._extract_classes(results) if results else []

            res = processor.process({'frame_id': frame_idx, 'raw_results': results})

            state_after = processor.current_state
            writer.writerow([frame_idx, f"{video_time:.2f}", '|'.join(classes_names),
                             state_before, state_after,
                             res.get('process', ''), res.get('error', ''), res.get('warning', '')])

            if state_after != state_before:
                transitions.append((video_time, state_before, state_after, res.get('process', '')))
                print(f"  [{video_time:7.2f}s 帧{frame_idx:>5}] {state_before} -> {state_after} "
                      f"{('[' + res.get('process', '') + ']') if res.get('process') else ''}")

            # 捕获一次结算（统计总数增加即代表 finish_cycle/update_stats_fine 发生过）
            if processor.detection_total > last_total:
                settle_results.append({
                    'video_time': video_time,
                    'total': processor.detection_total,
                    'correct': processor.detection_correct,
                    'error': processor.detection_error,
                })
                last_total = processor.detection_total
                print(f"  [{video_time:7.2f}s 帧{frame_idx:>5}] >>> 周期结算：总计{processor.detection_total} "
                      f"正确{processor.detection_correct} 错误{processor.detection_error}")

            frame_idx += 1

            # 按原始帧率等实时回放（推理超时则不等待并提示）
            elapsed = time.time() - loop_start
            if elapsed < frame_interval:
                time.sleep(frame_interval - elapsed)
            elif frame_idx % 300 == 0:
                print(f"[警告] 推理耗时({elapsed*1000:.0f}ms)超过帧间隔({frame_interval*1000:.0f}ms)，"
                      f"回放已慢于实时，时间类逻辑将失真")
    finally:
        cap.release()
        csv_file.close()
        if processor.is_alarm_active():
            processor.clear_alarm()
        processor.stop_video_logger()

    wall_elapsed = time.time() - start_wall

    # ---- 汇总 ----
    print("\n" + "=" * 64)
    print(f"  回放完成：{frame_idx}帧 / 视频{frame_idx/fps:.1f}s / 墙钟{wall_elapsed:.1f}s")
    print(f"  最终状态: {processor.current_state}")
    print(f"  统计 - 总计: {processor.detection_total} | 正确: {processor.detection_correct} "
          f"| 错误: {processor.detection_error}")
    if transitions:
        print(f"  状态迁移 {len(transitions)} 次：")
        for t, s1, s2, proc in transitions:
            print(f"    {t:7.2f}s  {s1} -> {s2} {('[' + proc + ']') if proc else ''}")
    else:
        print("  [警告] 全程无状态迁移：请检查视频内容与站点/模型是否匹配")
    if processor.current_state != 'INIT':
        print(f"  [警告] 视频结束时状态机未回到INIT（停在{processor.current_state}）："
              f"最后一个周期未结算，视频可能被截断或流程未走完")
    print(f"  时间线CSV: {csv_path}")
    print("=" * 64)

    # ---- 预期比对 ----
    expect = parse_expect(args.expect)
    if not expect:
        return 0
    actual = {'total': processor.detection_total,
              'correct': processor.detection_correct,
              'error': processor.detection_error}
    failed = []
    for key, want in expect.items():
        if actual[key] != want:
            failed.append(f"{key} 预期{want} 实际{actual[key]}")
    if failed:
        print(f"[FAIL] 预期比对不通过: {'; '.join(failed)}")
        return 1
    print("[PASS] 统计结果与预期一致")
    return 0


if __name__ == '__main__':
    sys.exit(main())
