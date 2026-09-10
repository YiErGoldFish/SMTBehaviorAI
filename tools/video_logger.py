"""
视频日志处理器 - 按周期录制，异常保留
支持自动分段、磁盘空间管理、录制时长限制
改进：补帧对齐实时播放速度、动态采样间隔、增强水印信息
"""

import os
import cv2
import logging
import time
from collections import Counter
from datetime import datetime, timedelta
from config.LoggerSetting import *
from config.ConfigManager import ConfigManager


class VideoLogger:
    """
    视频日志处理器
    职责：
    1. 按作业周期录制视频
    2. 异常周期保留，正常周期删除
    3. 带增强水印（时间戳 + 步骤/错误信息 + 检测目标 + 流程进度 + 预警）
    4. 自动分段：单周期超过 max_segment_duration 时自动分段录制
    5. 磁盘管理：超过 retention_days 的视频自动清理
    6. 录制时长下限：短于 min_cycle_duration 的周期不保留
    7. 补帧机制：按真实时间对齐播放速度，确保视频播放接近实时
    8. 动态采样：错误时加密录制，正常时按间隔采样
    """

    MAX_SEGMENT_DURATION = 300
    MIN_CYCLE_DURATION = 2
    RETENTION_DAYS = 30
    MAX_DISK_USAGE_MB = 5000
    FPS = 15

    # 动态采样间隔（每N帧调用写入1帧）
    RECORD_INTERVAL_NORMAL = 3      # 正常状态：每3帧录1帧
    RECORD_INTERVAL_ERROR = 1       # 错误状态：每帧都录
    RECORD_INTERVAL_TRANSITION = 2  # 状态切换：每2帧录1帧

    def __init__(self, config):
        self._load_config(config)
        self.writer = None
        self.current_file = None
        self.frame_count = 0
        self.cycle_start_time = None
        self.frame_size = None  # 延迟到首帧到达时按实际尺寸设置
        self.record_interval = self.RECORD_INTERVAL_NORMAL
        self._frame_counter = 0
        self.record_mode = 'error'
        self._segment_index = 0
        self._segment_files = []
        self._segment_start_time = None
        self._has_error_in_cycle = False

        # 补帧机制：按真实时间对齐播放速度
        self._last_write_real_time = None    # 上次写入帧的真实时间戳
        self._cycle_start_real_time = None   # 周期开始的真实时间戳

        # 增强水印：缓存当前帧的上下文信息
        self._current_process_name = ""      # 当前步骤名称
        self._current_is_error = False       # 当前是否错误
        self._current_error_msg = ""         # 当前错误信息
        self._current_detected_classes = []  # 当前帧检测到的目标列表
        self._current_step_progress = ""     # 流程进度（如 "3/5"）
        self._current_warning_hint = ""      # 预警信息

    def _load_config(self, config):
        try:
            config_manager = ConfigManager()
            log_paths = config_manager.get_log_paths()
            base_path = log_paths.get('video_log', './log/videos')
            self.record_mode = log_paths.get('video_log_mode', 'error')
            # 从配置读取保留天数（不再硬编码 30）
            self.RETENTION_DAYS = log_paths.get('video_log_retention_days', 30)
            # 从配置读取单站点最大容量（MB）
            per_site_max_mb = log_paths.get('per_site_max_mb', 2048)
            self.MAX_DISK_USAGE_MB = per_site_max_mb

            self.base_path = base_path
            os.makedirs(self.base_path, exist_ok=True)
            self.output_dir = base_path

            site_name = config.get('name', 'unknown_site').strip("'")
            safe_name = self.SITE_NAME_MAP.get(site_name, site_name)
            self.site_output_dir = os.path.join(self.output_dir, safe_name)
            os.makedirs(self.site_output_dir, exist_ok=True)

            self._cleanup_old_files()

            LOGGER.debug(f"视频日志配置: output={self.site_output_dir}, mode={self.record_mode}, retention={self.RETENTION_DAYS}d, max_mb={self.MAX_DISK_USAGE_MB}")
        except Exception as e:
            LOGGER.error(f"加载视频日志配置失败: {e}")
            self.site_output_dir = './log/videos'
            self.record_mode = 'error'
            self.RETENTION_DAYS = 30
            self.MAX_DISK_USAGE_MB = 2048
            os.makedirs(self.site_output_dir, exist_ok=True)

    def _cleanup_old_files(self):
        try:
            if not os.path.exists(self.site_output_dir):
                return
            cutoff = datetime.now() - timedelta(days=self.RETENTION_DAYS)
            removed = 0
            total_size_mb = 0

            for f in os.listdir(self.site_output_dir):
                filepath = os.path.join(self.site_output_dir, f)
                if not os.path.isfile(filepath):
                    continue
                try:
                    mtime = datetime.fromtimestamp(os.path.getmtime(filepath))
                    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
                    total_size_mb += file_size_mb

                    if mtime < cutoff:
                        os.remove(filepath)
                        removed += 1
                        total_size_mb -= file_size_mb
                except OSError:
                    continue

            if total_size_mb > self.MAX_DISK_USAGE_MB:
                self._cleanup_by_size()

            if removed > 0:
                LOGGER.info(f"清理过期视频: 删除{removed}个文件 (保留{self.RETENTION_DAYS}天)")
        except Exception as e:
            LOGGER.error(f"清理旧视频失败: {e}")

    def _cleanup_by_size(self):
        try:
            files = []
            for f in os.listdir(self.site_output_dir):
                filepath = os.path.join(self.site_output_dir, f)
                if os.path.isfile(filepath):
                    mtime = os.path.getmtime(filepath)
                    size = os.path.getsize(filepath)
                    files.append((filepath, mtime, size))

            files.sort(key=lambda x: x[1])
            total_size = sum(f[2] for f in files)
            target = self.MAX_DISK_USAGE_MB * 1024 * 1024 * 0.8
            removed = 0

            for filepath, mtime, size in files:
                if total_size <= target:
                    break
                try:
                    os.remove(filepath)
                    total_size -= size
                    removed += 1
                except OSError:
                    continue

            if removed > 0:
                LOGGER.warning(f"磁盘空间管理: 删除{removed}个旧视频，释放空间")
        except Exception as e:
            LOGGER.error(f"按大小清理视频失败: {e}")

    def start_cycle(self):
        try:
            if self.writer is not None:
                self._safe_end_previous_cycle()

            self._segment_index = 0
            self._segment_files = []
            self._has_error_in_cycle = False
            self._segment_start_time = datetime.now()
            # Writer 延迟到首帧到达时按实际尺寸懒创建
            self.writer = None
            self.current_file = None
            self.frame_count = 0
            self._frame_counter = 0

            self.cycle_start_time = datetime.now()
            self._cycle_start_real_time = time.time()
            self._last_write_real_time = time.time()
            LOGGER.info(f"开始新的录制周期 -> {self.site_output_dir}")
            return True

        except Exception as e:
            LOGGER.error(f"开始录制周期失败: {e}", exc_info=True)
            return False

    SITE_NAME_MAP = {
        "投板站-类型一": "site1",
        "投板站-类型二": "site2",
        "Tray盘上IC站": "site3",
        "印刷站": "site4",
        "钢网清洗站": "site5",
    }

    FOURCC_CANDIDATES = ['mp4v', 'avc1', 'H264', 'XVID']

    def _create_segment_file(self):
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            seg_suffix = f"_seg{self._segment_index}" if self._segment_index > 0 else ""
            filename = f"cycle_{timestamp}{seg_suffix}.mp4"
            filepath = os.path.join(self.site_output_dir, filename)

            self.writer = None
            for fourcc_str in self.FOURCC_CANDIDATES:
                fourcc = cv2.VideoWriter_fourcc(*fourcc_str)
                writer = cv2.VideoWriter(filepath, fourcc, self.FPS, self.frame_size)
                if writer.isOpened():
                    self.writer = writer
                    LOGGER.debug(f"视频编码器: {fourcc_str}")
                    break
                else:
                    writer.release()
                    LOGGER.warning(f"编码器 {fourcc_str} 不可用，尝试下一个")

            if self.writer is None:
                LOGGER.error(f"所有编码器均不可用，无法创建视频写入器: {filepath}")
                return None

            self.current_file = filepath
            self.frame_count = 0
            self._frame_counter = 0
            self._segment_start_time = datetime.now()
            self._segment_files.append(filepath)
            return filepath

        except Exception as e:
            LOGGER.error(f"创建分段文件失败: {e}")
            return None

    def write_frame(self, frame, process_name="", is_error=False, error_msg="",
                    detected_classes=None, step_progress="", warning_hint=""):
        """
        写入一帧到当前视频（带补帧 + 增强水印）

        :param frame: 图像帧
        :param process_name: 当前步骤名称
        :param is_error: 是否为错误状态
        :param error_msg: 错误信息
        :param detected_classes: 当前帧检测到的目标列表（如 ['IC', 'clip-open']）
        :param step_progress: 流程进度（如 "3/5"）
        :param warning_hint: 预警信息（如 "目检时间 8s/10s"）
        """
        try:
            # 懒创建：首帧到达时按实际尺寸创建 writer
            if self.writer is None:
                if frame is not None and self.frame_size is None:
                    self.frame_size = (frame.shape[1], frame.shape[0])
                    LOGGER.debug(f"首帧到达，按实际尺寸创建VideoWriter: {self.frame_size}")
                if self.frame_size is None:
                    return False  # 仍无尺寸，无法创建
                if not self._create_segment_file():
                    return False

            if self.writer is None or not self.writer.isOpened():
                return False

            if is_error:
                self._has_error_in_cycle = True

            # 更新缓存的上下文信息（供补帧时使用）
            if process_name:
                self._current_process_name = process_name
            if is_error:
                self._current_is_error = is_error
            if error_msg:
                self._current_error_msg = error_msg
            if detected_classes is not None:
                self._current_detected_classes = detected_classes
            if step_progress:
                self._current_step_progress = step_progress
            if warning_hint:
                self._current_warning_hint = warning_hint

            # 动态采样间隔：错误时加密录制
            if self._current_is_error or self._current_error_msg:
                self.record_interval = self.RECORD_INTERVAL_ERROR
            else:
                self.record_interval = self.RECORD_INTERVAL_NORMAL

            self._frame_counter += 1

            if self._frame_counter % self.record_interval != 0:
                return True

            if self._segment_start_time:
                elapsed = (datetime.now() - self._segment_start_time).total_seconds()
                if elapsed >= self.MAX_SEGMENT_DURATION:
                    self._rotate_segment()

            # 补帧：按真实时间对齐播放速度
            self._pad_frames(frame)

            watermarked_frame = self._add_watermark(
                frame, self._current_process_name,
                self._current_is_error, self._current_error_msg,
                self._current_detected_classes,
                self._current_step_progress,
                self._current_warning_hint
            )

            if watermarked_frame.shape[:2][::-1] != self.frame_size:
                watermarked_frame = cv2.resize(watermarked_frame, self.frame_size)

            self.writer.write(watermarked_frame)
            self.frame_count += 1
            self._last_write_real_time = time.time()
            return True

        except Exception as e:
            LOGGER.error(f"写入视频帧失败: {e}")
            return False

    def _pad_frames(self, frame):
        """
        补帧机制：按真实时间对齐播放速度

        原理：计算距上次写入的真实时间间隔，乘以FPS得出应写入的帧数，
        减去已写入的帧数，差额即为需要补的帧数。
        补帧使用上一帧的图像（静止画面），水印时间戳保持递增。
        """
        if self._last_write_real_time is None or self._cycle_start_real_time is None:
            return

        now = time.time()
        real_elapsed = now - self._cycle_start_real_time
        expected_frames = int(real_elapsed * self.FPS)
        frames_to_pad = expected_frames - self.frame_count

        # 限制单次补帧上限，避免长时间未写入后一次性补大量帧
        MAX_PAD_PER_CALL = self.FPS * 5  # 最多补5秒的帧
        frames_to_pad = min(frames_to_pad, MAX_PAD_PER_CALL)

        if frames_to_pad <= 0:
            return

        # 补帧：写入重复图像，水印使用递增的模拟时间戳
        for i in range(frames_to_pad):
            pad_timestamp = self._last_write_real_time + (i + 1) / self.FPS
            pad_datetime = datetime.fromtimestamp(pad_timestamp)

            watermarked = self._add_watermark(
                frame, self._current_process_name,
                self._current_is_error, self._current_error_msg,
                self._current_detected_classes,
                self._current_step_progress,
                self._current_warning_hint,
                override_timestamp=pad_datetime
            )

            if watermarked.shape[:2][::-1] != self.frame_size:
                watermarked = cv2.resize(watermarked, self.frame_size)

            self.writer.write(watermarked)
            self.frame_count += 1

    def _rotate_segment(self):
        try:
            self._release_writer()
            self._segment_index += 1
            LOGGER.info(f"视频分段: 切换到第{self._segment_index}段")
            self._create_segment_file()
        except Exception as e:
            LOGGER.error(f"视频分段切换失败: {e}")

    def end_cycle(self, has_error=False):
        if self.writer is None and not self._segment_files:
            return None

        file_to_rename = self.current_file
        frame_cnt = self.frame_count
        duration = (datetime.now() - self.cycle_start_time).total_seconds() if self.cycle_start_time else 0

        self._release_writer()

        if duration < self.MIN_CYCLE_DURATION and not has_error and not self._has_error_in_cycle:
            self._cleanup_segment_files()
            LOGGER.debug(f"周期过短({duration:.1f}s)，丢弃视频")
            self._reset_cycle_state()
            return None

        final_has_error = has_error or self._has_error_in_cycle

        if len(self._segment_files) > 1:
            return self._finalize_multi_segment(final_has_error, frame_cnt, duration)

        if not file_to_rename or not os.path.exists(file_to_rename):
            self._reset_cycle_state()
            return None

        result = self._rename_single_file(file_to_rename, final_has_error, frame_cnt, duration)
        self._reset_cycle_state()
        return result

    def _rename_single_file(self, file_to_rename, has_error, frame_cnt, duration):
        try:
            site_name = os.path.basename(self.site_output_dir)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            if has_error:
                new_filename = f"ERROR_{site_name}_{timestamp}.mp4"
            elif self.record_mode == 'all':
                new_filename = f"OK_{site_name}_{timestamp}.mp4"
            else:
                os.remove(file_to_rename)
                LOGGER.debug(f"丢弃正常周期视频（{frame_cnt}帧, {duration:.1f}s）")
                return None

            new_path = os.path.join(self.site_output_dir, new_filename)
            os.rename(file_to_rename, new_path)
            tag = "异常" if has_error else "正常"
            LOGGER.warning(f"{tag}周期 -> {new_filename} ({frame_cnt}帧, {duration:.1f}s)")
            return new_path

        except Exception as e:
            LOGGER.error(f"重命名视频文件失败: {e}", exc_info=True)
            return file_to_rename

    def _finalize_multi_segment(self, has_error, frame_cnt, duration):
        try:
            site_name = os.path.basename(self.site_output_dir)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            if has_error:
                prefix = f"ERROR_{site_name}_{timestamp}"
            elif self.record_mode == 'all':
                prefix = f"OK_{site_name}_{timestamp}"
            else:
                self._cleanup_segment_files()
                LOGGER.debug(f"丢弃多段正常周期视频（{duration:.1f}s）")
                self._reset_cycle_state()
                return None

            final_path = os.path.join(self.site_output_dir, f"{prefix}.mp4")

            if len(self._segment_files) == 1:
                os.rename(self._segment_files[0], final_path)
            else:
                renamed_segments = []
                for i, seg_path in enumerate(self._segment_files):
                    seg_name = f"{prefix}_part{i + 1}.mp4"
                    seg_new = os.path.join(self.site_output_dir, seg_name)
                    os.rename(seg_path, seg_new)
                    renamed_segments.append(seg_name)
                final_path = os.path.join(self.site_output_dir, f"{prefix}_part1.mp4")
                LOGGER.info(f"多段视频: {', '.join(renamed_segments)}")

            tag = "异常" if has_error else "正常"
            LOGGER.warning(f"{tag}多段周期 -> {os.path.basename(final_path)} ({duration:.1f}s, {len(self._segment_files)}段)")
            self._reset_cycle_state()
            return final_path

        except Exception as e:
            LOGGER.error(f"多段视频合并失败: {e}", exc_info=True)
            self._reset_cycle_state()
            return self._segment_files[0] if self._segment_files else None

    def _cleanup_segment_files(self):
        for f in self._segment_files:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except OSError:
                pass

    def _reset_cycle_state(self):
        self._segment_files = []
        self._segment_index = 0
        self._has_error_in_cycle = False
        self.current_file = None
        self.frame_count = 0
        self.cycle_start_time = None
        self._cycle_start_real_time = None
        self._last_write_real_time = None
        self._current_process_name = ""
        self._current_is_error = False
        self._current_error_msg = ""
        self._current_detected_classes = []
        self._current_step_progress = ""
        self._current_warning_hint = ""

    def _release_writer(self):
        try:
            if self.writer is not None:
                self.writer.release()
        except Exception as e:
            LOGGER.error(f"释放writer失败: {e}")
        finally:
            self.writer = None

    def _safe_end_previous_cycle(self):
        file_to_save = self.current_file
        self._release_writer()

        all_files = self._segment_files.copy()
        if file_to_save and file_to_save not in all_files:
            all_files.append(file_to_save)

        for f in all_files:
            if f and os.path.exists(f):
                try:
                    site_name = os.path.basename(self.site_output_dir)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    new_filename = f"INTERRUPTED_{site_name}_{timestamp}.mp4"
                    new_path = os.path.join(self.site_output_dir, new_filename)
                    os.rename(f, new_path)
                    LOGGER.warning(f"保存被中断的周期视频: {new_filename}")
                    break
                except Exception as e:
                    LOGGER.error(f"保存中断视频失败: {e}")

        self._reset_cycle_state()

    def _add_watermark(self, frame, text, is_error=False, error_msg="",
                       detected_classes=None, step_progress="", warning_hint="",
                       override_timestamp=None):
        """
        增强水印：时间戳 + 步骤/错误信息 + 检测目标 + 流程进度 + 预警

        水印布局：
        ┌─────────────────────────────────────────────────┐
        │ 2024-01-15 14:30:25.123              [IC按压]   │  ← 第1行：时间戳 + 当前步骤
        │ 步骤 3/5  |  检测: IC(1) clip-close(1)         │  ← 第2行：进度 + 检测目标
        │ ⚠ 目检时间不足风险 8s/10s                      │  ← 第3行：预警（黄色）
        │ Frame:245  02:15  Seg:0                         │  ← 底部：帧信息
        └─────────────────────────────────────────────────┘
        """
        try:
            if len(frame.shape) == 2:
                frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)

            height, width = frame.shape[:2]
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.6
            thickness = 1
            line_height = 22  # 每行水印的像素高度

            # 使用覆盖时间戳（补帧时使用递增的模拟时间）
            now = override_timestamp if override_timestamp else datetime.now()
            timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

            # === 第1行：时间戳（左上角） ===
            ts_text = timestamp_str
            ts_size = cv2.getTextSize(ts_text, font, font_scale, thickness)[0]
            cv2.rectangle(frame, (5, 5), (ts_size[0] + 10, ts_size[1] + 10), (0, 0, 0), -1)
            cv2.putText(frame, ts_text, (8, ts_size[1] + 5), font, font_scale, (255, 255, 255), thickness)

            # === 第1行右侧：步骤/错误信息 ===
            if error_msg:
                info_text = f"[ERROR] {error_msg}"
                info_color = (0, 50, 255)
            elif text:
                info_text = f"[{text}]"
                info_color = (0, 200, 255) if is_error else (0, 180, 0)
            else:
                info_text = ""
                info_color = (200, 200, 200)

            if info_text:
                info_size = cv2.getTextSize(info_text, font, font_scale, thickness)[0]
                info_x = max(10, width - info_size[0] - 15)
                info_y = ts_size[1] + 5

                bg_color = (40, 40, 40) if is_error else (30, 30, 30)
                cv2.rectangle(
                    frame,
                    (info_x - 5, info_y - info_size[1] - 5),
                    (info_x + info_size[0] + 5, info_y + 5),
                    bg_color, -1
                )
                cv2.putText(frame, info_text, (info_x, info_y), font, font_scale, info_color, thickness)

            # === 第2行：流程进度 + 检测目标（左上角，第1行下方） ===
            line2_parts = []
            if step_progress:
                line2_parts.append(f"Step {step_progress}")
            if detected_classes:
                class_counts = Counter(detected_classes)
                class_str = " ".join(f"{k}({v})" for k, v in class_counts.items())
                line2_parts.append(f"Det: {class_str}")

            if line2_parts:
                line2_text = "  |  ".join(line2_parts)
                line2_y = ts_size[1] + 10 + line_height
                line2_size = cv2.getTextSize(line2_text, font, font_scale * 0.7, thickness)[0]

                cv2.rectangle(
                    frame,
                    (5, line2_y - line2_size[1] - 5),
                    (line2_size[0] + 10, line2_y + 5),
                    (0, 0, 0), -1
                )
                cv2.putText(frame, line2_text, (8, line2_y),
                            font, font_scale * 0.7, (180, 220, 255), thickness)

            # === 第3行：预警信息（黄色，左上角，第2行下方） ===
            if warning_hint:
                warn_text = f"!! {warning_hint}"
                warn_y = ts_size[1] + 10 + line_height * 2
                warn_size = cv2.getTextSize(warn_text, font, font_scale * 0.7, thickness)[0]

                cv2.rectangle(
                    frame,
                    (5, warn_y - warn_size[1] - 5),
                    (warn_size[0] + 10, warn_y + 5),
                    (0, 0, 80), -1
                )
                cv2.putText(frame, warn_text, (8, warn_y),
                            font, font_scale * 0.7, (0, 220, 255), thickness)

            # === 底部：帧信息 ===
            elapsed = ""
            if self.cycle_start_time:
                sec = (datetime.now() - self.cycle_start_time).total_seconds()
                m, s = divmod(int(sec), 60)
                elapsed = f"{m:02d}:{s:02d}"

            count_text = f"Frame:{self.frame_count}  {elapsed}  Seg:{self._segment_index}"
            count_size = cv2.getTextSize(count_text, font, font_scale * 0.8, thickness)[0]
            cv2.rectangle(
                frame,
                (5, height - count_size[1] - 10),
                (count_size[0] + 10, height - 5),
                (0, 0, 0), -1
            )
            cv2.putText(
                frame, count_text, (8, height - 8),
                font, font_scale * 0.8, (180, 180, 180), thickness
            )

            return frame

        except Exception as e:
            LOGGER.error(f"添加水印失败: {e}")
            return frame

    def update_frame_size(self, width, height):
        self.frame_size = (width, height)
        LOGGER.debug(f"更新视频帧尺寸: {width}x{height}")

    def force_stop(self):
        file_to_save = self.current_file
        self._release_writer()

        all_files = self._segment_files.copy()
        if file_to_save and file_to_save not in all_files:
            all_files.append(file_to_save)

        for f in all_files:
            if f and os.path.exists(f):
                try:
                    site_name = os.path.basename(self.site_output_dir)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    new_filename = f"INTERRUPTED_{site_name}_{timestamp}.mp4"
                    new_path = os.path.join(self.site_output_dir, new_filename)
                    os.rename(f, new_path)
                    LOGGER.warning(f"强制停止，保留未完成视频: {new_filename}")
                    break
                except Exception as e:
                    LOGGER.error(f"重命名失败: {e}")

        self._reset_cycle_state()
