"""
数据分析控制器（单例模式）
负责：数据分析页面的所有功能（图表绘制、数据表格、统计摘要、结算操作）
"""

import os
import subprocess
import sys
import threading
import socket
import time
from PySide6.QtWidgets import QMessageBox, QApplication, QTableWidgetItem
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
import matplotlib.pyplot as plt
from config.LoggerSetting import *


class DataAnalysisController:
    """
    数据分析控制器 - 单例
    
    功能：
    1. 初始化数据统计管理器
    2. 图表绘制（NG率趋势 + 作业量柱状图）
    3. 数据表格显示
    4. 统计摘要更新
    5. 手动结算触发
    """
    
    _instance = None
    
    def __init__(self):
        if DataAnalysisController._instance is not None:
            raise RuntimeError("DataAnalysisController is a singleton!")
        DataAnalysisController._instance = self
        
        self.main_window = None
        self.config = None
        self.data_stats_manager = None
        self._web_server = None
        self._web_server_port = None
        self._vite_process = None
    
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
        
        try:
            from tools.DataStatsManager import DataStatsManager, SiteDataRecorder
            instance.data_stats_manager = DataStatsManager(config)
            SiteDataRecorder.init(instance.data_stats_manager)
            instance.data_stats_manager.start()
            LOGGER.info("DataAnalysisController 已初始化，数据统计管理器已启动")
            
            instance._start_api_server()
            
            instance._init_empty_chart()
            
            QTimer.singleShot(500, instance._auto_load_on_startup)
        except Exception as e:
            LOGGER.error(f"初始化数据统计管理器失败: {e}")
            instance.data_stats_manager = None
            if hasattr(main_window, 'label_total_summary'):
                main_window.label_total_summary.setText("⚠️ 数据统计功能初始化失败")
        
        return instance
    
    def _start_api_server(self):
        """启动数据API服务器"""
        try:
            from tools.DataAPI import DataAPIServer
            api_server = DataAPIServer.get_instance()
            port = api_server.start(self.data_stats_manager, self.config, port=8000)
            if port:
                self._api_port = port
                LOGGER.info(f"数据API服务器已启动，端口: {port}")
            else:
                LOGGER.warning("数据API服务器启动失败")
                self._api_port = None
        except Exception as e:
            LOGGER.error(f"启动数据API服务器失败: {e}")
            self._api_port = None
    
    def _get_site_name_mapping(self):
        """
        获取站点名称映射（支持热更新）
        每次调用时重新读取配置文件，确保配置更新后实时生效
        
        :return: dict {内部标识符: 友好名称}
        """
        if self.config:
            try:
                self.config.reload_config()
                return self.config.get_site_name_mapping()
            except Exception as e:
                LOGGER.warning(f"读取站点名称映射失败: {e}")
        return {}
    
    def _convert_site_name(self, internal_name):
        """
        将内部站点名称转换为友好名称
        
        :param internal_name: 内部标识符 (如: "站点1_63")
        :return: 友好名称 (如: "投板站-类型一")
        """
        if not internal_name:
            return internal_name
        
        mapping = self._get_site_name_mapping()
        
        if internal_name in mapping:
            return mapping[internal_name]
        
        if internal_name.startswith('站点') and '_' in internal_name:
            parts = internal_name.split('_')
            if len(parts) == 2:
                site_num = parts[0].replace('站点', '')
                generic_key = f'站点{site_num}'
                if generic_key in mapping:
                    return mapping[generic_key]
        
        return internal_name
    
    # ========== 图表初始化 ==========
    
    def _init_empty_chart(self):
        """初始化空图表"""
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
        
        for ax in [self.main_window.ax_ng_rate, self.main_window.ax_volume]:
            ax.clear()
            ax.set_facecolor('#f8f9fa')
        
        self.main_window.ax_ng_rate.set_title('NG率趋势 (%)', fontsize=12, fontweight='bold')
        self.main_window.ax_ng_rate.set_xlabel('日期')
        self.main_window.ax_ng_rate.set_ylabel('NG率')
        self.main_window.ax_ng_rate.text(
            0.5, 0.5, '暂无数据',
            transform=self.main_window.ax_ng_rate.transAxes,
            ha='center', va='center', fontsize=14, color='gray'
        )
        
        self.main_window.ax_volume.set_title('作业量统计', fontsize=12, fontweight='bold')
        self.main_window.ax_volume.set_xlabel('站点')
        self.main_window.ax_volume.set_ylabel('数量')
        self.main_window.ax_volume.text(
            0.5, 0.5, '暂无数据',
            transform=self.main_window.ax_volume.transAxes,
            ha='center', va='center', fontsize=14, color='gray'
        )
        
        self.main_window.fig.tight_layout()
        self.main_window.canvas.draw()
    
    # ========== 数据刷新 ==========
    
    def _auto_load_on_startup(self):
        """启动时自动加载最近数据"""
        try:
            self._load_data()
        except Exception as e:
            LOGGER.error(f"启动自动加载数据失败: {e}")
    
    def _load_data(self):
        """核心数据加载逻辑（供手动刷新和启动自动加载共用）"""
        if not self.data_stats_manager:
            return False
        
        start_date = self.main_window.date_start.date().toString('yyyy-MM-dd')
        end_date = self.main_window.date_end.date().toString('yyyy-MM-dd')
        
        summary = self.data_stats_manager.get_summary_by_date_range(start_date, end_date)
        
        if not summary:
            self.main_window.label_total_summary.setText("该时间范围内无历史数据")
            self._init_empty_chart()
            return True
        
        self._update_data_table(summary)
        self._draw_charts(summary)
        self._update_summary_label(summary)
        LOGGER.info(f"数据加载完成，共 {len(summary)} 天的记录")
        return True
    
    def on_refresh_clicked(self):
        """刷新数据分析（按钮触发）"""
        if not self.data_stats_manager:
            QMessageBox.warning(self.main_window, "提示", "数据统计管理器未初始化")
            return
        
        show_msg = getattr(self.main_window, 'show_msg', print)
        show_msg("正在加载数据...")
        QApplication.processEvents()
        
        if self._load_data():
            show_msg("数据加载完成")
    
    # ========== 表格更新 ==========
    
    def _update_data_table(self, summary):
        """更新数据表格"""
        table = self.main_window.table_data_analysis
        table.setRowCount(0)
        
        row_idx = 0
        sorted_dates = sorted(summary.keys())
        
        for date_str in sorted_dates:
            shifts = summary[date_str]
            for shift_name in sorted(shifts.keys()):
                sites = shifts[shift_name]
                for site_name, data in sites.items():
                    table.insertRow(row_idx)
                    
                    friendly_name = self._convert_site_name(site_name)
                    
                    table.setItem(row_idx, 0, QTableWidgetItem(date_str))
                    table.setItem(row_idx, 1, QTableWidgetItem(shift_name))
                    table.setItem(row_idx, 2, QTableWidgetItem(friendly_name))
                    table.setItem(row_idx, 3, QTableWidgetItem(str(data.get('作业数量', 0))))
                    table.setItem(row_idx, 4, QTableWidgetItem(str(data.get('正确数量', 0))))
                    table.setItem(row_idx, 5, QTableWidgetItem(str(data.get('失败数量', 0))))
                    
                    ng_val = data.get('NG率', 0)
                    ng_item = QTableWidgetItem(f"{ng_val:.1f}%")
                    if ng_val > 5:
                        ng_item.setForeground(QColor('#D32F2F'))
                    table.setItem(row_idx, 6, ng_item)
                    
                    row_idx += 1
    
    # ========== 图表绘制 ==========
    
    def _draw_charts(self, summary):
        """绘制图表"""
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
        
        dates = sorted(summary.keys())
        if len(dates) == 0:
            self._init_empty_chart()
            return
        
        site_names = set()
        for day_data in summary.values():
            for shift_data in day_data.values():
                site_names.update(shift_data.keys())
        site_names = sorted(site_names)
        
        ng_rates = {site: [] for site in site_names}
        volumes = {'total': [], 'correct': [], 'error': []}
        
        for date_str in dates:
            day_total = 0
            day_correct = 0
            day_error = 0
            
            for shift_data in summary[date_str].values():
                for site_name, data in shift_data.items():
                    ng = data.get('NG率', 0)
                    if ng > 0:
                        ng_rates[site_name].append((date_str, ng))
                    day_total += data.get('作业数量', 0)
                    day_correct += data.get('正确数量', 0)
                    day_error += data.get('失败数量', 0)
            
            volumes['total'].append(day_total)
            volumes['correct'].append(day_correct)
            volumes['error'].append(day_error)
        
        # NG率趋势图
        ax1 = self.main_window.ax_ng_rate
        ax1.clear()
        colors = ['#2196F3', '#4CAF50', '#FF9800', '#E91E63']
        
        for idx, (site_name, values) in enumerate(ng_rates.items()):
            if values:
                plot_dates = [v[0] for v in values]
                plot_values = [v[1] for v in values]
                friendly_name = self._convert_site_name(site_name)
                ax1.plot(plot_dates, plot_values, marker='o',
                         label=friendly_name, color=colors[idx % len(colors)], linewidth=2)
                ax1.fill_between(range(len(plot_values)), plot_values, alpha=0.1, color=colors[idx % len(colors)])
        
        ax1.set_title('各站点NG率趋势', fontsize=12, fontweight='bold')
        ax1.set_xlabel('日期')
        ax1.set_ylabel('NG率 (%)')
        ax1.legend(loc='upper right')
        ax1.grid(True, alpha=0.3)
        ax1.tick_params(axis='x', rotation=45)
        
        if dates:
            ax1.axhline(y=5, color='#F44336', linestyle='--', alpha=0.7)
        
        # 作业量柱状图
        ax2 = self.main_window.ax_volume
        ax2.clear()
        x = range(len(dates))
        width = 0.25
        
        ax2.bar([i - width for i in x], volumes['total'], width, label='总作业', color='#2196F3', alpha=0.8)
        ax2.bar(x, volumes['correct'], width, label='正确', color='#4CAF50', alpha=0.8)
        ax2.bar([i + width for i in x], volumes['error'], width, label='失败', color='#F44336', alpha=0.8)
        
        ax2.set_title('每日作业量统计', fontsize=12, fontweight='bold')
        ax2.set_xlabel('日期')
        ax2.set_ylabel('数量')
        ax2.set_xticks(x)
        ax2.set_xticklabels([d[-5:] for d in dates], rotation=45)
        ax2.legend(loc='upper left')
        ax2.grid(True, axis='y', alpha=0.3)
        
        self.main_window.fig.tight_layout()
        self.main_window.canvas.draw()
    
    # ========== 摘要标签 ==========
    
    def _update_summary_label(self, summary):
        """更新统计摘要标签"""
        total = 0
        correct = 0
        error = 0
        
        for day_data in summary.values():
            for shift_data in day_data.values():
                for data in shift_data.values():
                    total += data.get('作业数量', 0)
                    correct += data.get('正确数量', 0)
                    error += data.get('失败数量', 0)
        
        ng_rate = (error / total * 100) if total > 0 else 0
        
        text = (
            f"📊 统计周期: {len(summary)}天 | "
            f"总作业: {total} | "
            f"✅ 正确: {correct}" + (f" ({correct/total*100:.1f}%)" if total > 0 else "") +
            f" | ❌ 失败: {error}" +
            f" | ⚠️ NG率: {ng_rate:.1f}%"
        )
        self.main_window.label_total_summary.setText(text)
        
        if ng_rate > 10:
            style = "background-color: #FFEBEE; color: #C62828;"
        elif ng_rate > 5:
            style = "background-color: #FFF3E0; color: #EF6C00;"
        else:
            style = "background-color: #E8F5E9; color: #2E7D32;"
        
        self.main_window.label_total_summary.setStyleSheet(f"""
            QLabel {{
                {style}
                font-weight: bold;
                font-size: 14px;
                padding: 10px 20px;
                border-radius: 6px;
            }}
        """)
    
    # ========== 结算操作 ==========
    
    def on_settle_now_clicked(self):
        """手动立即结算当前班次"""
        reply = QMessageBox.question(
            self.main_window, "确认结算",
            "确定要立即结算当前班次数据吗？\n\n"
            "结算后当前班次的数据将被写入Excel文件",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            if self.data_stats_manager and self.data_stats_manager.force_settle_now():
                QMessageBox.information(self.main_window, "成功", "班次结算成功！\n\n数据已保存到Excel文件")
                self.on_refresh_clicked()
            else:
                QMessageBox.warning(self.main_window, "失败", "结算失败，请检查Excel文件是否被占用")
    
    def _find_free_port(self, start_port=3000, max_attempts=100):
        """查找可用端口"""
        for port in range(start_port, start_port + max_attempts):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('', port))
                    return port
            except OSError:
                continue
        return None
    
    def _is_port_in_use(self, port):
        """检查端口是否被占用"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                result = s.connect_ex(('127.0.0.1', port))
                return result == 0
        except Exception:
            return False
    
    def _start_http_server(self, directory, port):
        """在后台线程启动HTTP服务器（含API代理转发）"""
        import http.server
        import functools
        import urllib.request
        
        _api_port = getattr(self, '_api_port', 8000)
        
        class QuietProxyHandler(http.server.SimpleHTTPRequestHandler):
            
            def log_message(self, format, *args):
                pass
            
            def do_GET(self):
                if self.path.startswith('/api/'):
                    self._proxy_api()
                else:
                    super().do_GET()
            
            def do_OPTIONS(self):
                if self.path.startswith('/api/'):
                    self.send_response(200)
                    self.send_header('Access-Control-Allow-Origin', '*')
                    self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
                    self.send_header('Access-Control-Allow-Headers', 'Content-Type')
                    self.end_headers()
                else:
                    super().do_OPTIONS()
            
            def _proxy_api(self):
                try:
                    url = f'http://127.0.0.1:{QuietProxyHandler._api_port}{self.path}'
                    req = urllib.request.Request(url)
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        self.send_response(resp.status)
                        for key, val in resp.getheaders():
                            if key.lower() not in ('transfer-encoding', 'connection'):
                                self.send_header(key, val)
                        self.send_header('Access-Control-Allow-Origin', '*')
                        self.end_headers()
                        self.wfile.write(resp.read())
                except Exception as e:
                    self.send_error(502, f'API代理错误: {e}')
        
        QuietProxyHandler._api_port = _api_port
        
        handler = functools.partial(QuietProxyHandler, directory=directory)
        server = http.server.HTTPServer(('127.0.0.1', port), handler)
        server.serve_forever()
    
    def _check_npm_available(self):
        """检查npm是否可用"""
        try:
            result = subprocess.run(
                ['npm', '--version'],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0
        except Exception:
            return False
    
    def _start_vite_server(self, web_dir, port):
        """启动Vite开发服务器"""
        try:
            if sys.platform.startswith('win'):
                creationflags = subprocess.CREATE_NO_WINDOW
            else:
                creationflags = 0
            
            self._vite_process = subprocess.Popen(
                ['npm', 'run', 'dev', '--', '--port', str(port), '--host'],
                cwd=web_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=creationflags,
                shell=True
            )
            
            time.sleep(2)
            
            if self._vite_process.poll() is not None:
                LOGGER.error("Vite服务器启动失败")
                return False
            
            LOGGER.info(f"Vite开发服务器已启动，端口: {port}")
            return True
        except Exception as e:
            LOGGER.error(f"启动Vite服务器失败: {e}")
            return False
    
    def on_open_web_clicked(self):
        """打开本地数据分析网页"""
        if getattr(sys, 'frozen', False):
            base_dir = os.path.dirname(sys.executable)
            web_dir = os.path.join(base_dir, '_internal', 'data-analysis-web')
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            web_dir = os.path.abspath(os.path.join(base_dir, '..', '..', 'data-analysis-web'))
        
        if not os.path.exists(web_dir):
            QMessageBox.warning(self.main_window, "提示", "未找到数据分析网页目录")
            LOGGER.warning(f"数据分析网页目录不存在: {web_dir}")
            return
        
        dist_dir = os.path.join(web_dir, 'dist')
        url = None
        
        if os.path.exists(dist_dir) and os.path.exists(os.path.join(dist_dir, 'index.html')):
            if self._web_server is None or self._web_server_port is None:
                port = self._find_free_port(8080)
                if port is None:
                    QMessageBox.warning(self.main_window, "提示", "无法找到可用端口启动HTTP服务器")
                    return
                
                self._web_server_port = port
                
                server_thread = threading.Thread(
                    target=self._start_http_server,
                    args=(dist_dir, port),
                    daemon=True
                )
                server_thread.start()
                self._web_server = server_thread
                
                LOGGER.info(f"HTTP服务器已启动，端口: {port}")
            
            url = f"http://127.0.0.1:{self._web_server_port}"
        else:
            vite_port = 3000
            if self._is_port_in_use(vite_port):
                url = f"http://localhost:{vite_port}"
                LOGGER.info(f"检测到Vite服务器已在端口{vite_port}运行")
            elif self._vite_process is None or self._vite_process.poll() is not None:
                if not self._check_npm_available():
                    QMessageBox.warning(
                        self.main_window, "提示",
                        "未找到构建后的静态文件，且npm不可用。\n\n"
                        "请先执行以下步骤：\n"
                        "1. 打开命令行，进入 data-analysis-web 目录\n"
                        "2. 运行 npm install 安装依赖\n"
                        "3. 运行 npm run build 构建项目\n\n"
                        "或手动运行 start.bat 启动开发服务器"
                    )
                    return
                
                port = self._find_free_port(vite_port)
                if port is None:
                    QMessageBox.warning(self.main_window, "提示", "无法找到可用端口")
                    return
                
                self._web_server_port = port
                
                if not self._start_vite_server(web_dir, port):
                    QMessageBox.warning(self.main_window, "提示", "启动开发服务器失败")
                    return
                
                url = f"http://localhost:{self._web_server_port}"
            else:
                url = f"http://localhost:{self._web_server_port}"
        
        try:
            if sys.platform.startswith('win'):
                os.startfile(url)
            elif sys.platform.startswith('darwin'):
                subprocess.run(['open', url], check=True)
            else:
                subprocess.run(['xdg-open', url], check=True)
            
            LOGGER.info(f"已在浏览器中打开数据分析网页: {url}")
            show_msg = getattr(self.main_window, 'show_msg', print)
            show_msg(f"正在打开数据分析网页: {url}")
        except Exception as e:
            QMessageBox.warning(self.main_window, "提示", f"打开网页失败: {str(e)}")
            LOGGER.error(f"打开数据分析网页失败: {e}")
    
    # ========== 停止清理 ==========
    
    def stop(self):
        """停止时执行最终结算并释放资源"""
        if self._vite_process is not None:
            try:
                self._vite_process.terminate()
                self._vite_process.wait(timeout=3)
            except Exception:
                self._vite_process.kill()
            LOGGER.info("Vite开发服务器已停止")
        
        if self.data_stats_manager:
            self.data_stats_manager.stop()
            LOGGER.info("数据统计管理器已停止")
