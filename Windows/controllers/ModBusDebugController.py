"""
ModBus调试控制器（单例模式）
负责：ModBus设备调试页面的所有功能（连接管理、线圈控制、寄存器操作、日志显示）
"""

from PySide6.QtWidgets import QMessageBox, QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from datetime import datetime
from config.LoggerSetting import *


class ModBusDebugController:
    """
    ModBus设备调试控制器 - 单例
    
    功能：
    1. 设备连接/断开
    2. 线圈输出控制（单通道/全部ON/OFF）
    3. 离散输入状态读取
    4. 保持寄存器读写
    5. 调试日志显示
    """
    
    _instance = None
    
    def __init__(self):
        if ModBusDebugController._instance is not None:
            raise RuntimeError("ModBusDebugController is a singleton!")
        ModBusDebugController._instance = self
        
        self.main_window = None
        self.modbus_debug = None
        self.modbus_connected = False
        self.output_states = [False] * 8
    
    @classmethod
    def get_instance(cls):
        """获取单例实例"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    @classmethod
    def init(cls, main_window):
        """初始化单例"""
        instance = cls.get_instance()
        instance.main_window = main_window
        LOGGER.info("ModBusDebugController 已初始化")
        return instance
    
    # ========== 初始化 ==========
    
    def init_page(self):
        """初始化ModBus调试页面"""
        from tools.ModBusManager import ModBusManager
        
        self.modbus_debug = None
        self.modbus_connected = False
        self.output_states = [False] * 8
        
        config = getattr(self.main_window, 'config', None)
        if config:
            modbus_cfg = config.get_modbus_config()
            self.main_window.line_mb_debug_ip.setText(modbus_cfg.get('ip', '192.168.1.7'))
            self.main_window.spin_mb_debug_port.setValue(modbus_cfg.get('port', 8234))
        
        self._update_debug_ui_state(False)
        self._modbus_log("[系统] 调试工具初始化完成")
    
    # ========== 连接管理 ==========
    
    def on_connect_clicked(self):
        """连接/断开ModBus设备"""
        from tools.ModBusManager import ModBusManager
        
        if self.modbus_connected:
            if self.modbus_debug:
                self.modbus_debug.close()
                self.modbus_debug = None
            self._update_debug_ui_state(False)
            self._modbus_log("[系统] 已断开连接", "WARN")
            return
        
        ip = self.main_window.line_mb_debug_ip.text().strip()
        port = self.main_window.spin_mb_debug_port.value()
        
        if not ip:
            QMessageBox.warning(self.main_window, "警告", "请输入设备IP地址")
            return
        
        self._modbus_log(f"[连接] 正在连接 {ip}:{port}...", "INFO")
        self.main_window.btn_mb_connect.setEnabled(False)
        QApplication.processEvents()
        
        try:
            self.modbus_debug = ModBusManager(modbus_config={
                'ip': ip, 'port': port, 'is_use': True
            })
            
            success = self.modbus_debug.connect()
            
            if success:
                self._update_debug_ui_state(True)
                self._modbus_log(f"[成功] 连接成功: {ip}:{port}", "SUCCESS")
                
                data = self.modbus_debug.input_way(0, 8)
                if data:
                    self._refresh_input_display(data)
            else:
                self._modbus_log(f"[失败] 连接失败: {ip}:{port}", "ERROR")
                self.modbus_debug = None
                
        except Exception as e:
            self._modbus_log(f"[错误] 连接异常: {e}", "ERROR")
            self.modbus_debug = None
        finally:
            self.main_window.btn_mb_connect.setEnabled(True)
    
    # ========== 线圈输出控制 ==========
    
    def on_output_channel_clicked(self, channel_idx):
        """输出通道按钮点击事件"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        base_addr = self.main_window.spin_output_addr.value()
        btn = self.main_window.output_buttons[channel_idx]
        new_state = btn.isChecked()
        
        success = self.modbus_debug.output_way(base_addr + channel_idx, new_state)
        
        if success:
            self.output_states[channel_idx] = new_state
            state_text = "ON" if new_state else "OFF"
            self._modbus_log(
                f"[输出] 通道{channel_idx + 1} (地址{base_addr + channel_idx}) -> {state_text}",
                "SUCCESS"
            )
        else:
            btn.setChecked(not new_state)
            self._modbus_log(
                f"[错误] 写入通道{channel_idx + 1} (地址{base_addr + channel_idx}) 失败",
                "ERROR"
            )
    
    def on_all_on(self):
        """全部通道ON"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        base_addr = self.main_window.spin_output_addr.value()
        success_count = 0
        
        for i in range(8):
            if self.modbus_debug.output_way(base_addr + i, True):
                self.main_window.output_buttons[i].setChecked(True)
                self.output_states[i] = True
                success_count += 1
        
        self._modbus_log(
            f"[输出] 全部ON -> 成功{success_count}/8个通道",
            "SUCCESS" if success_count == 8 else "WARN"
        )
    
    def on_all_off(self):
        """全部通道OFF"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        base_addr = self.main_window.spin_output_addr.value()
        success_count = 0
        
        for i in range(8):
            if self.modbus_debug.output_way(base_addr + i, False):
                self.main_window.output_buttons[i].setChecked(False)
                self.output_states[i] = False
                success_count += 1
        
        self._modbus_log(
            f"[输出] 全部OFF -> 成功{success_count}/8个通道",
            "SUCCESS" if success_count == 8 else "WARN"
        )
    
    # ========== 输入读取 ==========
    
    def on_read_input(self):
        """读取离散输入状态"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        addr = self.main_window.spin_input_addr.value()
        count = self.main_window.spin_input_count.value()
        
        self._modbus_log(f"[输入] 读取地址{addr}, 数量{count}...", "INFO")
        
        data = self.modbus_debug.input_way(addr, count)
        
        if data is not None:
            self._refresh_input_display(data[:min(len(data), 8)])
            on_count = sum(1 for d in data if d)
            self._modbus_log(f"[输入] 读取成功 -> ON:{on_count}/{len(data)}", "SUCCESS")
        else:
            self._modbus_log("[错误] 读取输入状态失败", "ERROR")
    
    def _refresh_input_display(self, data):
        """刷新输入状态显示"""
        for i, (frame, lbl) in enumerate(self.main_window.input_labels):
            if i < len(data):
                state = data[i]
                if state:
                    frame.setStyleSheet("""
                        QFrame {
                            background-color: #C8E6C9;
                            border: 2px solid #4CAF50;
                            border-radius: 6px;
                        }
                    """)
                    lbl.setText("ON")
                    lbl.setStyleSheet("color: #2E7D32; font-weight: bold;")
                else:
                    frame.setStyleSheet("""
                        QFrame {
                            background-color: #FFEBEE;
                            border: 2px solid #F44336;
                            border-radius: 6px;
                        }
                    """)
                    lbl.setText("OFF")
                    lbl.setStyleSheet("color: #C62828; font-weight: bold;")
            else:
                frame.setStyleSheet("""
                    QFrame {
                        background-color: #f5f5f5;
                        border: 2px solid #e0e0e0;
                        border-radius: 6px;
                    }
                """)
                lbl.setText("--")
                lbl.setStyleSheet("color: #999999; font-weight: bold;")
    
    # ========== 寄存器操作 ==========
    
    def on_reg_write(self):
        """写入寄存器"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        addr = self.main_window.spin_reg_write_addr.value()
        val_str = self.main_window.line_reg_write_val.text().strip()
        
        if not val_str:
            QMessageBox.warning(self.main_window, "警告", "请输入要写入的数值")
            return
        
        try:
            value = int(val_str)
        except ValueError:
            QMessageBox.warning(self.main_window, "警告", "数值必须是整数")
            return
        
        self._modbus_log(f"[寄存器] 写入地址{addr} = {value}...", "INFO")
        
        success = self.modbus_debug.write_register(addr, value)
        
        if success:
            self._modbus_log(f"[寄存器] 写入成功: [{addr}] = {value}", "SUCCESS")
        else:
            self._modbus_log(f"[寄存器] 写入失败: 地址{addr}", "ERROR")
    
    def on_reg_read(self):
        """读取寄存器"""
        if not self.modbus_connected or not self.modbus_debug:
            return
        
        addr = self.main_window.spin_reg_read_addr.value()
        count = self.main_window.spin_reg_read_count.value()
        
        self._modbus_log(f"[寄存器] 读取地址{addr}, 数量{count}...", "INFO")
        
        data = self.modbus_debug.read_holding_registers(addr, count)
        
        if data is not None:
            result_str = ", ".join([f"[{addr+i}]={v}" for i, v in enumerate(data)])
            self.main_window.label_reg_result.setText(result_str)
            self._modbus_log(f"[寄存器] 读取成功: {result_str}", "SUCCESS")
        else:
            self.main_window.label_reg_result.setText("读取失败")
            self._modbus_log(f"[寄存器] 读取失败: 地址{addr}", "ERROR")
    
    # ========== 日志 ==========
    
    def on_clear_log(self):
        """清空调试日志"""
        self.main_window.text_modbus_log.clear()
        self._modbus_log("[系统] 日志已清空", "SYSTEM")
    
    def _modbus_log(self, message, level="INFO"):
        """写入ModBus调试日志"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        
        color_map = {
            "INFO": "#00ff00",
            "WARN": "#ffaa00",
            "ERROR": "#ff4444",
            "SUCCESS": "#00ffff",
            "SYSTEM": "#aaaaaa"
        }
        color = color_map.get(level, "#ffffff")
        
        log_line = f'<span style="color:{color}">[{timestamp}] {message}</span>'
        self.main_window.text_modbus_log.append(log_line)
        
        scrollbar = self.main_window.text_modbus_log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    # ========== UI状态更新 ==========
    
    def _update_debug_ui_state(self, connected):
        """更新调试页面UI状态"""
        self.modbus_connected = connected
        
        if connected:
            self.main_window.btn_mb_connect.setText("⏹ 断开连接")
            self.main_window.btn_mb_connect.setStyleSheet("""
                QPushButton {
                    background-color: #F44336;
                    color: white;
                    font-weight: bold;
                    border-radius: 6px;
                }
                QPushButton:hover { background-color: #d32f2f; }
            """)
            self.main_window.label_mb_status.setText("已连接 ✓")
            self.main_window.label_mb_status.setStyleSheet("""
                QLabel {
                    background-color: #4CAF50;
                    color: white;
                    border-radius: 4px;
                    padding: 5px 10px;
                    font-weight: bold;
                }
            """)
            
            for i in range(8):
                self.main_window.output_buttons[i].setEnabled(True)
            self.main_window.btn_mb_all_on.setEnabled(True)
            self.main_window.btn_mb_all_off.setEnabled(True)
            self.main_window.btn_read_input.setEnabled(True)
            self.main_window.btn_reg_write.setEnabled(True)
            self.main_window.btn_reg_read.setEnabled(True)
        else:
            self.main_window.btn_mb_connect.setText("🔗 连接设备")
            self.main_window.btn_mb_connect.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50;
                    color: white;
                    font-weight: bold;
                    border-radius: 6px;
                }
                QPushButton:hover { background-color: #45a049; }
            """)
            self.main_window.label_mb_status.setText("未连接")
            self.main_window.label_mb_status.setStyleSheet("""
                QLabel {
                    background-color: #f44336;
                    color: white;
                    border-radius: 4px;
                    padding: 5px 10px;
                    font-weight: bold;
                }
            """)
            
            for i in range(8):
                self.main_window.output_buttons[i].setEnabled(False)
                self.main_window.output_buttons[i].setChecked(False)
            self.main_window.btn_mb_all_on.setEnabled(False)
            self.main_window.btn_mb_all_off.setEnabled(False)
            self.main_window.btn_read_input.setEnabled(False)
            self.main_window.btn_reg_write.setEnabled(False)
            self.main_window.btn_reg_read.setEnabled(False)
            
            for frame, lbl in self.main_window.input_labels:
                frame.setStyleSheet("""
                    QFrame {
                        background-color: #e0e0e0;
                        border: 2px solid #bdbdbd;
                        border-radius: 6px;
                    }
                """)
                lbl.setText("OFF")
                lbl.setStyleSheet("color: #757575; font-weight: bold;")
            
            self.main_window.label_reg_result.setText("")
    
    def stop(self):
        """停止时清理连接"""
        if self.modbus_debug:
            self.modbus_debug.close()
            self.modbus_debug = None
            self.modbus_connected = False
