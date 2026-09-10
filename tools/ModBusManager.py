"""
ModBus设备管理模块
负责：TCP连接管理、线圈/寄存器读写、自动重连、信号边沿检测回调、调用日志记录
"""

from pymodbus.client import ModbusTcpClient
from config.LoggerSetting import *
import threading
import time


class ModBusManager:
    """
    ModBus设备管理器
    
    功能：
    1. 管理ModBus TCP连接
    2. 支持启用/禁用模式（is_use=False时不影响真实设备）
    3. 提供线圈读写、离散输入读取等操作
    4. 自动重连机制
    5. 信号监控线程（边沿检测+回调通知，避免主流程轮询）
    6. 详细的Modbus调用日志记录（独立日志文件+轮转）
    """

    _CALL_TYPE_MAP = {
        'write_coil': '线圈写入',
        'read_discrete_inputs': '离散输入读取',
        'read_holding_registers': '保持寄存器读取',
        'write_register': '寄存器写入',
        'connect': '连接',
        'disconnect': '断开连接',
        'signal_monitor': '信号监控',
    }

    def __init__(self, config=None, modbus_config=None):
        self.status = False
        self._client = None
        self._reconnect_cooldown = 0
        self._last_connect_attempt = 0
        self._reconnect_interval = 5

        if modbus_config:
            self.ip = modbus_config.get('ip', '192.168.1.7')
            self.port = int(modbus_config.get('port', 8234))
            self.is_use = modbus_config.get('is_use', True)
        elif config:
            modbus_cfg = self._parse_config(config)
            self.ip = modbus_cfg['ip']
            self.port = modbus_cfg['port']
            self.is_use = modbus_cfg['is_use']
        else:
            self.ip = '192.168.1.7'
            self.port = 8234
            self.is_use = False

        self._init_client()

        self._monitor_thread = None
        self._monitor_running = False
        self._monitor_callbacks = {}
        self._monitor_last_states = {}
        self._monitor_lock = threading.Lock()

        if not self.is_use:
            LOGGER.info(f"ModBus设备管理已禁用（模拟模式），配置: {self.ip}:{self.port}")
            MODBUS_LOGGER.info(f"[初始化] 模式=禁用(模拟) | IP={self.ip} | 端口={self.port}")
        else:
            LOGGER.info(f"ModBus设备管理已启用，配置: {self.ip}:{self.port}")
            MODBUS_LOGGER.info(f"[初始化] 模式=启用 | IP={self.ip} | 端口={self.port}")

    def _log_call(self, call_type, channel=None, channel_type=None, value=None,
                  address=None, success=True, detail='', level='INFO'):
        """
        记录Modbus调用日志

        :param call_type: 调用类型 (write_coil/read_discrete_inputs/...)
        :param channel: 通道ID
        :param channel_type: 通道类型 (input/output)
        :param value: 写入/读取值
        :param address: 寄存器/线圈地址
        :param success: 是否成功
        :param detail: 附加详情
        :param level: 日志级别 INFO/WARNING/ERROR
        """
        type_name = self._CALL_TYPE_MAP.get(call_type, call_type)
        status_str = '成功' if success else '失败'
        parts = [f"[{type_name}]"]

        if channel is not None:
            ch_type_str = ''
            if channel_type:
                ch_type_str = f'({channel_type})'
            parts.append(f"通道{ch_type_str}={channel}")

        if address is not None:
            parts.append(f"地址=0x{address:04X}")

        if value is not None:
            if isinstance(value, bool):
                parts.append(f"值={'ON' if value else 'OFF'}")
            elif isinstance(value, list):
                parts.append(f"值={value}")
            else:
                parts.append(f"值={value}")

        parts.append(f"状态={status_str}")

        if detail:
            parts.append(detail)

        msg = ' | '.join(parts)

        if level == 'ERROR':
            MODBUS_LOGGER.error(msg)
        elif level == 'WARNING':
            MODBUS_LOGGER.warning(msg)
        else:
            MODBUS_LOGGER.info(msg)
    
    def _parse_config(self, config):
        """从ConfigManager解析ModBus配置"""
        try:
            ip = config.get_modbus_config().get('ip', '192.168.1.7')
            port = int(config.config.get('ModBus', 'PORT', fallback='8234'))
            is_use = config.config.getboolean('ModBus', 'IS_USE', fallback=True)
            return {'ip': ip, 'port': port, 'is_use': is_use}
        except Exception as e:
            LOGGER.warning(f"解析ModBus配置失败，使用默认值: {e}")
            return {'ip': '192.168.1.7', 'port': 8234, 'is_use': False}
    
    def _init_client(self):
        """初始化ModBus客户端"""
        try:
            self._client = ModbusTcpClient(
                self.ip,
                port=self.port,
                timeout=5,
                retries=3,
                reconnect_delay=2,
                reconnect_delay_max=30,
            )
        except Exception as e:
            LOGGER.error(f"创建ModBus客户端失败: {e}")
            self._client = None
    
    @property
    def is_enabled(self):
        """检查是否启用了设备管理"""
        return self.is_use
    
    @property
    def is_connected(self):
        """检查是否已连接"""
        if not self.is_use or not self._client:
            return False
        return self._client.is_socket_open()
    
    def set_enabled(self, enabled):
        """
        动态更新ModBus启用/禁用状态
        
        配置变更时调用此方法，立即生效：
        - 禁用时：断开连接，后续操作进入模拟模式
        - 启用时：允许自动重连
        
        :param enabled: True=启用（真实设备通信），False=禁用（模拟模式）
        """
        old_value = self.is_use
        self.is_use = bool(enabled)
        
        if old_value == self.is_use:
            return
        
        if not self.is_use:
            self.close()
            self._reconnect_cooldown = 0
            self._reconnect_interval = 5
            LOGGER.info("ModBus已动态禁用（切换为模拟模式），连接已断开")
            MODBUS_LOGGER.info("[动态配置] is_use=False | 模式=禁用(模拟) | 连接已断开")
        else:
            LOGGER.info("ModBus已动态启用，将在下次操作时自动连接")
            MODBUS_LOGGER.info("[动态配置] is_use=True | 模式=启用 | 等待自动连接")
    
    def update_config(self, ip=None, port=None, is_use=None):
        """
        动态更新ModBus配置参数
        
        :param ip: 新的IP地址（可选）
        :param port: 新的端口号（可选）
        :param is_use: 新的启用状态（可选）
        """
        config_changed = False
        
        if ip is not None and ip != self.ip:
            self.ip = ip
            config_changed = True
        
        if port is not None and int(port) != self.port:
            self.port = int(port)
            config_changed = True
        
        if config_changed:
            self.close()
            self._init_client()
            self._reconnect_cooldown = 0
            self._reconnect_interval = 5
            LOGGER.info(f"ModBus配置已更新: {self.ip}:{self.port}，连接将重建")
            MODBUS_LOGGER.info(f"[动态配置] IP={self.ip} | 端口={self.port} | 连接将重建")
        
        if is_use is not None:
            self.set_enabled(is_use)
    
    def get_config(self):
        """获取当前配置信息"""
        return {
            'ip': self.ip,
            'port': self.port,
            'is_use': self.is_use,
            'connected': self.is_connected
        }
    
    def connect(self):
        """
        连接ModBus设备
        :return: 是否连接成功
        """
        if not self.is_use:
            LOGGER.debug("ModBus已禁用，跳过连接（模拟成功）")
            self.status = True
            return True
        
        if self.status and self._client and self._client.is_socket_open():
            return True
        
        now = time.time()
        if now - self._last_connect_attempt < self._reconnect_interval:
            return False
        self._last_connect_attempt = now
        
        if not self._client:
            self._init_client()
            if not self._client:
                self._log_call('connect', success=False,
                               detail=f'{self.ip}:{self.port} | 客户端创建失败',
                               level='ERROR')
                return False
        
        try:
            if self._client.connect():
                self.status = True
                self._reconnect_cooldown = 0
                self._log_call('connect', success=True, detail=f'{self.ip}:{self.port}')
                return True
            else:
                self.status = False
                self._reconnect_cooldown = min(self._reconnect_cooldown + 1, 6)
                self._reconnect_interval = 5 * self._reconnect_cooldown
                self._log_call('connect', success=False,
                               detail=f'{self.ip}:{self.port} | 连接超时/拒绝 | '
                                      f'下次重试间隔{self._reconnect_interval}s | '
                                      f'请检查:1)设备在线 2)IP/端口 3)防火墙 4)连接数限制',
                               level='ERROR')
                return False
        except Exception as e:
            self.status = False
            self._reconnect_cooldown = min(self._reconnect_cooldown + 1, 6)
            self._reconnect_interval = 5 * self._reconnect_cooldown
            self._log_call('connect', success=False,
                           detail=f'{self.ip}:{self.port} | 异常: {e} | '
                                  f'下次重试间隔{self._reconnect_interval}s',
                           level='ERROR')
            return False
    
    def close(self):
        """
        关闭ModBus连接
        """
        try:
            if self._client and self._client.is_socket_open():
                self._client.close()
                self.status = False
                self._log_call('disconnect', success=True, detail=f'{self.ip}:{self.port}')
            else:
                LOGGER.debug("ModBus连接未打开")
        except Exception as e:
            LOGGER.error(f"关闭ModBus连接时出错: {e}")
        finally:
            self.status = False
    
    def _ensure_connected(self):
        """
        确保连接可用，必要时自动重连
        
        :return: 是否已连接
        """
        if not self.is_use:
            return True
        if self.status and self._client and self._client.is_socket_open():
            return True
        return self.connect()
    
    def register_signal_callback(self, channel, callback, address=0x0000, edge='rising'):
        """
        注册输入信号变化回调（边沿检测）
        
        后台线程以固定间隔轮询指定通道，当检测到信号边沿时触发回调。
        同一通道可注册多个回调，全部会被执行。
        
        :param channel: 监控的通道索引 (0-based)
        :param callback: 回调函数，签名为 callback(channel: int, value: bool)
                         - rising边沿：信号从False变为True时触发
                         - falling边沿：信号从True变为False时触发
                         - both边沿：任何变化都触发
        :param address: 离散输入起始地址 (默认0x0000)
        :param edge: 边沿类型 'rising'(上升沿) | 'falling'(下降沿) | 'both'(双边沿)
        """
        key = (address, channel)
        entry = {
            'callback': callback,
            'edge': edge,
            'address': address,
            'channel': channel,
        }
        with self._monitor_lock:
            if key not in self._monitor_callbacks:
                self._monitor_callbacks[key] = []
            self._monitor_callbacks[key].append(entry)
            self._monitor_last_states[key] = False
        LOGGER.info(f"已注册ModBus信号监控 - 地址:{address}, 通道:{channel}, 边沿:{edge}, 当前回调数:{len(self._monitor_callbacks[key])}")
    
    def unregister_signal_callback(self, channel, address=0x0000):
        """
        取消注册输入信号回调
        
        :param channel: 通道索引
        :param address: 离散输入起始地址
        """
        key = (address, channel)
        with self._monitor_lock:
            if key in self._monitor_callbacks:
                self._monitor_callbacks[key] = [
                    entry for entry in self._monitor_callbacks[key]
                    if entry['channel'] != channel or entry['address'] != address
                ]
                if not self._monitor_callbacks[key]:
                    del self._monitor_callbacks[key]
                    self._monitor_last_states.pop(key, None)
        LOGGER.info(f"已取消ModBus信号监控 - 地址:{address}, 通道:{channel}")
    
    def start_signal_monitor(self, interval=0.1):
        """
        启动信号监控线程
        
        后台线程以指定间隔轮询已注册的通道，检测到边沿变化时触发回调。
        
        :param interval: 轮询间隔（秒），默认0.1秒（100ms）
                         - 工业场景建议100-200ms，响应足够快且不会给设备造成压力
                         - 不建议低于50ms，ModBus TCP通信本身有延迟
        """
        if self._monitor_running:
            LOGGER.warning("信号监控线程已在运行")
            return
        
        self._monitor_running = True
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(interval,),
            daemon=True,
            name="ModBusSignalMonitor"
        )
        self._monitor_thread.start()
        LOGGER.info(f"信号监控线程已启动，轮询间隔: {interval}s")
    
    def stop_signal_monitor(self):
        """停止信号监控线程"""
        self._monitor_running = False
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=2.0)
        self._monitor_thread = None
        LOGGER.info("信号监控线程已停止")
    
    def _monitor_loop(self, interval):
        """
        信号监控线程主循环
        
        工作流程：
        1. 按interval间隔轮询所有已注册的通道
        2. 对比当前状态与上次状态，检测边沿变化
        3. 匹配边沿类型（rising/falling/both），触发对应回调
        """
        LOGGER.debug("信号监控线程开始运行")
        
        while self._monitor_running:
            try:
                with self._monitor_lock:
                    callbacks_snapshot = {}
                    for key, entries in self._monitor_callbacks.items():
                        callbacks_snapshot[key] = list(entries)
                    last_states_snapshot = dict(self._monitor_last_states)
                
                address_groups = {}
                for key, entries in callbacks_snapshot.items():
                    for info in entries:
                        addr = info['address']
                        if addr not in address_groups:
                            address_groups[addr] = []
                        address_groups[addr].append(info)
                
                for addr, infos in address_groups.items():
                    max_channel = max(info['channel'] for info in infos) + 1
                    
                    if not self.is_use:
                        current_states = [False] * max_channel
                    else:
                        try:
                            current_states = self.input_way(address=addr, count=max_channel)
                            if current_states is None:
                                continue
                        except Exception as e:
                            LOGGER.debug(f"监控线程读取失败: {e}")
                            continue
                    
                    for info in infos:
                        ch = info['channel']
                        key = (info['address'], ch)
                        
                        if ch >= len(current_states):
                            continue
                        
                        current_value = bool(current_states[ch])
                        last_value = last_states_snapshot.get(key, False)
                        
                        if current_value != last_value:
                            edge = info['edge']
                            should_trigger = (
                                (edge == 'both') or
                                (edge == 'rising' and current_value and not last_value) or
                                (edge == 'falling' and not current_value and last_value)
                            )
                            
                            if should_trigger:
                                try:
                                    info['callback'](ch, current_value)
                                except Exception as e:
                                    LOGGER.error(f"信号回调执行失败: {e}")
                            
                            with self._monitor_lock:
                                self._monitor_last_states[key] = current_value
                
                time.sleep(interval)
                
            except Exception as e:
                LOGGER.error(f"信号监控线程异常: {e}", exc_info=True)
                time.sleep(interval)
        
        LOGGER.debug("信号监控线程已退出")
    
    def output_way(self, way, flag):
        """
        写入线圈（输出控制）

        :param way: 线圈地址 (int)
        :param flag: 状态值 (bool) - True=ON, False=OFF
        :return: 是否写入成功
        """
        if not self.is_use:
            self._log_call('write_coil', channel=way, channel_type='output',
                           value=flag, success=True, detail='模拟模式')
            return True

        if not self._ensure_connected():
            self._log_call('write_coil', channel=way, channel_type='output',
                           value=flag, success=False,
                           detail=f'连接不可用 {self.ip}:{self.port}',
                           level='ERROR')
            return False

        try:
            result = self._client.write_coil(way, flag)
            if result.isError():
                self.status = False
                self._log_call('write_coil', channel=way, channel_type='output',
                               value=flag, success=False,
                               detail=f'线圈地址={way}, 响应错误', level='ERROR')
                return False
            self._log_call('write_coil', channel=way, channel_type='output',
                           value=flag, success=True)
            return True
        except Exception as e:
            self.status = False
            self._log_call('write_coil', channel=way, channel_type='output',
                           value=flag, success=False, detail=f'异常: {e}',
                           level='ERROR')
            return False
    
    def input_way(self, address=0x0000, count=8):
        """
        读取离散输入状态

        :param address: 起始地址 (默认0x0000)
        :param count: 读取数量 (默认8)
        :return: 状态列表 [bool, ...] 或 None（失败时）
        """
        if not self.is_use:
            self._log_call('read_discrete_inputs', address=address,
                           value=[False]*count, success=True, detail='模拟模式')
            return [False] * count

        if not self._ensure_connected():
            self._log_call('read_discrete_inputs', address=address,
                           success=False,
                           detail=f'连接不可用 {self.ip}:{self.port}',
                           level='ERROR')
            return None

        try:
            response = self._client.read_discrete_inputs(address=address, count=count)
            if response.isError():
                self.status = False
                self._log_call('read_discrete_inputs', address=address,
                               success=False, detail='响应错误', level='ERROR')
                return None

            status_list = list(response.bits[:count])
            self._log_call('read_discrete_inputs', address=address,
                           value=status_list, success=True,
                           detail=f'数量={count}')
            return status_list
        except Exception as e:
            self.status = False
            self._log_call('read_discrete_inputs', address=address,
                           success=False, detail=f'异常: {e}', level='ERROR')
            return None
    
    def read_holding_registers(self, address=0, count=1, slave=1):
        """
        读取保持寄存器
        
        :param address: 起始地址
        :param count: 寄存器数量
        :param slave: 从站ID
        :return: 寄存器值列表或None
        """
        if not self.is_use:
            LOGGER.debug(f"ModBus已禁用，模拟读取保持寄存器[{address}]，返回[0]*{count}")
            return [0] * count
        
        if not self._ensure_connected():
            MODBUS_LOGGER.error(f"[保持寄存器读取] 地址=0x{address:04X} | 状态=失败 | 连接不可用 {self.ip}:{self.port}")
            return None
        
        try:
            response = self._client.read_holding_registers(address=address, count=count, slave=slave)
            if response.isError():
                self.status = False
                MODBUS_LOGGER.error(f"[保持寄存器读取] 地址=0x{address:04X} | 状态=失败 | 响应错误")
                return None
            return list(response.registers)
        except Exception as e:
            self.status = False
            MODBUS_LOGGER.error(f"[保持寄存器读取] 地址=0x{address:04X} | 状态=失败 | 异常: {e}")
            return None
    
    def write_register(self, address, value, slave=1):
        """
        写入单个寄存器
        
        :param address: 寄存器地址
        :param value: 写入值
        :param slave: 从站ID
        :return: 是否成功
        """
        if not self.is_use:
            LOGGER.debug(f"ModBus已禁用，模拟写入寄存器[{address}]={value}")
            return True
        
        if not self._ensure_connected():
            MODBUS_LOGGER.error(f"[寄存器写入] 地址=0x{address:04X} | 值={value} | 状态=失败 | 连接不可用 {self.ip}:{self.port}")
            return False
        
        try:
            result = self._client.write_register(address=address, value=value, slave=slave)
            if result.isError():
                self.status = False
                MODBUS_LOGGER.error(f"[寄存器写入] 地址=0x{address:04X} | 值={value} | 状态=失败 | 响应错误")
                return False
            MODBUS_LOGGER.debug(f"[寄存器写入] 地址=0x{address:04X} | 值={value} | 状态=成功")
            return True
        except Exception as e:
            self.status = False
            MODBUS_LOGGER.error(f"[寄存器写入] 地址=0x{address:04X} | 值={value} | 状态=失败 | 异常: {e}")
            return False
    
    def test_connection(self):
        """
        测试连接是否正常
        :return: (bool, str) - (是否成功, 消息)
        """
        if not self.is_use:
            return True, "ModBus已禁用（模拟模式）"
        
        if self.connect():
            data = self.input_way(0, 1)
            if data is not None:
                return True, f"连接测试成功: {self.ip}:{self.port}"
            else:
                return False, "连接成功但读取数据失败"
        else:
            return False, f"无法连接到 {self.ip}:{self.port}"

    
    def __del__(self):
        """析构时自动关闭连接"""
        self.stop_signal_monitor()
        self.close()
    
    def __enter__(self):
        """上下文管理器入口"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.close()
        return False
