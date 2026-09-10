"""
日志管理器（单例模式）
负责：系统日志页面的所有功能（文字日志、视频日志列表、图片/视频预览播放）
"""

import os
from PySide6.QtWidgets import (QFileDialog, QMessageBox, QListWidget, QListWidgetItem, QApplication)
from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from datetime import datetime
from config.LoggerSetting import *


class LogManager:
    """
    日志管理器 - 单例

    功能：
    1. 文字日志刷新/导出/清空
    2. 视频日志列表刷新/清空
    3. 图片/视频预览播放
    4. 统计信息更新
    """

    _instance = None

    SITE_DISPLAY_MAP = {
        "site1": "投板站-类型一",
        "site2": "投板站-类型二",
        "site3": "Tray盘上IC站",
        "site4": "印刷站",
    }

    def __init__(self):
        if LogManager._instance is not None:
            raise RuntimeError("LogManager is a singleton!")
        LogManager._instance = self

        self.main_window = None
        self.config = None
        self.media_player = None
        self.audio_output = None
        self.current_video_path = None
        self._slider_updating = False
        self._playback_retries = 0
        self._max_retries = 2

    @classmethod
    def get_instance(cls):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def init(cls, main_window, config):
        """初始化单例"""
        instance = cls.get_instance()
        instance.main_window = main_window
        instance.config = config
        LOGGER.info("LogManager 已初始化")
        instance._populate_text_log_dates()
        if hasattr(main_window, 'combo_text_log_date'):
            main_window.combo_text_log_date.currentIndexChanged.connect(instance._on_log_date_changed)
        instance._connect_slider_signals()
        return instance

    def _connect_slider_signals(self):
        """连接视频进度条信号"""
        slider = getattr(self.main_window, 'slider_video_position', None)
        if slider:
            slider.sliderPressed.connect(self._on_slider_pressed)
            slider.sliderReleased.connect(self._on_slider_released)
            slider.valueChanged.connect(self._on_slider_value_changed)

    def _on_slider_pressed(self):
        self._slider_updating = True

    def _on_slider_released(self):
        self._slider_updating = False
        slider = getattr(self.main_window, 'slider_video_position', None)
        if slider and self.media_player:
            position = slider.value()
            self.media_player.setPosition(position)

    def _on_slider_value_changed(self, value):
        if self._slider_updating and self.media_player:
            self.media_player.setPosition(value)

    # ========== 文字日志 ==========

    def _populate_text_log_dates(self):
        cb = getattr(self.main_window, 'combo_text_log_date', None)
        if not cb:
            return
        cb.blockSignals(True)
        cb.clear()
        cb.addItem("今天", "")
        today = datetime.now().strftime('%Y-%m-%d')
        from config.LoggerSetting import LOG_DIR
        try:
            dates = []
            for fname in os.listdir(LOG_DIR):
                if fname.startswith('info_') and fname.endswith('.log'):
                    date_str = fname.replace('info_', '').replace('.log', '')
                    if date_str != today:
                        dates.append(date_str)
            dates.sort(reverse=True)
            for d in dates:
                cb.addItem(d, d)
        except Exception:
            pass
        cb.blockSignals(False)

    def _get_current_log_file(self):
        cb = getattr(self.main_window, 'combo_text_log_date', None)
        if cb and cb.currentData():
            date_str = cb.currentData()
        else:
            date_str = datetime.now().strftime('%Y-%m-%d')
        from config.LoggerSetting import LOG_DIR
        return os.path.join(LOG_DIR, f'info_{date_str}.log')

    def _on_log_date_changed(self, index):
        self.on_refresh_text_log()

    def on_refresh_text_log(self):
        """刷新文本日志"""
        try:
            log_file = self._get_current_log_file()
            if not os.path.exists(log_file):
                self.main_window.text_log.setPlainText(f"日志文件不存在: {log_file}")
                self.update_log_stats(text_count=0)
                return

            with open(log_file, 'r', encoding='utf-8') as f:
                content = f.read()
                self.main_window.text_log.setPlainText(content)
                line_count = len(content.split('\n')) if content else 0
                self.update_log_stats(text_count=line_count)

            show_msg = getattr(self.main_window, 'show_msg', print)
            show_msg("文本日志已刷新")
        except Exception as e:
            show_msg = getattr(self.main_window, 'show_msg', print)
            show_msg(f"刷新文本日志失败: {e}")

    def on_clear_text_log(self):
        """清空文本日志显示"""
        self.main_window.text_log.clear()

        show_msg = getattr(self.main_window, 'show_msg', print)
        show_msg("文本日志已清空")

    def on_export_text_log(self):
        """导出文本日志"""
        file_path, _ = QFileDialog.getSaveFileName(
            self.main_window, "导出日志", "log_export.txt", "文本文件 (*.txt)"
        )
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(self.main_window.text_log.toPlainText())
                QMessageBox.information(self.main_window, "成功", f"日志已导出到:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self.main_window, "失败", f"导出失败: {e}")

    # ========== 视频日志列表 ==========

    def on_refresh_image_log(self):
        """刷新视频日志"""
        self.refresh_video_log_list()

    def _resolve_display_name(self, rel_dir, filename):
        """将英文站点目录名映射回中文显示名"""
        parts = rel_dir.replace('\\', '/').split('/')
        mapped_parts = [self.SITE_DISPLAY_MAP.get(p, p) for p in parts]
        mapped_dir = '/'.join(mapped_parts)
        return f"{mapped_dir}/{filename}" if mapped_dir != '.' else filename

    def refresh_video_log_list(self):
        """刷新视频日志列表"""
        try:
            log_paths = self.config.get_log_paths()
            video_log_path = log_paths.get('video_log', './log/videos')

            if not os.path.exists(video_log_path):
                self.main_window.list_image_log.clear()
                self.show_msg(f"视频日志文件夹不存在: {video_log_path}")
                return

            self.main_window.list_image_log.clear()

            video_extensions = ['.mp4', '.avi', '.mov', '.mkv']
            video_files = []
            for root, dirs, files in os.walk(video_log_path):
                for file in files:
                    if any(file.lower().endswith(ext) for ext in video_extensions):
                        full_path = os.path.join(root, file)
                        rel_dir = os.path.relpath(root, video_log_path)
                        display_name = self._resolve_display_name(rel_dir, file)
                        video_files.append((display_name, full_path))

            video_files.sort(key=lambda x: os.path.getmtime(x[1]), reverse=True)

            self.main_window.list_image_log.setViewMode(QListWidget.ListMode)
            self.main_window.list_image_log.setIconSize(QSize(32, 32))

            for display_name, full_path in video_files[:100]:
                item = QListWidgetItem(self.main_window.list_image_log)

                filename = os.path.basename(display_name)
                if "ERROR" in filename:
                    icon_text = "⚠️"
                elif "INTERRUPTED" in filename:
                    icon_text = "🔴"
                else:
                    icon_text = "✅"

                item.setText(f"{icon_text} {display_name}")
                item.setData(Qt.ItemDataRole.UserRole, full_path)

                file_size = os.path.getsize(full_path)
                file_mtime = os.path.getmtime(full_path)
                mtime_str = datetime.fromtimestamp(file_mtime).strftime("%m-%d %H:%M")
                size_str = f"{file_size/1024/1024:.1f}MB" if file_size > 1024*1024 else f"{file_size/1024:.0f}KB"

                is_valid, reason = self._validate_video_file(full_path)
                validity_tip = f"\n状态: {'✓ 可播放' if is_valid else '✗ ' + reason}" if not is_valid else "\n状态: ✓ 可播放"
                item.setToolTip(f"{filename}\n路径: {full_path}\n大小: {size_str}\n时间: {mtime_str}{validity_tip}")

                from PySide6.QtGui import QIcon
                item.setIcon(QIcon.fromTheme("video-x-generic"))

            self.update_log_stats(image_count=len(video_files))
            self.show_msg(f"视频日志已刷新，共 {len(video_files)} 个")
            LOGGER.info(f"视频日志列表已刷新，共 {len(video_files)} 个")

        except Exception as e:
            self.show_msg(f"刷新视频日志失败: {e}")
            LOGGER.error(f"刷新视频日志失败: {e}")

    def on_clear_image_log(self):
        """清空视频日志列表"""
        self.main_window.list_image_log.clear()
        self._stop_video_player()
        self.show_msg("视频日志列表已清空")

    # ========== 视频/图片预览 ==========

    def _validate_video_file(self, video_path):
        """验证视频文件是否可播放"""
        try:
            if not os.path.exists(video_path):
                return False, "文件不存在"

            file_size = os.path.getsize(video_path)
            if file_size == 0:
                return False, "文件为空(0字节)"

            if file_size < 1024:
                return False, f"文件过小({file_size}字节)，可能损坏"

            with open(video_path, 'rb') as f:
                header = f.read(12)

            if len(header) < 8:
                return False, "文件头不完整"

            if header[:4] == b'\x00\x00\x00\x1c' or header[:4] == b'\x00\x00\x00\x20':
                pass
            elif header[:4] == b'ftyp':
                pass
            elif header[:4] == b'RIFF':
                pass
            elif header[:3] == b'\x1a\x45\xdf':
                pass
            else:
                try:
                    import cv2
                    cap = cv2.VideoCapture(video_path)
                    if not cap.isOpened():
                        cap.release()
                        return False, "无法解码(编码器不支持)"
                    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                    cap.release()
                    if frame_count <= 0:
                        return False, "无有效帧数据"
                except Exception:
                    return False, "格式无法识别"

            return True, ""

        except Exception as e:
            return False, f"验证失败: {e}"

    def on_image_log_clicked(self, item):
        """视频日志列表点击事件 - 播放视频"""
        try:
            video_path = item.data(Qt.ItemDataRole.UserRole)
            if not video_path:
                self.show_msg("无效的视频路径")
                return

            if not os.path.exists(video_path):
                self.show_msg("视频文件不存在")
                LOGGER.warning(f"视频文件不存在: {video_path}")
                return

            is_valid, reason = self._validate_video_file(video_path)
            if not is_valid:
                self.show_msg(f"视频文件异常: {reason}")
                LOGGER.warning(f"视频文件验证失败: {video_path} - {reason}")
                return

            self._play_video(video_path)

            filename = os.path.basename(video_path)
            if hasattr(self.main_window, 'label_preview_title'):
                self.main_window.label_preview_title.setText(f"正在播放: {filename}")
        except Exception as e:
            LOGGER.error(f"播放视频失败: {e}")
            self.show_msg(f"播放视频失败: {e}")

    def _play_video(self, video_path):
        """播放视频文件"""
        try:
            self._stop_video_player()

            self.media_player = QMediaPlayer()
            self.audio_output = QAudioOutput()
            self.media_player.setAudioOutput(self.audio_output)
            self.media_player.setVideoOutput(self.main_window.video_player)

            self.media_player.errorOccurred.connect(self._on_media_error)
            self.media_player.mediaStatusChanged.connect(self._on_media_status_changed)
            self.media_player.positionChanged.connect(self._on_position_changed)
            self.media_player.durationChanged.connect(self._on_duration_changed)
            self.media_player.playbackStateChanged.connect(self._on_playback_state_changed)

            abs_path = os.path.abspath(video_path)
            url = QUrl.fromLocalFile(abs_path)
            self.media_player.setSource(url)

            self.current_video_path = video_path
            self._playback_retries = 0
            LOGGER.info(f"开始播放视频: {video_path}")

        except Exception as e:
            LOGGER.error(f"创建视频播放器失败: {e}", exc_info=True)
            self.show_msg(f"无法播放视频: {e}")

    def _on_position_changed(self, position):
        """视频播放位置变化 - 更新进度条和时间标签"""
        if self._slider_updating:
            return

        slider = getattr(self.main_window, 'slider_video_position', None)
        if slider:
            slider.blockSignals(True)
            slider.setValue(position)
            slider.blockSignals(False)

        label = getattr(self.main_window, 'label_video_time', None)
        if label and self.media_player:
            duration = self.media_player.duration()
            current_str = self._format_time(position)
            total_str = self._format_time(duration)
            label.setText(f"{current_str} / {total_str}")

    def _on_duration_changed(self, duration):
        """视频总时长变化 - 更新进度条范围"""
        slider = getattr(self.main_window, 'slider_video_position', None)
        if slider:
            slider.blockSignals(True)
            slider.setRange(0, duration)
            slider.blockSignals(False)

        label = getattr(self.main_window, 'label_video_time', None)
        if label and self.media_player:
            position = self.media_player.position()
            current_str = self._format_time(position)
            total_str = self._format_time(duration)
            label.setText(f"{current_str} / {total_str}")

    def _on_playback_state_changed(self, state):
        """播放状态变化 - 更新播放按钮文字"""
        btn = getattr(self.main_window, 'btn_video_play', None)
        if btn:
            if state == QMediaPlayer.PlaybackState.PlayingState:
                btn.setText("⏸")
            else:
                btn.setText("▶")

        if state == QMediaPlayer.PlaybackState.StoppedState:
            slider = getattr(self.main_window, 'slider_video_position', None)
            if slider:
                slider.blockSignals(True)
                slider.setValue(0)
                slider.blockSignals(False)

    @staticmethod
    def _format_time(ms):
        """将毫秒格式化为 mm:ss"""
        total_seconds = ms // 1000
        minutes, seconds = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _on_media_error(self, error, error_string):
        """媒体播放错误处理"""
        LOGGER.error(f"视频播放错误: error={error}, msg={error_string}, file={self.current_video_path}")

        if self._playback_retries < self._max_retries:
            self._playback_retries += 1
            LOGGER.info(f"尝试重新播放(第{self._playback_retries}次)...")
            from PySide6.QtCore import QTimer
            QTimer.singleShot(500, self._retry_play)
            return

        error_details = {
            QMediaPlayer.Error.ResourceError: "资源错误(文件不存在或无法访问)",
            QMediaPlayer.Error.FormatError: "格式错误(编码不支持或文件损坏)",
            QMediaPlayer.Error.NetworkError: "网络错误",
            QMediaPlayer.Error.AccessDeniedError: "访问被拒绝(权限不足)",
        }
        detail = error_details.get(error, "")
        msg = f"视频播放错误: {error_string}"
        if detail:
            msg += f"\n({detail})"
        self.show_msg(msg)

    def _retry_play(self):
        """重试播放视频"""
        if self.current_video_path and os.path.exists(self.current_video_path):
            try:
                if self.media_player:
                    self.media_player.play()
                else:
                    self._play_video(self.current_video_path)
            except Exception as e:
                LOGGER.error(f"重试播放失败: {e}")
                self.show_msg(f"重试播放失败: {e}")

    def _on_media_status_changed(self, status):
        """媒体状态变化处理"""
        status_names = {
            QMediaPlayer.MediaStatus.NoMedia: "无媒体",
            QMediaPlayer.MediaStatus.LoadingMedia: "加载中",
            QMediaPlayer.MediaStatus.LoadedMedia: "已加载",
            QMediaPlayer.MediaStatus.BufferingMedia: "缓冲中",
            QMediaPlayer.MediaStatus.StalledMedia: "停滞",
            QMediaPlayer.MediaStatus.BufferedMedia: "已缓冲",
            QMediaPlayer.MediaStatus.EndOfMedia: "播放结束",
            QMediaPlayer.MediaStatus.InvalidMedia: "无效媒体",
        }
        status_name = status_names.get(status, str(status))
        LOGGER.debug(f"媒体状态: {status_name}")

        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            self._playback_retries = 0
            if self.media_player:
                self.media_player.play()

        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self.show_msg("视频格式不支持或文件损坏")

        elif status == QMediaPlayer.MediaStatus.StalledMedia:
            LOGGER.warning("视频播放停滞，可能网络或磁盘IO问题")

        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            btn = getattr(self.main_window, 'btn_video_play', None)
            if btn:
                btn.setText("▶")

    def _stop_video_player(self):
        """停止视频播放"""
        if self.media_player is not None:
            try:
                self.media_player.stop()
                self.media_player.setSource(QUrl())
                self.media_player.errorOccurred.disconnect(self._on_media_error)
                self.media_player.mediaStatusChanged.disconnect(self._on_media_status_changed)
                self.media_player.positionChanged.disconnect(self._on_position_changed)
                self.media_player.durationChanged.disconnect(self._on_duration_changed)
                self.media_player.playbackStateChanged.disconnect(self._on_playback_state_changed)
                self.media_player.deleteLater()
            except Exception:
                pass
            finally:
                self.media_player = None

        if self.audio_output is not None:
            try:
                self.audio_output.deleteLater()
            except Exception:
                pass
            finally:
                self.audio_output = None

        if hasattr(self.main_window, 'btn_video_play'):
            self.main_window.btn_video_play.setText("▶")

        slider = getattr(self.main_window, 'slider_video_position', None)
        if slider:
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)

        label = getattr(self.main_window, 'label_video_time', None)
        if label:
            label.setText("00:00 / 00:00")

    def on_video_play_clicked(self):
        """视频播放/暂停按钮"""
        if self.media_player is None and self.current_video_path:
            self._play_video(self.current_video_path)
            return

        if self.media_player is not None:
            state = self.media_player.playbackState()
            if state == QMediaPlayer.PlaybackState.PlayingState:
                self.media_player.pause()
            else:
                self.media_player.play()

    # ========== 统计信息 ==========

    def update_log_stats(self, text_count=None, image_count=None):
        """更新日志统计信息显示"""
        if hasattr(self.main_window, 'label_log_stats'):
            text_count_str = str(text_count) if text_count is not None else "?"
            image_count_str = str(image_count) if image_count is not None else "?"

            self.main_window.label_log_stats.setText(
                f"📄 文本日志: {text_count_str} 行 | 🎬 视频日志: {image_count_str} 个"
            )

    # ========== 辅助方法 ==========

    def show_msg(self, msg):
        """显示消息"""
        if hasattr(self.main_window, 'show_msg'):
            self.main_window.show_msg(msg)
        else:
            print(msg)

    def stop(self):
        """停止时清理资源"""
        self._stop_video_player()
